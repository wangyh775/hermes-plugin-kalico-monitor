"""Fault injection and regression coverage for the G review."""
import sqlite3

import pytest

from kalico_monitor import bootstrap, setup
from kalico_monitor.config_transaction import check_paths
from kalico_monitor.extension_ui import ExtensionDraft, edit_message, replace_section
from kalico_monitor.inspect_db import main as inspect_main
from kalico_monitor.monitor_cfg import cfg_path
from kalico_monitor.terminal_ui import Terminal


def values():
    result = setup.defaults()
    result["HERMES_WEBHOOK_SECRET"] = "s" * 32
    return result


def test_env_stale_snapshot_rejected(tmp_path):
    env = tmp_path / "monitor.env"
    setup.save_local_config(env, values())
    draft = ExtensionDraft(cfg_path(env), env_path=env)
    env.write_text(env.read_text() + "# external edit\n")
    with pytest.raises(ValueError, match="changed on disk"):
        setup.save_local_config(env, values(), expected=draft.snapshots)
    assert "# external edit" in env.read_text()


def test_local_keyboard_interrupt_restores_pair(tmp_path, monkeypatch):
    env = tmp_path / "monitor.env"
    setup.save_local_config(env, values())
    original = {p: p.read_bytes() for p in (env, cfg_path(env))}

    def interrupted(path, _values):
        path.write_text("partial")
        raise KeyboardInterrupt

    monkeypatch.setattr(setup, "save_env", interrupted)
    with pytest.raises(KeyboardInterrupt):
        setup.save_local_config(env, {**values(), "KALICO_PRINTER_NAME": "changed"})
    assert all(p.read_bytes() == old for p, old in original.items())


def test_alias_targets_rejected(tmp_path):
    env = tmp_path / "monitor.env"
    env.write_text("original")
    cfg = cfg_path(env)
    cfg.hardlink_to(env)
    with pytest.raises(ValueError, match="hard-linked"):
        check_paths([env, cfg])


def test_dangling_symlink_rejected(tmp_path):
    env = tmp_path / "monitor.env"
    env.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError, match="symbolic link"):
        setup.read_env(env)


def test_cancel_message_fields_preserves_inheritance(tmp_path):
    draft = ExtensionDraft(tmp_path / "monitor.cfg")
    answers = iter(["fields", "back", "back"])
    edit_message(draft, values(), "started",
                 Terminal(lambda _: next(answers), lambda _: None))
    assert not draft.changed


def test_lossy_template_rejected(tmp_path):
    draft = ExtensionDraft(tmp_path / "monitor.cfg")
    with pytest.raises(ValueError, match="round-trip"):
        draft.update(values(), lambda p: replace_section(
            p, "message started", {"template": "{printer}\n# user text"}))
    assert not draft.changed


def test_bootstrap_interrupt_restores_configs(tmp_path, monkeypatch):
    home = tmp_path / "hermes"
    home.mkdir()
    config = home / "config.yaml"
    config.write_text("platforms: {}\n")
    env = tmp_path / "monitor.env"
    setup.save_local_config(env, values())
    originals = {p: p.read_bytes() for p in (env, cfg_path(env), config)}
    monkeypatch.setattr(bootstrap.platform, "system", lambda: "Linux")
    monkeypatch.setattr(bootstrap.shutil, "which", lambda _: "/usr/bin/mock")

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(bootstrap, "restart_gateway", interrupt)
    monkeypatch.setattr(bootstrap, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        bootstrap.configure(tmp_path, home, "http://localhost:7125", "new",
                            "both", "", env, config, manage_service=False,
                            test_connections=False)
    assert all(p.read_bytes() == old for p, old in originals.items())


def test_inspect_db_without_daemon_secret(tmp_path, monkeypatch, capsys):
    db = tmp_path / "alerts.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE metadata (key TEXT, value TEXT)")
        conn.execute("INSERT INTO metadata VALUES ('storage_health', 'ok')")
    env = tmp_path / "monitor.env"
    env.write_text(f"KALICO_MONITOR_DB={db}\n")
    monkeypatch.delenv("HERMES_WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("KALICO_MONITOR_DB", raising=False)
    inspect_main(["storage", "status", "--file", str(env), "--format", "json"])
    assert '"value": "ok"' in capsys.readouterr().out


def test_terminal_escapes_control_sequences():
    output = []
    Terminal(lambda _: "", output.append).line("x\x1b[2Jy")
    assert output == ["x\\x1b[2Jy"]


def test_backup_private_from_creation(tmp_path, monkeypatch):
    import stat

    source = tmp_path / "config.yaml"
    source.write_text("secret: example")
    source.chmod(0o644)
    original_copy = bootstrap.shutil.copyfileobj
    observed = []

    def inspect_permissions(src, dest):
        observed.append(stat.S_IMODE(__import__("os").fstat(dest.fileno()).st_mode))
        return original_copy(src, dest)

    monkeypatch.setattr(bootstrap.shutil, "copyfileobj", inspect_permissions)
    backup = bootstrap.backup(source)
    assert observed == [0o600]
    assert backup.read_bytes() == source.read_bytes()


def test_duplicate_default_message_alias_fails(tmp_path):
    from kalico_monitor.custom_config import load_sections

    cfg = tmp_path / "monitor.cfg"
    cfg.write_text("[message]\nfields: printer\n[message default]\nfields: kind\n")
    with pytest.raises(ValueError, match="Duplicate message"):
        load_sections(cfg)


def test_actual_questionary_keys_in_virtual_terminal():
    import os
    import subprocess
    import sys

    script = r"""
import sys
from unittest.mock import patch
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from kalico_monitor.terminal_ui import Choice, Terminal
with patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True):
    ui = Terminal(lang="en")
    assert ui.rich
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_text("\x1b[B\r")
        assert ui.choose("Pick", [Choice("a", "A"), Choice("b", "B")], "a") == "b"
        pipe.send_text(" \r")
        assert ui.checklist("Pick", [Choice("a", "A"), Choice("b", "B")], []) == ["a"]
        pipe.send_text("\x03")
        try:
            ui.choose("Cancel", [Choice("a", "A")])
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("Ctrl+C did not cancel")
"""
    env = dict(os.environ, TERM="xterm-256color")
    env.pop("NO_COLOR", None)
    env.pop("KALICO_MONITOR_PLAIN", None)
    result = subprocess.run([sys.executable, "-c", script], capture_output=True,
                            text=True, env=env, timeout=15)
    assert result.returncode == 0, result.stderr
