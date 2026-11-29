"""One staged configuration editor for local and installer entry points."""
from __future__ import annotations

import secrets

from .cli_locale import event_description
from .discovery import availability_label, catalog_for_config
from .discovery import entries as discovered_entries
from .event_registry import REGISTRY, SOURCE_TYPES, definition
from .policy import mode_for, parse_modes, validate_modes
from .setup import LABELS, SECRET_KEYS, defaults, masked, validate_all, validate_field
from .status_fields import FIELD_LABELS, parse_fields
from .terminal_ui import Choice, Terminal

GROUPS = {
    "printer": ("打印机连接", ("KALICO_PRINTER_NAME", "MOONRAKER_URL", "MOONRAKER_API_KEY")),
    "hermes": ("Hermes 与通知目标", ("HERMES_WEBHOOK_URL", "HERMES_AGENT_WEBHOOK_URL",
                              "HERMES_WEBHOOK_SECRET", "KALICO_DIRECT_CHAT_ID",
                              "KALICO_AGENT_CHAT_ID")),
    "monitor": ("监控参数", ("KALICO_DISCONNECT_SECONDS", "KALICO_STALL_MINUTES",
                         "KALICO_PROGRESS_REPORT_MINUTES")),
    "status": ("状态显示字段", ("KALICO_STATUS_FIELDS", "KALICO_CHAMBER_OBJECT")),
    "advanced": ("数据与授权", ("KALICO_MONITOR_DB", "KALICO_ALLOWED_CHAT_IDS")),
}
SOURCES = {
    "moonraker_lifecycle": "打印生命周期事件",
    "moonraker_native": "Moonraker 原生事件",
    "klipper_extension": "Klipper 扩展事件",
    "monitor_internal": "Monitor 内部事件",
    "custom_rule": "用户自定义事件",
    "external": "外部事件",
}
MODES = [
    Choice("off", "Off — 不发送通知"),
    Choice("direct", "Direct — 零 LLM 直推"),
    Choice("agent", "Agent — 智能体分析"),
    Choice("both", "Both — 两路通知"),
]


def display(key: str, value: str, ui=None) -> str:
    if key in {"KALICO_DIRECT_CHAT_ID", "KALICO_AGENT_CHAT_ID"} and not value:
        result = "继承 Hermes 默认群"
        return ui.t(result) if ui else result
    if key == "KALICO_CHAMBER_OBJECT" and not value:
        result = "自动发现"
        return ui.t(result) if ui else result
    result = masked(key, value)
    return ui.t(result) if ui and (key in SECRET_KEYS or not value) else result


def effective_mode(name, policies, rules):
    if name in policies:
        return mode_for(name, policies)
    entry = definition(name, rules)
    if entry is not None and entry.source_type == "custom_rule":
        return entry.default_mode
    return mode_for(name, policies)


def edit_event_routes(current: str, ui: Terminal, rules=(), *, catalog=None, dynamic_default="direct") -> str:
    """Registry-backed editor; catalog-only entries are read-only."""
    original = parse_modes(current)
    policies = dict(original)
    catalog = catalog or {}
    dynamic = discovered_entries(catalog)
    entries = {**REGISTRY, **{rule.name: definition(rule.name, rules) for rule in rules}, **dynamic}
    while True:
        ui.heading("EVENT MANAGER", "注册目录 ≠ 实际观测；已知原生事件默认关闭")
        choices = [Choice("default", f"{ui.t('默认通知策略')}：{policies['default']}")]
        choices += [Choice(source, f"{ui.t(SOURCES[source])} · "
                           f"{sum(e.source_type == source for e in entries.values())}")
                    for source in SOURCE_TYPES
                    if any(e.source_type == source for e in entries.values())]
        choices += [Choice("search", "搜索事件"), Choice("critical", "关键故障快捷策略"),
                    Choice("save", "确认事件修改"), Choice("back", "取消")]
        unknown = [name for name in policies if name not in entries and name != "default"]
        if unknown:
            choices.insert(-2, Choice("legacy", "未注册 / 废弃策略（仅允许移除）"))
        group = ui.choose("选择事件分类", choices)
        if group == "back":
            return current
        if group == "save":
            if policies == original:
                return current
            try:
                validate_modes(policies, rules)
            except ValueError as exc:
                ui.line(str(exc), "error")
                continue
            return ",".join(f"{name}={mode}" for name, mode in policies.items())
        if group == "default":
            policies["default"] = ui.choose("默认通知策略", MODES, policies["default"])
            continue
        if group == "critical":
            mode = ui.choose("关键故障策略", MODES[1:] + [Choice("back", "返回")])
            if mode != "back":
                policies.update(klippy_shutdown=mode, filament_jam_confirmed=mode)
            continue
        if group == "legacy":
            name = ui.choose("选择需要移除的策略",
                             [Choice(f"event:{n}", n) for n in unknown] + [Choice("back", "返回")])
            if name != "back" and ui.confirm("移除该策略？"):
                policies.pop(name.removeprefix("event:"), None)
            continue
        if group == "search":
            query = ui.text("搜索事件名称或描述（留空返回）：").casefold()
            if not query:
                continue
            selected = [e for e in entries.values()
                        if query in e.kind.casefold() or query in e.description.casefold()
                        or query in event_description(e, ui.lang).casefold()]
        else:
            selected = [e for e in entries.values() if e.source_type == group]
        while True:
            items = []
            for entry in selected:
                if not entry.forwardable:
                    label = ui.t("CATALOG · 只读")
                else:
                    mode = (policies.get(entry.kind, dynamic_default) if entry.kind in dynamic
                            else effective_mode(entry.kind, policies, rules)).upper()
                    label = mode if entry.kind in policies else f"{mode} ({ui.t('继承')})"
                if entry.kind in dynamic:
                    label += f" · {ui.t('动态')} / {availability_label(catalog[entry.kind], ui.lang)}"
                items.append(Choice(f"event:{entry.kind}",
                                    f"{entry.kind} · {event_description(entry, ui.lang)} · {label}"))
            name = ui.choose("选择事件", items + [Choice("back", "返回分类")])
            if name == "back":
                break
            name = name.removeprefix("event:")
            entry = entries[name]
            ui.heading(name, f"{event_description(entry, ui.lang)} | {entry.source_type} | {entry.severity}")
            if not entry.forwardable:
                ui.line(ui.t("该事件仅供目录查询，不支持转发。"), "muted")
                continue
            mode = ui.choose("通知方式", [Choice("inherit", "继承事件默认行为")] + MODES
                             + [Choice("back", "返回")],
                             policies.get(name, "inherit"))
            if mode == "inherit":
                policies.pop(name, None)
            elif mode != "back":
                policies[name] = mode


def edit_status(current: str, ui: Terminal) -> str:
    while True:
        selected = ui.checklist("/kalico status 显示字段",
                                [Choice(k, f"{ui.t(v)} ({k})") for k, v in FIELD_LABELS.items()],
                                list(parse_fields(current)))
        if selected is None:
            return current
        if selected:
            return ",".join(selected)
        ui.line(ui.t("至少选择一个显示字段。"), "error")


def edit_field(key: str, current: str, ui: Terminal) -> str:
    if key == "KALICO_STATUS_FIELDS":
        return edit_status(current, ui)
    if key in SECRET_KEYS:
        choices = [Choice("keep", "保留现有值"), Choice("manual", "隐藏输入新密钥")]
        choices += ([Choice("generate", "自动生成并保存")]
                    if key == "HERMES_WEBHOOK_SECRET" else [Choice("clear", "清除密钥")])
        action = ui.choose(f"{ui.t(LABELS[key])}：{display(key, current, ui)}", choices, "keep")
        if action == "keep":
            return current
        if action == "generate":
            return secrets.token_hex(32)
        if action == "clear":
            return ""
        raw = ui.text("输入新密钥：", secret=True)
    else:
        raw = ui.text(f"{ui.t(LABELS[key])} [{display(key, current, ui)}]" +
                      (" (Enter keeps, - clears):" if ui.lang == "en" else "（回车保留，- 清空）："))
        if not raw:
            return current
        raw = "" if raw == "-" else raw
    return validate_field(key, raw)


def changes_between(original, pending):
    return {k: v for k, v in pending.items() if original.get(k) != v}


def review_changes(original, pending, ui):
    changes = changes_between(original, pending)
    ui.heading("REVIEW CHANGES", f"{len(changes)} " + ("changes" if ui.lang == "en" else "项配置变更"))
    for key, value in changes.items():
        if key in SECRET_KEYS:
            ui.line(f"{ui.t(LABELS[key])}：{ui.t('已变更（密钥隐藏）')}", "warning")
        else:
            ui.line(f"{ui.t(LABELS[key])}：{display(key, original.get(key, ''), ui)} → "
                    f"{display(key, value, ui)}", "accent")
    return changes


def configure_session(values: dict[str, str], ui: Terminal, *, apply: bool = False,
                      rules=(), path=None, draft=None, hermes_home=None) -> dict[str, str] | None:
    """Stage edits only. Callers retain their own persistence/apply boundaries."""
    original = {**defaults(), **values}
    pending = dict(original)
    tested_connection = None
    tested_ok = False
    while True:
        extension_count = len(draft.diff()) if draft else 0
        if draft:
            rules = draft.rules()
        ui.heading("KALICO MONITOR", ui.t("配置并同步 Hermes" if apply else "本地配置")
                   + f" | {pending['KALICO_PRINTER_NAME']} | "
                   + f"{len(changes_between(original, pending)) + extension_count} "
                   + ("unsaved changes" if ui.lang == "en" else "项未保存修改"))
        connection = (pending["MOONRAKER_URL"], pending["MOONRAKER_API_KEY"])
        connection_status = ("未测试" if connection != tested_connection
                             else "HTTP 已验证" if tested_ok else "HTTP 测试失败")
        ui.line(f"Moonraker: {pending['MOONRAKER_URL']} · {ui.t(connection_status)}",
                "muted" if connection != tested_connection else "success" if tested_ok else "error")
        choices = [Choice(k, title) for k, (title, _) in GROUPS.items()]
        choices.insert(3, Choice("events", "事件管理与路由"))
        if draft:
            choices += [Choice("rules", "自定义事件规则"), Choice("messages", "Direct 消息编辑"),
                        Choice("doctor", "综合诊断（已保存配置）")]
        choices += [Choice("show", "查看配置摘要"), Choice("test", "测试 Moonraker HTTP"),
                    Choice("save", "预览并确认配置"), Choice("language", "Language / 语言"),
                    Choice("back", "退出")]
        group = ui.choose("配置中心", choices)
        if group == "back":
            if (not changes_between(original, pending) and not extension_count
                    or ui.confirm("放弃未保存修改？")):
                return None
            continue
        if group == "language":
            ui.lang = ui.choose("Language / 语言", [Choice("zh", "简体中文"),
                               Choice("en", "English")], ui.lang)
            continue
        if group == "events":
            catalog, dynamic_default = catalog_for_config(pending)
            pending["KALICO_EVENT_MODES"] = edit_event_routes(
                pending["KALICO_EVENT_MODES"], ui, rules, catalog=catalog, dynamic_default=dynamic_default)
            continue
        if group in {"rules", "messages"}:
            from .extension_ui import messages_menu, rules_menu

            try:
                (rules_menu if group == "rules" else messages_menu)(draft, pending, ui)
            except (OSError, ValueError) as exc:
                ui.line(f"{ui.t('配置校验失败')}：{exc}", "error")
            continue
        if group == "doctor":
            import os
            from pathlib import Path

            from .diagnostics import collect, show_checks

            ui.line(ui.t("诊断读取磁盘已保存配置，不包含当前草稿；不发送通知。"), "muted")
            home = hermes_home or Path(os.getenv("HERMES_HOME", "~/.hermes")).expanduser()
            show_checks(collect(Path(__file__).resolve().parents[1], home, path), ui=ui)
            continue
        if group == "show":
            ui.heading("CONFIGURATION", str(path) if path else "")
            for key in LABELS:
                if key != "KALICO_WATCH_NOZZLE_FORCE":
                    ui.line(f"{ui.t(LABELS[key])}：{display(key, pending[key], ui)}")
            continue
        if group == "test":
            from .setup import test_moonraker

            tested_ok = test_moonraker(pending, lambda message: ui.line(ui.t(message)))
            tested_connection = connection
            continue
        if group == "save":
            if apply:
                from .bootstrap import secret_needs_generation

                if secret_needs_generation(pending["HERMES_WEBHOOK_SECRET"]):
                    pending["HERMES_WEBHOOK_SECRET"] = secrets.token_hex(32)
                    ui.line(ui.t("未检测到有效密钥；确认后自动生成并同步。"), "warning")
            try:
                validate_all(pending)
                if draft:
                    draft.assert_unchanged()
                    rules = draft.sections(pending)[1]
                modes = parse_modes(pending["KALICO_EVENT_MODES"])
                validate_modes(modes, rules)
                for rule in rules:
                    modes.setdefault(rule.name, rule.mode)
                if (not apply and any(v in {"agent", "both"} for v in modes.values())
                        and not pending["HERMES_AGENT_WEBHOOK_URL"]):
                    raise ValueError("启用 agent/both 时必须配置 Agent Webhook 地址。")
            except ValueError as exc:
                ui.line(f"{ui.t('配置校验失败')}：{exc}", "error")
                continue
            changes = review_changes(original, pending, ui)
            ui.line(ui.t("配置字段与事件路由校验通过；尚未写入。"), "success")
            if draft:
                for section, operation in draft.diff():
                    ui.line(f"[{section}]：{ui.t(operation)}", "accent")
            if apply and not changes and not extension_count:
                ui.line(ui.t("没有配置字段需要变更；仍将检查 Hermes 插件状态。"))
                return {}
            note = ("确认配置变更？下一步仍需确认同步 Hermes 与服务。"
                    if apply else "确认仅保存本地配置？不会同步 Hermes 或重启服务。")
            if ui.confirm(note):
                return changes if apply else pending
            continue
        title, keys = GROUPS[group]
        while True:
            ui.heading(ui.t(title))
            # The installer derives the webhook endpoints itself; do not expose
            # editable values that bootstrap would silently overwrite.
            visible = [k for k in keys if not (apply and k in {
                "HERMES_WEBHOOK_URL", "HERMES_AGENT_WEBHOOK_URL"})]
            if apply and group == "hermes":
                ui.line(ui.t("Webhook 地址由 Hermes 安装配置自动生成。"), "muted")
            key = ui.choose("选择配置项",
                            [Choice(k, f"{ui.t(LABELS[k])}：{display(k, pending[k], ui)}")
                             for k in visible] + [Choice("back", "返回配置中心")])
            if key == "back":
                break
            try:
                pending[key] = edit_field(key, pending[key], ui)
            except ValueError as exc:
                ui.line(f"{ui.t('无效配置')}：{exc}", "error")
