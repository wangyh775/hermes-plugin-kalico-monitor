import json

from kalico_monitor.cli_locale import event_description
from kalico_monitor.cli_output import records, use_table
from kalico_monitor.config_ui import configure_session
from kalico_monitor.event_cli import main
from kalico_monitor.event_registry import REGISTRY
from kalico_monitor.setup import defaults
from kalico_monitor.terminal_ui import Terminal


def test_english_menu_does_not_change_config():
    answers = iter(["language", "en", "back"])
    output = []
    ui = Terminal(lambda _: next(answers), output.append, lang="zh")
    values = defaults()
    assert configure_session(values, ui) is None
    assert any("Configuration center" in s for s in output)
    assert any("Events & routing" in s for s in output)
    assert ui.lang == "en"


def test_auto_pipe_and_explicit_table(monkeypatch):
    import sys

    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    assert not use_table("auto")
    assert use_table("table")
    assert not use_table("json")


def test_records_json_preserves_values(capsys):
    data = [{"id": "x", "reason": "中文", "payload": {"a": 1}}]
    records(data, "json", title="test", ascii_only=True, lang="en")
    assert json.loads(capsys.readouterr().out) == data


def test_events_json_and_translation(tmp_path, capsys):
    path = tmp_path / "monitor.env"
    main(["events", "--file", str(path), "--source", "moonraker_lifecycle", "--format", "json",
          "--lang", "en"])
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 6
    assert rows[0]["kind"] == "started"
    assert rows[0]["description"] == REGISTRY["started"].description
    assert event_description(REGISTRY["started"], "en") == "Print started"


def test_events_plain_english(tmp_path, capsys):
    main(["events", "--file", str(tmp_path / "monitor.env"), "--source", "moonraker_lifecycle",
          "--format", "plain", "--lang", "en"])
    output = capsys.readouterr().out
    assert "Print started" in output
    assert "started" in output


def test_table_sanitizes_markup_and_control_characters(capsys):
    records([{"reason": "[red]payload[/red]\x1b"}], "table", title="Test")
    output = capsys.readouterr().out
    assert "[red]payload[/red]" in output
    assert "\\x1b" in output


def test_english_display_preserves_user_values():
    from kalico_monitor.config_ui import display

    ui = Terminal(lambda _: "", lambda _: None, lang="en")
    assert display("KALICO_PRINTER_NAME", "返回", ui) == "返回"
    assert display("KALICO_DIRECT_CHAT_ID", "", ui) == "Inherit Hermes default chat"
