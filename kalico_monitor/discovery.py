"""Bounded, read-only discovery over the existing Moonraker API."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import aiohttp

from .event_registry import REGISTRY, EventDefinition
from .events import Alert
from .filament_events import EVENT_NAME, EVENTS, NOTIFY_PREFIX, OBJECT, FilamentEventTracker
from .filament_events import valid_event as valid_filament_event

LIMIT = 256
SCAN_BATCH = 32
SCAN_INTERVAL = 300
FIELDS = ["event_manifest", "events"]
NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}$")
ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
SEVERITIES = {"info", "warning", "critical"}
SENSITIVE = re.compile(r"password|secret|token|api.?key|authorization|credential|cookie|private.?key", re.I)


@dataclass(frozen=True)
class DiscoverySettings:
    enabled: bool = True
    moonraker_native: bool = True
    moonraker_agent: bool = True
    klipper_extension: bool = True
    default_mode: str = "direct"

    @classmethod
    def parse(cls, options):
        allowed = set(cls.__dataclass_fields__)
        if set(options) - allowed:
            raise ValueError("未知 [discovery] 配置项")
        values = {}
        for key, value in options.items():
            if key == "default_mode":
                if value not in {"direct", "off"}:
                    raise ValueError("自动发现默认路由仅支持 direct/off")
                values[key] = value
            elif value.lower() in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
                values[key] = value.lower() in {"1", "true", "yes", "on"}
            else:
                raise ValueError(f"[discovery] {key} 必须为布尔值")
        return cls(**values)


def catalog_key(printer):
    return "dynamic_events_v1:" + printer


def dynamic_kind(transport, source, name):
    raw = json.dumps([transport, source, name], ensure_ascii=True)
    slug = re.sub(r"[^a-z0-9_]", "_", (source + "_" + name).lower())[:48]
    return f"discovered_{transport}_{slug}_{hashlib.sha256(raw.encode()).hexdigest()[:16]}"


def safe_payload(value, *, limit=65536):
    """Explicit event data only; reject sensitive keys and bounded invalid JSON."""
    if not isinstance(value, dict):
        return False
    try:
        if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")) > limit:
            return False
    except (TypeError, ValueError, OverflowError, UnicodeError, RecursionError):
        return False
    todo = [value]
    while todo:
        part = todo.pop()
        if isinstance(part, dict):
            if any(not isinstance(k, str) or SENSITIVE.search(k) for k in part):
                return False
            todo.extend(part.values())
        elif isinstance(part, list):
            todo.extend(part)
    return True


def valid_event(value, name):
    return (isinstance(value, dict) and type(value.get("schema")) is int
            and value["schema"] == 1 and value.get("kind") == name
            and isinstance(value.get("event_id"), str) and ID.fullmatch(value["event_id"])
            and safe_payload(value))


def read_catalog(path, printer):
    """CLI reads an existing DB without creating/migrating it."""
    path = Path(path).expanduser()
    if not path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.25)) as conn:
            row = conn.execute("SELECT value FROM metadata WHERE key=?", (catalog_key(printer),)).fetchone()
            raw = json.loads(row[0]) if row else {}
        return raw if isinstance(raw, dict) else {}
    except (sqlite3.Error, ValueError, OSError):
        return {}


def entries(catalog):
    result = {}
    for key, record in catalog.items():
        try:
            entry = EventDefinition(**record["definition"])
            if key == entry.kind and key not in REGISTRY:
                result[key] = entry
        except (KeyError, TypeError):
            continue
    return result


class DynamicDiscovery:
    def __init__(self, store, modes, config, *, filament_legacy=False):
        self.store, self.modes, self.config = store, modes, config
        raw = store.get_meta(catalog_key(store.printer), {})
        self.catalog = raw if isinstance(raw, dict) else {}
        self.objects = set()
        self.scan_offset = 0
        self.next_scan = 0.0
        self.filament_tracker = FilamentEventTracker(store, self, legacy=filament_legacy)
        for key in entries(self.catalog):
            modes.setdefault(key, config.default_mode)
        # Availability is observation-based, never inferred from an old process.
        for record in self.catalog.values():
            if isinstance(record, dict):
                record["available"] = None
        if self.catalog:
            self._save()

    def _save(self):
        self.store.set_meta(catalog_key(self.store.printer), self.catalog)

    def register(self, transport, source, name, severity="info"):
        if not all(isinstance(v, str) and NAME.fullmatch(v) for v in (source, name)):
            return None
        if not isinstance(severity, str) or severity not in SEVERITIES:
            return None
        key = dynamic_kind(transport, source, name)
        existing = self.catalog.get(key)
        if existing:
            if existing.get("available") is not True:
                existing["available"] = True
                self._save()
            return key
        if len(self.catalog) >= LIMIT or key in REGISTRY:
            return None
        source_type = {"native": "moonraker_native", "agent": "external",
                       "klipper": "klipper_extension"}[transport]
        entry = EventDefinition(
            key, source_type, "moonraker" if transport == "native" else source,
            f"{source}: {name}", source_object=source if transport == "klipper" else None,
            native_method=name if transport == "native" else None,
            severity=severity, default_mode=self.config.default_mode,
            payload_schema=("filament_journal_v1" if source == OBJECT and transport == "klipper"
                            else "discovered_event_v1"), dedup_policy="source_event_id",
            notification_interval=2 if transport != "klipper" else 0,
        )
        self.catalog[key] = {"definition": vars(entry), "transport": transport,
                             "producer": source, "name": name, "available": True}
        self._save()
        self.modes.setdefault(key, self.config.default_mode)
        return key

    def register_filament(self, name, severity="info"):
        if (not isinstance(name, str) or not EVENT_NAME.fullmatch(name) or name in EVENTS):
            return None
        return self.register("klipper", OBJECT, name, severity)

    def _emit(self, transport, source, name, data, method):
        if not isinstance(name, str) or not valid_event(data, name):
            return False
        key = self.register(transport, source, name, data.get("severity", "info"))
        if key is None:
            return False
        entry = self.catalog[key]["definition"]
        alert = Alert(key, 0, "", entry["description"], entry["severity"],
                      source_id=data["event_id"], payload=data, source_method=method,
                      trigger="dynamic_discovery")
        if self.store.has_alert(alert):
            return False
        boot, seq = data.get("boot_id"), data.get("seq")
        if (transport == "klipper" and isinstance(boot, str)
                and re.fullmatch(r"[0-9a-f]{32}", boot) and type(seq) is int
                and 0 < seq < 2**63 and data["event_id"] == f"{boot}:{seq}"):
            cursor_key = "dynamic_cursors_v1:" + self.store.printer
            cursor = self.store.get_meta(cursor_key, {})
            cursor = dict(cursor) if isinstance(cursor, dict) else {}
            stream = source + ":" + boot
            last = cursor.get(stream, 0)
            gap = None
            if stream in cursor and seq > last + 1:
                gap = Alert("event_gap_detected", 0, "", f"{source}: {last+1}..{seq-1} missing",
                            "warning", source_id=f"dynamic:{stream}:{last+1}:{seq-1}",
                            payload={"object": source, "boot_id": boot, "missing_from": last+1,
                                     "missing_to": seq-1}, trigger="extension_journal_gap")
            cursor[stream] = max(last, seq)
            while len(cursor) > 1024:
                del cursor[next(iter(cursor))]
            return self.store.journal_checkpoint(cursor, alert, gap, key=cursor_key)
        return self.store.enqueue_source(alert)

    def observe_packet(self, packet):
        if not self.config.enabled or packet.get("jsonrpc") != "2.0" or "id" in packet:
            return False
        method, params = packet.get("method"), packet.get("params")
        if not isinstance(method, str) or not isinstance(params, list) or len(params) != 1:
            return False
        first = params[0]
        if not isinstance(first, dict):
            return False
        if method.startswith(NOTIFY_PREFIX):
            # Both transports share the same canonical event identity and cursor.
            name = method.removeprefix(NOTIFY_PREFIX)
            if not self.config.moonraker_native or first.get("kind") != name:
                return False
            return bool(self.filament_tracker.observe_events(
                [first], {}, source_method=method, allow_discovery=True))
        if method == "notify_agent_event" and self.config.moonraker_agent:
            agent, name = first.get("agent"), first.get("event")
            if not isinstance(agent, str) or not NAME.fullmatch(agent) or not isinstance(name, str):
                return False
            if name in {"connected", "disconnected"}:
                self.mark_sources("agent", {agent}, name == "connected", complete=False)
                return False
            return self._emit("agent", agent, name, first.get("data"), method)
        if (self.config.moonraker_native and method.startswith("notify_")
                and method not in REGISTRY and NAME.fullmatch(method)
                and not SENSITIVE.search(method)
                and not method.startswith(("notify_user_", "notify_auth_", "notify_sudo_", "notify_proc_"))):
            return self._emit("native", "moonraker", method, first, method)
        return False

    def observe_object(self, source, value, *, ingest=True):
        if not isinstance(value, dict):
            return False
        if source == OBJECT:
            return self.observe_filament_object(value, ingest=ingest)
        manifest = value.get("event_manifest")
        declared = isinstance(manifest, dict) and type(manifest.get("schema")) is int and manifest["schema"] == 1
        supported = declared and isinstance(manifest.get("events"), dict)
        if supported:
            for name, spec in list(manifest["events"].items())[:LIMIT]:
                if isinstance(spec, dict):
                    supported |= self.register("klipper", source, name, spec.get("severity", "info")) is not None
        journal = value.get("events")
        if isinstance(journal, list):
            # An empty journal can become populated after installation.
            # Subscribing is safe; only validated records are ever forwarded.
            supported = True

            def order(event):
                if isinstance(event, dict):
                    boot, seq = event.get("boot_id"), event.get("seq")
                    if isinstance(boot, str) and type(seq) is int:
                        return boot, seq
                return "", 0

            for event in sorted(journal[:LIMIT], key=order):
                name = event.get("kind") if isinstance(event, dict) else None
                if isinstance(name, str) and valid_event(event, name):
                    supported = True
                    if ingest:
                        self._emit("klipper", source, name, event, "notify_status_update")
                    else:
                        self.register("klipper", source, name, event.get("severity", "info"))
        return supported

    def observe_filament_object(self, value, *, ingest=True, state=None, source_method=None):
        if not isinstance(value, dict):
            return False
        discover = self.config.enabled and self.config.klipper_extension
        manifest = value.get("event_manifest")
        declared = (isinstance(manifest, dict) and type(manifest.get("schema")) is int
                    and manifest["schema"] == 1 and isinstance(manifest.get("events"), dict))
        journal = value.get("events")
        if discover:
            if declared:
                for name, spec in list(manifest["events"].items())[:LIMIT]:
                    if isinstance(spec, dict):
                        self.register_filament(name, spec.get("severity", "info"))
            if not ingest and isinstance(journal, list):
                for event in journal[:LIMIT]:
                    if valid_filament_event(event, allow_unknown=True) and safe_payload(event, limit=256_000):
                        self.register_filament(event["kind"], event.get("severity", "info"))
        if ingest and (discover or self.filament_tracker.legacy):
            self.filament_tracker.observe({OBJECT: value}, state or {}, source_method=source_method)
        return discover and (declared or isinstance(journal, list))

    def observe_status(self, status, state=None, *, source_method=None):
        if self.filament_tracker.legacy or (self.config.enabled and self.config.klipper_extension
                                             and OBJECT in self.objects):
            self.observe_filament_object(status.get(OBJECT), state=state, source_method=source_method)
        if self.config.enabled and self.config.klipper_extension:
            for source in sorted(self.objects - {OBJECT}):
                self.observe_object(source, status.get(source))

    def entry(self, kind):
        record = self.catalog.get(kind)
        return EventDefinition(**record["definition"]) if record else None

    def invalidate(self):
        changed = False
        for record in self.catalog.values():
            if isinstance(record, dict) and record.get("available") is not None:
                record["available"] = None
                changed = True
        if changed:
            self._save()

    def mark_sources(self, transport, present, available=True, *, complete=True):
        changed = False
        for record in self.catalog.values():
            if not isinstance(record, dict) or record.get("transport") != transport:
                continue
            match = record.get("producer") in present
            if not match and not complete:
                continue
            state = available if match else False
            if record.get("available") != state:
                record["available"] = state
                changed = True
        if changed:
            self._save()

    async def scan(self, session, url, headers, available):
        if not self.config.enabled or time.monotonic() < self.next_scan:
            return
        self.next_scan = time.monotonic() + SCAN_INTERVAL
        timeout = aiohttp.ClientTimeout(total=2)
        if self.config.klipper_extension and available is not None:
            self.objects.intersection_update(available)
            self.mark_sources("klipper", available)
            candidates = sorted(n for n in available if isinstance(n, str)
                                and NAME.fullmatch(n) and n != OBJECT)
            batch = [OBJECT] if OBJECT in available else []
            if candidates:
                start = self.scan_offset % len(candidates)
                selected = (candidates[start:] + candidates[:start])[:SCAN_BATCH - len(batch)]
                self.scan_offset = start + len(selected)
                batch += selected
            if batch:
                try:
                    async with session.post(url + "/printer/objects/query", headers=headers,
                                            json={"objects": {n: FIELDS for n in batch}},
                                            timeout=timeout) as response:
                        response.raise_for_status()
                        status = (await response.json()).get("result", {}).get("status", {})
                    if isinstance(status, dict):
                        for name in batch:
                            if self.observe_object(name, status.get(name), ingest=False):
                                if name in self.objects or len(self.objects) < 64:
                                    self.objects.add(name)
                            else:
                                self.objects.discard(name)
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError, AttributeError):
                    pass
        if self.config.moonraker_agent:
            try:
                async with session.get(url + "/server/extensions/list", headers=headers, timeout=timeout) as response:
                    response.raise_for_status()
                    agents = (await response.json()).get("result", {}).get("agents")
                if isinstance(agents, list):
                    present = {a["name"] for a in agents if isinstance(a, dict)
                               and isinstance(a.get("name"), str)}
                    self.mark_sources("agent", present)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError, AttributeError):
                pass


def catalog_for_config(values):
    """Read the current printer's catalog and default policy for both CLI editors."""
    catalog = read_catalog(values["KALICO_MONITOR_DB"], values["KALICO_PRINTER_NAME"])
    config = DiscoverySettings.parse({
        key.removeprefix("KALICO_DISCOVERY_").lower(): value
        for key, value in values.items() if key.startswith("KALICO_DISCOVERY_")
    })
    return catalog, config.default_mode


def availability_label(record, lang="zh"):
    labels = {True: ("已观察", "Observed"), False: ("不可用", "Unavailable"),
              None: ("未确认", "Unconfirmed")}
    return labels.get(record.get("available"), labels[None])[lang == "en"]
