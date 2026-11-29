"""Shared CLI flow, registry semantics and plain terminal safety."""
from kalico_monitor.config_ui import configure_session, edit_event_routes
from kalico_monitor.policy import parse_modes
from kalico_monitor.setup import defaults
from kalico_monitor.terminal_ui import Terminal


def scripted(*answers):
    iterator = iter(answers)
    output = []
    return Terminal(lambda _: next(iterator), output.append), output


def test_native_inherit_removes_override_and_keeps_default_off():
    ui, _ = scripted("moonraker_native", "notify_gcode_response", "inherit", "back", "save")
    result = parse_modes(edit_event_routes("default=both,notify_gcode_response=direct", ui))
    assert result == {"default": "both"}


def test_catalog_only_event_is_not_editable():
    ui, output = scripted("moonraker_native", "notify_status_update", "back", "save")
    assert edit_event_routes("default=direct", ui) == "default=direct"
    assert any("不支持转发" in line for line in output)


def test_search_and_cancel_does_not_modify_routes():
    ui, _ = scripted("search", "堵头", "filament_jam_confirmed", "both", "back", "back")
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
