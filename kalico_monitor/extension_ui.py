"""Staged CFG extension editing; no I/O except loading the initial snapshot."""
from __future__ import annotations

import copy
from pathlib import Path

from .cli_locale import event_description
from .config_transaction import assert_current, check_paths, snapshot
from .custom_config import (
    COMPARATORS,
    MESSAGE_FIELDS,
    NAME,
    SEVERITIES,
    _parser,
    extension_text,
    parse_field_list,
    validate_template,
)
from .discovery import catalog_for_config
from .discovery import entries as discovered_entries
from .event_registry import REGISTRY, definition, is_discovered_name, metadata
from .message_templates import LABELS, render_direct_message
from .monitor_cfg import validated_content
from .terminal_ui import Choice, Terminal


class ExtensionDraft:
    def __init__(self, path: Path, *, env_path: Path | None = None):
        self.path = path
        targets = [path] + ([env_path] if env_path is not None else [])
        check_paths(targets)
        self.snapshots = {p: snapshot(p) for p in targets}
        self.parser = _parser(path)
        self.original = extension_text(self.parser)
        self.assert_unchanged()

    @property
    def text(self):
        return extension_text(self.parser)

    @property
    def changed(self):
        return bool(self.diff())

    def assert_unchanged(self):
        assert_current(self.snapshots)

    def rules(self):
        # Navigation must allow legacy ENV route cleanup before full validation.
        from .custom_config import load_sections

        candidate = copy.deepcopy(self.parser)
        candidate.remove_section("events")
        return load_sections(self.path, candidate)[1]

    def sections(self, values, parser=None):
        candidate = self.parser if parser is None else parser
        return validated_content(self.path, values, extension_text(candidate))[1]

    def update(self, values, edit):
        candidate = copy.deepcopy(self.parser)
        edit(candidate)
        self.sections(values, candidate)
        # ConfigParser treats comment-prefixed lines as comments even when indented.
        # Reject lossy multiline values rather than silently changing a template.
        roundtrip = _parser_from_text(extension_text(candidate))
        from .custom_config import BASE_SECTIONS
        expected = {name: dict(candidate.items(name)) for name in candidate.sections()
                    if name not in BASE_SECTIONS}
        if expected != {name: dict(roundtrip.items(name)) for name in roundtrip.sections()}:
            raise ValueError("Template cannot round-trip through monitor.cfg (check comment lines)")
        self.parser = candidate

    def diff(self):
        before = _parser_from_text(self.original)
        after = _parser_from_text(self.text)
        return [(name, "新增" if not before.has_section(name) else
                 "删除" if not after.has_section(name) else "修改")
                for name in sorted(set(before.sections()) | set(after.sections()))
                if (dict(before.items(name)) if before.has_section(name) else None)
                != (dict(after.items(name)) if after.has_section(name) else None)]


def _parser_from_text(text):
    import configparser

    parser = configparser.ConfigParser(interpolation=None, strict=True, delimiters=(":", "="))
    parser.optionxform = str
    parser.read_string(text)
    return parser


def replace_section(parser, section, options):
    if not parser.has_section(section):
        parser.add_section(section)
    else:
        for key in list(parser[section]):
            parser.remove_option(section, key)
    for key, value in options.items():
        parser.set(section, key, value)


def edit_rule(draft: ExtensionDraft, values, ui: Terminal, name=None):
    if name is None:
        name = ui.text("事件名称（字母开头，留空取消）：")
        if not name:
            return
        if (not NAME.fullmatch(name) or name == "default" or name in REGISTRY
                or is_discovered_name(name) or name == "nozzle_force_anomaly"
                or draft.parser.has_section(f"event {name}")):
            raise ValueError("名称无效、保留或已存在")
    section = f"event {name}"
    previous = dict(draft.parser.items(section)) if draft.parser.has_section(section) else {}
    options = {"source": "moonraker"}
    for key, label, default in (
        ("object", "Moonraker 状态对象", "temperature_sensor chamber"),
        ("field", "监测字段", "temperature"),
        ("condition", "比较方式", "gt"),
        ("threshold", "数值阈值", ""),
        ("duration", "持续时间（秒）", "0"),
        ("cooldown", "冷却时间（秒）", "0"),
        ("severity", "严重等级", "warning"),
        ("mode", "默认通知策略", "direct"),
    ):
        current = previous.get(key, default)
        if key in {"condition", "severity", "mode"}:
            allowed = {"condition": sorted(COMPARATORS), "severity": sorted(SEVERITIES),
                       "mode": ["off", "direct", "agent", "both"]}[key]
            value = ui.choose(label, [Choice(v, v) for v in allowed] +
                              [Choice("back", "取消本次编辑")], current)
            if value == "back":
                return
        else:
            value = ui.text(f"{ui.t(label)} [{current}]" +
                            (" (Enter keeps):" if ui.lang == "en" else "（回车保留）：")) or current
        # Reject values which could inject additional INI options/sections.
        if any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("规则字段不能包含控制字符")
        options[key] = value
    for key, value in options.items():
        ui.line(f"{key}: {value}")
    if ui.confirm("暂存此规则？对象和字段是否实际存在仍需在打印机上验证。"):
        draft.update(values, lambda parser: replace_section(parser, section, options))


def rules_menu(draft: ExtensionDraft, values, ui: Terminal):
    while True:
        rules = draft.sections(values)[1]
        ui.heading("CUSTOM EVENTS", f"{len(rules)}/32 " + ("rules · Moonraker numeric conditions" if ui.lang == "en"
                                               else "条规则 · 仅 Moonraker 数值条件"))
        choice = ui.choose("自定义事件", [Choice("new", "新增规则")] +
                           [Choice(f"rule:{r.name}", f"{r.name} · {r.object}.{r.field}")
                            for r in rules] + [Choice("back", "返回")])
        if choice == "back":
            return
        try:
            if choice == "new":
                edit_rule(draft, values, ui)
            else:
                name = choice.removeprefix("rule:")
                action = ui.choose(name, [Choice("edit", "编辑规则"), Choice("delete", "删除规则"),
                                          Choice("back", "返回")])
                if action == "edit":
                    edit_rule(draft, values, ui, name)
                elif action == "delete" and ui.confirm("删除此规则？仍有引用时将拒绝删除。"):
                    draft.update(values, lambda p, name=name: p.remove_section(f"event {name}"))
        except ValueError as exc:
            ui.line(f"{ui.t('未暂存')}：{exc}", "error")


def message_preview(draft, values, kind, ui):
    fields, rules, _, _, templates = draft.sections(values)
    event_kind = "filament_jam_confirmed" if kind == "default" else kind
    catalog, _ = catalog_for_config(values)
    entry = discovered_entries(catalog).get(event_kind) or definition(event_kind, rules)
    selected = fields.get(event_kind, fields.get("default"))
    template = templates.get(event_kind)
    if template is None and event_kind not in fields:
        template = templates.get("default")
    if kind == "default":
        selected, template = fields["default"], templates.get("default")
    payload = {"progress": 42, "layer": 12, "force_g": 530,
               "result": "模拟诊断", "reason": "仅用于预览",
               "window": {"duration_s": 2, "sample_count": 100}}
    if entry and entry.source_type == "custom_rule":
        rule = next(r for r in rules if r.name == event_kind)
        payload.update(object=rule.object, field=rule.field,
                       value=rule.threshold, threshold=rule.threshold)
    alert = {"id": "preview-only", "kind": event_kind,
             "severity": entry.severity if entry else "info", "created": 1700000000,
             "filename": "example.gcode", "detail": "模拟事件，非真实告警", "payload": payload}
    if is_discovered_name(event_kind) and entry:
        import json

        alert["origin"] = json.dumps(metadata(event_kind, entry=entry))
    ui.heading("MESSAGE PREVIEW", "模拟数据 · 未发送 · 不调用 LLM")
    ui.line("【Kalico Monitor 告警】\n" +
            render_direct_message(alert, values["KALICO_PRINTER_NAME"], selected, template))


def edit_message(draft, values, kind, ui):
    sections = ["message", "message default"] if kind == "default" else [f"message {kind}"]
    fields, _, _, _, templates = draft.sections(values)

    def replace(parser, options=None):
        for section in sections:
            parser.remove_section(section)
        if options is not None:
            replace_section(parser, sections[0], options)

    while True:
        action = ui.choose(kind, [Choice("fields", "选择消息字段"), Choice("template", "编辑模板"),
                                 Choice("preview", "模拟预览"), Choice("reset", "恢复默认/继承"),
                                 Choice("back", "返回")])
        if action == "back":
            return
        try:
            if action == "preview":
                message_preview(draft, values, kind, ui)
            elif action == "reset" and ui.confirm("清除独立消息配置？"):
                draft.update(values, replace)
            elif action == "fields":
                selected = ui.checklist("Direct 字段（选择后覆盖模板）",
                                        [Choice(k, f"{k.replace('_', ' ').title() if ui.lang == 'en' else LABELS.get(k, k)} ({k})")
                                         for k in sorted(MESSAGE_FIELDS)],
                                        list(fields.get(kind, fields["default"])))
                if selected is None:
                    continue
                value = ",".join(parse_field_list(",".join(selected)))
                if ui.confirm("暂存字段配置？"):
                    draft.update(values, lambda p, value=value: replace(p, {"fields": value}))
            elif action == "template":
                ui.line(ui.t("支持 {field}，用字面 \\n 表示换行；留空取消。"))
                ui.line(ui.t("可用字段：") + ", ".join(sorted(MESSAGE_FIELDS)), "muted")
                if kind in templates:
                    ui.line(ui.t("现有模板：\n") + templates[kind])
                raw = ui.text("新模板：")
                if raw:
                    template = validate_template(raw.replace("\\n", "\n"), MESSAGE_FIELDS)
                    if ui.confirm("暂存模板（覆盖字段列表）？"):
                        draft.update(values, lambda p, template=template: replace(p, {"template": template}))
            fields, _, _, _, templates = draft.sections(values)
        except ValueError as exc:
            ui.line(f"{ui.t('未暂存')}：{exc}", "error")


def messages_menu(draft, values, ui):
    while True:
        fields, rules, _, _, _ = draft.sections(values)
        catalog, _ = catalog_for_config(values)
        entries = {**REGISTRY, **{r.name: definition(r.name, rules) for r in rules},
                   **discovered_entries(catalog)}
        ui.heading("DIRECT MESSAGES", "仅 Direct 通知；Agent Handler 不受影响")
        query = ui.text("搜索事件名称/描述（留空显示全部）：").casefold()
        choices = [Choice("default", "全局默认消息")]
        choices += [Choice(f"event:{e.kind}", f"{e.kind} · {event_description(e, ui.lang)}"
                           + (" · " + ui.t("自定义" if e.kind in fields else "继承")))
                    for e in entries.values() if e.forwardable and
                    (not query or query in e.kind.casefold() or query in e.description.casefold()
                     or query in event_description(e, ui.lang).casefold())]
        choice = ui.choose("选择消息配置", choices + [Choice("back", "返回")])
        if choice == "back":
            return
        edit_message(draft, values, choice.removeprefix("event:"), ui)
