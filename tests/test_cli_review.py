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
