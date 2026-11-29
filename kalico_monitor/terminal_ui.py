"""Shared terminal interaction; plain fallback for non-TTY and tests."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

from .cli_locale import language, tr
from .cli_output import safe_text


@dataclass(frozen=True)
class Choice:
    key: str
    label: str


class Terminal:
    def __init__(self, ask=input, out=print, secret_ask=None, *, lang=None):
        import getpass

        self.lang = language(lang)
        self.ask = ask
        self.out = out
        self.secret_ask = secret_ask or getpass.getpass
        self.rich = (ask is input and out is print and sys.stdin.isatty()
                     and sys.stdout.isatty() and os.getenv("TERM") not in {"", "dumb"}
                     and "NO_COLOR" not in os.environ
                     and "KALICO_MONITOR_PLAIN" not in os.environ)
        if self.rich:
            try:
                import questionary
                from rich.console import Console
                from rich.theme import Theme

                self.questionary = questionary
                self.style = questionary.Style([
                    ("qmark", "fg:#2dd4bf"), ("question", "bold"),
                    ("pointer", "fg:#2dd4bf bold"), ("highlighted", "fg:#2dd4bf bold"),
                    ("selected", "fg:#2dd4bf"), ("instruction", "fg:#94a3b8"),
                ])
                self.console = Console(theme=Theme({
                    "accent": "#2dd4bf", "success": "#22c55e",
                    "warning": "#eab308", "error": "#ef4444",
                    "muted": "#94a3b8",
                }))
            except ImportError:
                self.rich = False

    def t(self, message: str) -> str:
        return tr(message, self.lang)

    def line(self, message: str, style: str | None = None) -> None:
        message = safe_text(message)
        if self.rich:
            self.console.print(message, style=style, markup=False, highlight=False)
        else:
            self.out(message)

    def heading(self, title: str, detail: str = "") -> None:
        detail = self.t(detail)
        if self.rich:
            from rich.panel import Panel
            from rich.text import Text

            body = Text(safe_text(title), style="bold accent")
            if detail:
                body.append("\n" + safe_text(detail), style="muted")
            self.console.print(Panel(body, border_style="accent", expand=False))
        else:
            self.line("\n=== " + title + " ===")
            if detail:
                self.line(detail)

    def choose(self, title: str, choices: list[Choice], default: str | None = None) -> str:
        title = safe_text(self.t(title))
        choices = [Choice(c.key, self.t(c.label) if not c.key.startswith(("event:", "rule:"))
                          else c.label) for c in choices]
        if self.rich:
            result = self.questionary.select(
                title, choices=[self.questionary.Choice(safe_text(c.label), value=c.key) for c in choices],
                default=default, style=self.style, instruction="↑ ↓ / Enter",
            ).unsafe_ask()
            if result is None:
                raise KeyboardInterrupt
            return result
        while True:
            self.line(title)
            for i, item in enumerate(choices, 1):
                self.line(f"  [{i}] {item.label}")
            raw = self.ask(self.t("请选择（编号或标识）：")).strip()
            if not raw and default is not None:
                return default
            if raw in {c.key for c in choices}:
                return raw
            if raw.isdecimal() and 1 <= int(raw) <= len(choices):
                return choices[int(raw) - 1].key
            self.line(self.t("无效选项。"), "error")

    def text(self, title: str, *, secret: bool = False) -> str:
        title = self.t(title)
        if self.rich:
            prompt = self.questionary.password if secret else self.questionary.text
            value = prompt(title, style=self.style).unsafe_ask()
            if value is None:
                raise KeyboardInterrupt
            return value.strip()
        return (self.secret_ask if secret else self.ask)(title).strip()

    def confirm(self, title: str) -> bool:
        return self.choose(title, [Choice("n", "否 / 返回"), Choice("y", "是 / 确认")],
                           default="n") == "y"

    def checklist(self, title: str, choices: list[Choice], current: list[str]) -> list[str] | None:
        title = self.t(title)
        choices = [Choice(c.key, self.t(c.label)) for c in choices]
        if self.rich:
            selected = self.questionary.checkbox(
                title, choices=[self.questionary.Choice(safe_text(c.label), value=c.key,
                                                        checked=c.key in current)
                                for c in choices],
                style=self.style, instruction=self.t("Space 切换 / Enter 确认"),
            ).unsafe_ask()
            if selected is None:
                raise KeyboardInterrupt
            return [k for k in current if k in selected] + [k for k in selected if k not in current]
        selected = list(current)
        while True:
            items = [Choice(c.key, f"[{'x' if c.key in selected else ' '}] {c.label}")
                     for c in choices]
            key = self.choose(title, items + [Choice("save", "确认选择"), Choice("back", "取消")])
            if key == "back":
                return None
            if key == "save":
                return selected
            if key in selected:
                selected.remove(key)
            else:
                selected.append(key)


def show_apply_result(backups, warnings, *, service_managed=True, checks_run=True, ui=None):
    """Report confirmed outcomes without implying real end-to-end validation."""
    ui = ui or Terminal()
    ui.heading("APPLY RESULT", "配置应用完成" if not warnings else "配置已保留 · 部分验证未通过")
    ui.line(ui.t("[PASS] Monitor 配置文件已写入"), "success")
    if service_managed:
        ui.line(ui.t("[PASS] Monitor 服务运行状态已检查"), "success")
    else:
        ui.line(ui.t("[SKIP] 未管理 Monitor 服务"), "muted")
    ui.line(ui.t("[INFO] Hermes 路由配置已同步；不代表 Gateway 已加载插件"), "muted")
    ui.line(ui.t("配置备份：") + (", ".join(str(p) for p in backups) if backups else ui.t("无旧文件备份")))
    if not checks_run:
        ui.line(ui.t("[SKIP] 网络及飞书通知链路未检查"), "muted")
    elif warnings:
        for warning in warnings:
            ui.line(f"[WARN] {warning}", "warning")
        ui.line(ui.t("外部验证未通过，配置与服务已保留，不是安装回滚。"), "warning")
    else:
        ui.line(ui.t("[PASS] 已通过本次 Moonraker / Webhook / 测试通知检查"), "success")
    ui.line(ui.t("[TODO] Agent 推理、真实事件及飞书 /kalico status 仍需实际验收"), "muted")
