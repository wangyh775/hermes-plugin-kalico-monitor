import pytest

from kalico_monitor.extension_ui import ExtensionDraft, edit_message, edit_rule, replace_section
from kalico_monitor.monitor_cfg import cfg_path
from kalico_monitor.setup import defaults, save_local_config
from kalico_monitor.terminal_ui import Terminal


def scripted(*answers):
    it = iter(answers)
    output = []
    return Terminal(lambda _: next(it), output.append), output


def valid_values():
    values = defaults()
    values["HERMES_WEBHOOK_SECRET"] = "s" * 32
    return values


def rule_options():
    return dict(source="moonraker", object="extruder", field="temperature",
                condition="gt", threshold="350", mode="direct")


def test_new_rule_is_staged_and_can_be_saved_with_override(tmp_path):
    env = tmp_path / "monitor.env"
    values = valid_values()
    draft = ExtensionDraft(cfg_path(env))
    ui, _ = scripted("hot", "extruder", "temperature", "gt", "350", "5", "10",
                     "warning", "direct", "y")
    edit_rule(draft, values, ui)
    assert draft.changed and not cfg_path(env).exists()
    values["KALICO_EVENT_MODES"] = "hot=off"
    save_local_config(env, values, extensions=draft.text)
    assert ExtensionDraft(cfg_path(env)).sections(values)[1][0].name == "hot"


def test_invalid_candidate_leaves_draft_unchanged(tmp_path):
    draft = ExtensionDraft(tmp_path / "monitor.cfg")
    values = valid_values()
    with pytest.raises(ValueError):
        draft.update(values, lambda p: replace_section(p, "event bad",
                     {**rule_options(), "threshold": "NaN"}))
    assert not draft.changed


def test_delete_referenced_rule_is_rejected(tmp_path):
    draft = ExtensionDraft(tmp_path / "monitor.cfg")
    values = valid_values()
    draft.update(values, lambda p: replace_section(p, "event hot", rule_options()))
    values["KALICO_EVENT_MODES"] = "hot=direct"
    with pytest.raises(ValueError):
        draft.update(values, lambda p: p.remove_section("event hot"))
    assert draft.sections(values)[1][0].name == "hot"


def test_message_template_preview_and_reset(tmp_path):
    draft = ExtensionDraft(tmp_path / "monitor.cfg")
    values = valid_values()
    ui, output = scripted("template", "{printer} / {kind} / {reason}", "y",
                          "preview", "reset", "y", "back")
    edit_message(draft, values, "filament_jam_confirmed", ui)
    assert any("PEEK-01 / filament_jam_confirmed / 仅用于预览" in line for line in output)
    assert not draft.changed


def test_concurrent_cfg_change_rejected(tmp_path):
    cfg = tmp_path / "monitor.cfg"
    draft = ExtensionDraft(cfg)
    cfg.write_text("# another writer\n")
    with pytest.raises(ValueError):
        draft.assert_unchanged()


def test_extension_transaction_rolls_back_on_env_failure(tmp_path, monkeypatch):
    from kalico_monitor import setup

    env = tmp_path / "monitor.env"
    values = valid_values()
    save_local_config(env, values)
    cfg = cfg_path(env)
    original = cfg.read_bytes()
    draft = ExtensionDraft(cfg)
    draft.update(values, lambda p: replace_section(p, "event hot", rule_options()))

    def fail(*args):
        raise OSError("injected")

    monkeypatch.setattr(setup, "save_env", fail)
    with pytest.raises(OSError):
        save_local_config(env, values, extensions=draft.text)
    assert cfg.read_bytes() == original


def test_symlink_draft_refuses_read(tmp_path):
    target = tmp_path / "target"
    target.write_text("[monitor]\n")
    link = tmp_path / "monitor.cfg"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        ExtensionDraft(link)


def test_apply_result_distinguishes_skip_and_warning():
    from kalico_monitor.terminal_ui import show_apply_result

    ui, output = scripted()
    show_apply_result([], [], service_managed=False, checks_run=False, ui=ui)
    assert any("[SKIP] 未管理" in line for line in output)
    assert any("[SKIP] 网络" in line for line in output)
    assert not any("[PASS] 已通过本次" in line for line in output)
    ui, output = scripted()
    show_apply_result([], ["测试通知失败"], ui=ui)
    assert any("[WARN] 测试通知失败" in line for line in output)
    assert any("不是安装回滚" in line for line in output)
