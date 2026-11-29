"""Shared CLI flow, registry semantics and plain terminal safety."""
from kalico_monitor.config_ui import configure_session, edit_event_routes
from kalico_monitor.custom_config import EventRule
from kalico_monitor.policy import parse_modes
from kalico_monitor.setup import defaults
from kalico_monitor.terminal_ui import Terminal


def scripted(*answers):
    iterator = iter(answers)
    output = []
    return Terminal(lambda _: next(iterator), output.append), output


def test_native_inherit_removes_override_and_keeps_default_off():
    ui, _ = scripted("moonraker_native", "event:notify_gcode_response", "inherit", "back", "save")
    result = parse_modes(edit_event_routes("default=both,notify_gcode_response=direct", ui))
    assert result == {"default": "both"}


def test_catalog_only_event_is_not_editable():
    ui, output = scripted("moonraker_native", "event:notify_status_update", "back", "save")
    assert edit_event_routes("default=direct", ui) == "default=direct"
    assert any("不支持转发" in line for line in output)


def test_search_and_cancel_does_not_modify_routes():
    ui, _ = scripted("search", "堵头", "event:filament_jam_confirmed", "both", "back", "back")
    assert edit_event_routes("default=direct", ui) == "default=direct"


def test_shared_editor_diff_hides_secrets():
    values = defaults()
    values["HERMES_WEBHOOK_SECRET"] = "s" * 32
    ui, output = scripted("hermes", "HERMES_WEBHOOK_SECRET", "generate", "back", "save", "y")
    changes = configure_session(values, ui, apply=True)
    assert set(changes) == {"HERMES_WEBHOOK_SECRET"}
    assert changes["HERMES_WEBHOOK_SECRET"] != values["HERMES_WEBHOOK_SECRET"]
    assert changes["HERMES_WEBHOOK_SECRET"] not in "\n".join(output)
    assert values["HERMES_WEBHOOK_SECRET"] not in "\n".join(output)


def test_no_legacy_force_switch_in_menu():
    values = defaults()
    ui, output = scripted("monitor", "back", "back")
    assert configure_session(values, ui) is None
    assert not any("喷嘴力监控" in line for line in output)


def test_status_selection_preserves_existing_order():
    values = defaults()
    values["HERMES_WEBHOOK_SECRET"] = "x" * 32
    values["KALICO_STATUS_FIELDS"] = "file,state"
    ui, _ = scripted("status", "KALICO_STATUS_FIELDS", "save", "back", "save", "y")
    assert configure_session(values, ui)["KALICO_STATUS_FIELDS"] == "file,state"


def test_custom_rule_named_back_can_be_selected():
    rule = EventRule("back", "extruder", "temperature", "gt", 300, 5, 10, "warning", "off")
    ui, _ = scripted("custom_rule", "event:back", "direct", "back", "save")
    assert parse_modes(edit_event_routes("default=direct", ui, [rule]))["back"] == "direct"


def test_custom_rule_inherits_its_own_mode():
    rule = EventRule("hot", "extruder", "temperature", "gt", 300, 5, 10, "warning", "off")
    ui, output = scripted("custom_rule", "event:hot", "inherit", "back", "save")
    assert "hot" not in parse_modes(edit_event_routes("default=direct,hot=both", ui, [rule]))
    assert any("OFF (继承)" in line for line in output)


def test_http_status_invalidated_after_url_edit(monkeypatch):
    from kalico_monitor import setup

    monkeypatch.setattr(setup, "test_moonraker", lambda *_: True)
    values = defaults()
    ui, output = scripted("test", "printer", "MOONRAKER_URL", "http://other:7125",
                          "back", "back", "y")
    assert configure_session(values, ui) is None
    assert any("HTTP 已验证" in line for line in output)
    assert any("http://other:7125 · 未测试" in line for line in output)


def test_rich_backend_constructs_and_respects_plain_override(monkeypatch):
    import sys

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("KALICO_MONITOR_PLAIN", raising=False)
    assert Terminal().rich
    monkeypatch.setenv("KALICO_MONITOR_PLAIN", "1")
    assert not Terminal().rich
