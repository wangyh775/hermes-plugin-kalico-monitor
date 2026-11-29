import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from kalico_monitor.config import Settings
from kalico_monitor.config_ui import edit_event_routes
from kalico_monitor.discovery import (
    DiscoverySettings,
    DynamicDiscovery,
    dynamic_kind,
    entries,
    read_catalog,
)
from kalico_monitor.monitor import Monitor
from kalico_monitor.monitor_cfg import load_cfg
from kalico_monitor.notifier import make_request
from kalico_monitor.policy import parse_modes, routes_for, validate_modes
from kalico_monitor.storage import Outbox
from kalico_monitor.terminal_ui import Terminal


def event(name="alarm", event_id="id:1", **extra):
    return {"schema": 1, "kind": name, "event_id": event_id, **extra}


def agent(name, producer, data):
    return {"jsonrpc": "2.0", "method": "notify_agent_event",
            "params": [{"agent": producer, "event": name, "data": data}]}


def settings(tmp_path, **extra):
    return Settings(printer="PEEK", moonraker_url="http://localhost:7125",
                    moonraker_api_key="", hermes_url="http://localhost:8644/direct",
                    hermes_secret="secret", sqlite_path=tmp_path / "db",
                    disconnect_seconds=25, stall_minutes=0, **extra)


def test_passive_three_transports_and_provenance(tmp_path):
    cfg = settings(tmp_path)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        m = Monitor(cfg, db)
        native = event("notify_vendor_alarm")
        packet = {"jsonrpc": "2.0", "method": native["kind"], "params": [native]}
        assert m.discovery.observe_packet(packet)
        assert not m.discovery.observe_packet(packet)
        assert m.discovery.observe_packet(agent("alarm", "vendor", event()))
        m.discovery.objects.add("vendor")
        m.discovery.observe_status({"vendor": {"events": [event()]}})
        records = db.unrouted()
        assert len(records) == 3
        assert len({row["kind"] for row in records}) == 3
        observed = set()
        for row in records:
            assert routes_for(row["kind"], m.event_modes) == ("direct",)
            body, _ = make_request(row, "secret", "PEEK")
            data = json.loads(body)
            observed.add(data["source_type"])
            assert data["event"]["event_id"] == "id:1"
        assert observed == {"moonraker_native", "external", "klipper_extension"}
    finally:
        db.close()


def test_manifest_before_event_and_restart(tmp_path):
    cfg = settings(tmp_path)
    key = dynamic_kind("klipper", "vibration", "alarm")
    modes = parse_modes(f"{key}=off")
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        d = DynamicDiscovery(db, modes, cfg.discovery)
        assert d.observe_object("vibration", {"event_manifest": {
            "schema": 1, "events": {"alarm": {"severity": "critical"}}}, "events": []})
        assert not db.unrouted()
        assert routes_for(key, modes) == ()
        d.mark_sources("klipper", set())
        assert d.catalog[key]["available"] is False
    finally:
        db.close()
    catalog = read_catalog(cfg.sqlite_path, "PEEK")
    assert entries(catalog)[key].severity == "critical"
    assert not read_catalog(cfg.sqlite_path, "another_printer")
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        modes = parse_modes(f"{key}=both")
        d = DynamicDiscovery(db, modes, cfg.discovery)
        assert d.catalog[key]["available"] is None
        d.objects.add("vibration")
        d.observe_status({"vibration": {"events": [event()]}})
        row = db.unrouted()[0]
        assert row["severity"] == "critical"
        assert routes_for(key, modes) == ("direct", "agent")
    finally:
        db.close()


def test_unknown_sensitive_and_disabled(tmp_path):
    cfg = settings(tmp_path)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        modes = parse_modes("")
        d = DynamicDiscovery(db, modes, cfg.discovery)
        for method in ("notify_status_update", "notify_user_created", "notify_user_changed"):
            assert not d.observe_packet({"jsonrpc": "2.0", "method": method,
                                         "params": [event(method)]})
        assert not d.observe_packet(agent("alarm", "vendor", event(password="secret")))
        assert not d.observe_packet(agent("alarm", "vendor", event(schema=True)))
        assert not d.observe_packet(agent("alarm", "vendor", {"value": 3}))
        assert not d.observe_packet(agent("connected", "vendor", event("connected")))
        assert not d.catalog and not db.unrouted()
        disabled = DynamicDiscovery(db, modes, DiscoverySettings(enabled=False))
        assert not disabled.observe_packet(agent("alarm", "vendor", event()))
    finally:
        db.close()


def test_dynamic_cursor_and_gap(tmp_path):
    cfg = settings(tmp_path)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    boot = "a" * 32

    def record(seq):
        return event(event_id=f"{boot}:{seq}", boot_id=boot, seq=seq)

    try:
        d = DynamicDiscovery(db, parse_modes(""), cfg.discovery)
        d.objects.add("sensor")
        d.observe_status({"sensor": {"events": [record(2), record(1)]}})
        assert len(db.unrouted()) == 2
        d.observe_status({"sensor": {"events": [record(5)]}})
        rows = db.unrouted()
        assert len(rows) == 4
        gap = next(row for row in rows if row["kind"] == "event_gap_detected")
        assert json.loads(gap["payload"])["missing_from"] == 3
        d.observe_status({"sensor": {"events": [record(4), record(5)]}})
        assert len(db.unrouted()) == 5
    finally:
        db.close()


@pytest.mark.asyncio
async def test_scan_manifest_and_subscription_fields(tmp_path):
    cfg = settings(tmp_path)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        m = Monitor(cfg, db)
        status = {"vibration": {"event_manifest": {"schema": 1, "events": {"alarm": {}}}},
                  "heater_bed": {"temperature": 100}, "thermal": {"events": []}}
        response = MagicMock()
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=False)
        response.json = AsyncMock(return_value={"result": {"status": status}})
        agent_response = MagicMock()
        agent_response.__aenter__ = AsyncMock(return_value=agent_response)
        agent_response.__aexit__ = AsyncMock(return_value=False)
        agent_response.json = AsyncMock(return_value={"result": {"agents": []}})
        session = MagicMock()
        session.post.return_value = response
        session.get.return_value = agent_response
        await m.discovery.scan(session, cfg.moonraker_url, {}, set(status))
        key = dynamic_kind("klipper", "vibration", "alarm")
        assert key in m.discovery.catalog
        assert m.discovery.objects == {"vibration", "thermal"}
        objects = m._subscriptions(())[0]["params"]["objects"]
        assert objects["vibration"] == ["event_manifest", "events"]
        assert objects["thermal"] == ["event_manifest", "events"]
        m.discovery.observe_status({"thermal": {"events": [event("overheat")]}})
        thermal = dynamic_kind("klipper", "thermal", "overheat")
        assert thermal in m.discovery.catalog
        assert routes_for(thermal, m.event_modes) == ("direct",)
        assert any(row["kind"] == thermal for row in db.unrouted())
        assert objects["heater_bed"] is None
        assert "filament_force" not in objects
        await m.discovery.scan(session, cfg.moonraker_url, {}, set(status))
        assert session.post.call_count == 1
    finally:
        db.close()


def test_cfg_reserved_name_template_and_editor(tmp_path):
    key = dynamic_kind("agent", "vendor", "alarm")
    path = tmp_path / "monitor.cfg"
    path.write_text(f"[discovery]\nenabled: true\ndefault_mode: direct\n"
                    f"[events]\n{key}: off\n[message {key}]\ntemplate: Alarm {{kind}}\n")
    values, sections = load_cfg(path)
    assert values["KALICO_DISCOVERY_ENABLED"] == "true"
    assert sections[4][key] == "Alarm {kind}"
    validate_modes(parse_modes(values["KALICO_EVENT_MODES"]))
    with pytest.raises(ValueError):
        validate_modes({"unknown": "direct"})
    db = Outbox(tmp_path / "db", "PEEK")
    try:
        d = DynamicDiscovery(db, parse_modes(""), DiscoverySettings())
        d.observe_packet(agent("alarm", "vendor", event()))
        output = []
        answers = iter(["external", "back", "save"])
        ui = Terminal(ask=lambda _: next(answers), out=output.append, lang="zh")
        assert edit_event_routes("", ui, catalog=d.catalog) == ""
        assert any(key in line and "动态" in line and "DIRECT" in line for line in output)
    finally:
        db.close()
    path.write_text("[discovery]\ndefault_mode: agent\n")
    with pytest.raises(ValueError):
        load_cfg(path)


def test_unified_configuration_and_message_editor(tmp_path, capsys):
    from kalico_monitor.config_ui import configure_session
    from kalico_monitor.event_cli import main
    from kalico_monitor.extension_ui import ExtensionDraft, messages_menu
    from kalico_monitor.setup import defaults, read_env, save_local_config

    env = tmp_path / "monitor.env"
    cfg = env.with_suffix(".cfg")
    values = defaults()
    values.update(KALICO_MONITOR_DB=str(tmp_path / "db"), KALICO_PRINTER_NAME="PEEK",
                  HERMES_WEBHOOK_SECRET="x" * 32)
    db = Outbox(tmp_path / "db", "PEEK")
    key = dynamic_kind("agent", "vendor", "alarm")
    try:
        d = DynamicDiscovery(db, parse_modes(""), DiscoverySettings())
        assert d.observe_packet(agent("alarm", "vendor", event()))
        save_local_config(env, values)
        cfg.write_text(cfg.read_text() + "\n[discovery]\ndefault_mode: direct\n")
        values = read_env(env)
        draft = ExtensionDraft(cfg, env_path=env)
        answers = iter(["events", "external", f"event:{key}", "off", "back", "save", "save", "y"])
        output = []
        pending = configure_session(values, Terminal(ask=lambda _: next(answers), out=output.append, lang="en"),
                                    draft=draft)
        assert parse_modes(pending["KALICO_EVENT_MODES"])[key] == "off"
        assert any("Dynamic / Observed" in line for line in output)
        answers = iter(["alarm", f"event:{key}", "template", "{printer} / {kind}", "y",
                        "preview", "back", "", "back"])
        messages_menu(draft, pending, Terminal(ask=lambda _: next(answers), out=output.append, lang="en"))
        assert draft.sections(pending)[4][key] == "{printer} / {kind}"
        assert any("PEEK / " + key in line for line in output)
        save_local_config(env, pending, extensions=draft.text)
        assert read_env(env)["KALICO_DISCOVERY_DEFAULT_MODE"] == "direct"
        main(["events", "--file", str(env), "--source", "external", "--format", "json"])
        rows = json.loads(capsys.readouterr().out)
        row = next(row for row in rows if row["kind"] == key)
        assert row["dynamic"] is True and row["available"] is True and row["mode"] == "off"
        main(["events", "--file", str(env), "--source", "external", "--format", "table", "--lang", "en"])
        assert "Observed" in capsys.readouterr().out
        main(["events", "--file", str(env), "--info", key])
        assert json.loads(capsys.readouterr().out)["dynamic"] is True
    finally:
        db.close()


def filament_event(seq, kind, **extra):
    boot = "c" * 32
    return {"schema": 1, "boot_id": boot, "seq": seq, "event_id": f"{boot}:{seq}",
            "kind": kind, **extra}


def filament_packet(data, method=None):
    return {"jsonrpc": "2.0", "method": method or "notify_filament_force_" + data["kind"],
            "params": [data]}


def test_filament_manifest_automatic_registration_without_old_switch(tmp_path):
    cfg = settings(tmp_path)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        m = Monitor(cfg, db)
        manifest = {"schema": 1, "events": {"pause": {"severity": "warning"},
                    "resume": {"severity": "info"}, "jam_detected": {"severity": "warning"}}}
        response = MagicMock()
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=False)
        response.json = AsyncMock(return_value={"result": {"status": {
            "filament_force": {"event_manifest": manifest, "events": []}}}})
        agent_response = MagicMock()
        agent_response.__aenter__ = AsyncMock(return_value=agent_response)
        agent_response.__aexit__ = AsyncMock(return_value=False)
        agent_response.json = AsyncMock(return_value={"result": {"agents": []}})
        session = MagicMock()
        session.post.return_value = response
        session.get.return_value = agent_response
        import asyncio

        asyncio.run(m.discovery.scan(session, cfg.moonraker_url, {}, {"filament_force"}))
        keys = [dynamic_kind("klipper", "filament_force", name) for name in ("pause", "resume")]
        assert set(m.discovery.catalog) == set(keys)
        assert all(routes_for(key, m.event_modes) == ("direct",) for key in keys)
        assert not db.unrouted()
        assert m._subscriptions(())[0]["params"]["objects"]["filament_force"] == ["event_manifest", "events"]
        assert read_catalog(cfg.sqlite_path, cfg.printer).keys() == m.discovery.catalog.keys()
        old = filament_event(1, "jam_detected", window={"samples": [[0, 1]]})
        pause = filament_event(2, "pause", incident_id=old["event_id"])
        m.discovery.observe_status({"filament_force": {"events": [old, pause]}})
        assert [row["kind"] for row in db.unrouted()] == [keys[0]]
    finally:
        db.close()


@pytest.mark.parametrize("native_first", [False, True])
def test_filament_both_paths_preserve_identity_and_incident(tmp_path, native_first):
    cfg = settings(tmp_path, watch_nozzle_force=True)
    db = Outbox(cfg.sqlite_path, cfg.printer)
    first = filament_event(1, "jam_detected", window={"samples": [[0, 4200]]})
    pause = filament_event(2, "pause", incident_id=first["event_id"], pause_id="fault:1")
    resume = filament_event(3, "resume", incident_id=first["event_id"], resume_mode="manual")
    future = filament_event(4, "future_alarm", incident_id=first["event_id"])
    values = [first, pause, resume, future]
    key = dynamic_kind("klipper", "filament_force", "pause")
    try:
        m = Monitor(cfg, db)
        if native_first:
            for value in values:
                assert m.discovery.observe_packet(filament_packet(value))
        m.discovery.observe_status({"filament_force": {"events": values}})
        for value in values:
            assert not m.discovery.observe_packet(filament_packet(value))
        rows = db.unrouted()
        assert len(rows) == 4
        assert {row["incident_key"] for row in rows} == {"filament_force:" + first["event_id"]}
        assert {row["kind"] for row in rows} == {"filament_jam_detected", key,
            dynamic_kind("klipper", "filament_force", "resume"),
            dynamic_kind("klipper", "filament_force", "future_alarm")}
        assert next(json.loads(row["payload"]) for row in rows if row["kind"] == key) == pause
        assert db.get_meta("filament_cursors_v1", {})[first["boot_id"]] == 4
    finally:
        db.close()
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        m = Monitor(cfg, db)
        assert key in m.discovery.catalog
        m.discovery.observe_status({"filament_force": {"events": values}})
        assert not m.discovery.observe_packet(filament_packet(pause))
        assert len(db.unrouted()) == 4
    finally:
        db.close()


def test_filament_legacy_and_discovery_flags_and_invalid_payload(tmp_path):
    key = dynamic_kind("klipper", "filament_force", "pause")
    cfg = settings(tmp_path, watch_nozzle_force=True, event_modes=f"{key}=off")
    db = Outbox(cfg.sqlite_path, cfg.printer)
    try:
        m = Monitor(cfg, db)
        first = filament_event(1, "jam_detected", window={"samples": [[0, 10]]})
        pause = filament_event(2, "pause")
        assert not m.discovery.observe_packet(filament_packet(pause, "notify_filament_force_resume"))
        bad = filament_event(2, "pause", window={"samples": [[0, float("nan")]]})
        assert not m.discovery.observe_packet(filament_packet(bad))
        m.discovery.observe_status({"filament_force": {"events": [first, pause]}})
        assert routes_for(key, m.event_modes) == ()
        assert len(db.unrouted()) == 2
        assert not m.discovery.observe_packet(filament_packet(filament_event(3, "future", password="hidden")))
        assert len(db.unrouted()) == 2
    finally:
        db.close()
    other = Outbox(tmp_path / "disabled.db", cfg.printer)
    try:
        d = DynamicDiscovery(other, parse_modes(""), DiscoverySettings(enabled=False), filament_legacy=True)
        d.observe_status({"filament_force": {"events": [first, pause]}})
        assert not d.catalog
        assert [row["kind"] for row in other.unrouted()] == ["filament_jam_detected"]
        assert not d.observe_packet(filament_packet(pause))
    finally:
        other.close()
