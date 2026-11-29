"""Read-only bridge for the filament_force Klippy status event journal."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .event_registry import BUILTINS
from .events import Alert
from .status_fields import number as finite
from .storage import Outbox

OBJECT = "filament_force"
EVENT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}")
NOTIFY_PREFIX = "notify_filament_force_"
EVENTS = {
    kind.removeprefix("filament_"): (entry.description, entry.severity)
    for kind, entry in BUILTINS.items() if entry.source_type == "klipper_extension"
}


def valid_event(event: Any, *, allow_unknown=False) -> bool:
    if not isinstance(event, dict) or type(event.get("schema")) is not int or event["schema"] != 1:
        return False
    boot, seq = event.get("boot_id"), event.get("seq")
    if (not isinstance(boot, str) or len(boot) != 32
        or any(c not in "0123456789abcdef" for c in boot)
        or type(seq) is not int or not 0 < seq < 2**63
        or event.get("event_id") != f"{boot}:{seq}"
        or not isinstance(event.get("kind"), str)
        or not EVENT_NAME.fullmatch(event["kind"])
        or (not allow_unknown and event["kind"] not in EVENTS)):
        return False
    window = event.get("window")
    if event["kind"] in ("jam_detected", "runout_detected", "sensor_fault") and not isinstance(window, dict):
        return False
    if window is not None:
        if not isinstance(window, dict):
            return False
        samples = window.get("samples")
        if not isinstance(samples, list) or len(samples) > 2048:
            return False
        if any(not isinstance(row, list) or len(row) != 2
               or any(finite(x) is None for x in row) for row in samples):
            return False
    try:
        return len(json.dumps(event, allow_nan=False, ensure_ascii=False).encode('utf-8')) <= 256_000
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
        return False


def detail(event: dict) -> str:
    title, _ = EVENTS.get(event["kind"], (f"filament_force: {event['kind']}", "info"))
    lines = [title, f"事件 ID：{event['event_id']}"]
    for key, label, unit in (
        ("source", "检测来源", ""), ("layer", "层数", ""),
        ("force_g", "触发受力", " gf"), ("e_speed_mm_s", "触发 E 速度", " mm/s"),
        ("diagnostic_speed_mm_s", "诊断 E 速度", " mm/s"),
        ("result", "诊断结果", ""), ("reason", "失败原因", ""),
        ("step_mm", "单次 Z 补偿", " mm"), ("total_mm", "累计 Z 补偿", " mm"),
        ("sensor", "传感器", ""), ("sensor_last_sample_age_s", "采样数据年龄", " s"),
        ("previous_state", "前一恢复状态", ""),
        ("pause_id", "暂停 ID", ""), ("pause_reason", "暂停原因", ""),
        ("pause_owner", "暂停所有者", ""), ("resume_mode", "恢复方式", ""),
    ):
        value = event.get(key)
        if isinstance(value, str) or finite(value) is not None:
            lines.append(f"{label}：{str(value)[:100]}{unit}")
    window = event.get("window")
    if isinstance(window, dict):
        lines.append(f"受力窗口：{window.get('duration_s', 0)} s，"
                     f"{window.get('sample_count', 0)} 原始点，"
                     f"{len(window.get('samples', []))} 传输点")
    return "\n".join(lines)[:1500]


class FilamentEventTracker:
    def __init__(self, store: Outbox, discovery=None, *, legacy=True):
        self.store = store
        self.discovery = discovery
        self.legacy = legacy
        self.last_events = None
        self.seen_ids = set()

    def observe(self, status: dict, state: dict, *, source_method=None) -> int:
        obj = status.get(OBJECT)
        events = obj.get("events") if isinstance(obj, dict) else None
        if not isinstance(events, list) or events is self.last_events:
            return 0
        count = self.observe_events(events, state, source_method=source_method,
                                    allow_discovery=self.discovery is not None and
                                    self.discovery.config.enabled and self.discovery.config.klipper_extension)
        self.last_events = events
        return count

    def observe_events(self, events, state, *, source_method=None, allow_discovery=False):
        count = 0
        cursor = self.store.get_meta("filament_cursors_v1", {})
        cursor = dict(cursor) if isinstance(cursor, dict) else {}
        valid = []
        for event in events:
            event_id = event.get("event_id") if isinstance(event, dict) else None
            if isinstance(event_id, str) and event_id in self.seen_ids:
                continue
            if not valid_event(event, allow_unknown=True):
                try:
                    raw = json.dumps(event, ensure_ascii=True, default=str)
                except (TypeError, ValueError, RecursionError):
                    raw = "<unserializable journal event>"
                key = hashlib.sha256(raw.encode()).hexdigest()
                self.store.quarantine(key, "filament_force", "invalid journal event", raw[:1000])
                continue
            if event["kind"] not in EVENTS and allow_discovery and self.discovery is not None:
                from .discovery import safe_payload

                if not safe_payload(event, limit=256_000):
                    continue
            valid.append(event)
        for event in sorted(valid, key=lambda item: (item["boot_id"], item["seq"])):
            boot, seq = event["boot_id"], event["seq"]
            last = cursor.get(boot, 0)
            kind = event["kind"]
            if kind in EVENTS:
                key = "filament_" + kind if self.legacy else None
                severity = EVENTS[kind][1]
            elif allow_discovery and self.discovery is not None:
                key = self.discovery.register_filament(kind, event.get("severity", "info"))
                severity = self.discovery.entry(key).severity if key else "info"
            else:
                key, severity = None, "info"
            # Intentionally disabled/unsupported events still occupy source sequence
            # numbers. Do not report them as transport gaps.
            if key is None:
                if seq > last:
                    cursor[boot] = seq
                    self.store.set_meta("filament_cursors_v1", cursor)
                continue
            gap = None
            if seq > last + 1 and boot in cursor:
                gap = Alert("event_gap_detected", 0, "", f"filament_force {boot}: {last+1}..{seq-1} missing",
                            "warning", source_id=f"{boot}:{last+1}:{seq-1}",
                            payload={"boot_id": boot, "missing_from": last+1, "missing_to": seq-1},
                            trigger="extension_journal_gap")
            filename = event.get("filename") or state.get("filename", "")
            filename = filename[:180] if isinstance(filename, str) else ""
            generation = state.get("generation", 0)
            if type(generation) is not int:
                generation = 0
            alert = Alert(kind=key, generation=generation,
                          filename=filename, detail=detail(event),
                          severity=severity, source_id=event["event_id"],
                          payload=event, trigger="extension_journal", source_method=source_method)
            if seq <= last and self.store.has_alert(alert):
                self.seen_ids.add(event["event_id"])
                continue
            if seq > last:
                cursor[boot] = seq
            count += int(self.store.journal_checkpoint(cursor, alert, gap))
            self.seen_ids.add(event["event_id"])
        if len(self.seen_ids) > 4096:
            self.seen_ids = {item["event_id"] for item in valid}
        return count
