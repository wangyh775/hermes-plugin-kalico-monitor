"""Read-only installation health checks; no printer writes, secrets or messages.

An active Monitor daemon does not imply that Hermes installed the slash-command
plugin or that the current Gateway has loaded it.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

from .bootstrap import check_moonraker, check_webhook_health, hermes_plugin_state, load_hermes
from .monitor import subscribe_request
from .setup import read_env, validate_all


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # PASS, WARN, FAIL
    detail: str


def _command(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, check=False, timeout=8)


def _systemd_state(name: str) -> str:
    result = _command(["systemctl", "--user", name, "kalico-monitor"])
    return result.stdout.strip() if result.returncode == 0 else ""


def _installed_commands(plugin_path: Path) -> tuple[set[str], set[str]]:
    """Inspect the installed copy without executing its Python module."""
    tree = ast.parse((plugin_path / "__init__.py").read_text(encoding="utf-8"))
    commands: set[str] = set()
    tools: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == "register_command" and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                commands.add(first.value)
        if node.func.attr == "register_tool":
            for kw in node.keywords:
                if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                    if isinstance(kw.value.value, str):
                        tools.add(kw.value.value)
    return commands, tools


async def _websocket_probe(url: str, api_key: str) -> None:
    """Open and subscribe to read-only status; never send control commands."""
    pieces = urlsplit(url)
    ws_url = ("wss" if pieces.scheme == "https" else "ws") + "://" + pieces.netloc + "/websocket"
    headers = {"X-Api-Key": api_key} if api_key else {}
    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
        async with session.ws_connect(ws_url, headers=headers, timeout=6) as ws:
            await ws.send_json(subscribe_request(False))
            for _ in range(8):
                packet = await ws.receive(timeout=6)
                if packet.type == aiohttp.WSMsgType.TEXT:
                    data = json.loads(packet.data)
                    if isinstance(data, dict) and data.get("id") == 1:
                        if "error" in data:
                            raise RuntimeError("Moonraker 拒绝状态订阅")
                        if not isinstance(data.get("result"), dict):
                            raise RuntimeError("Moonraker 状态订阅返回无效数据")
                        return
                elif packet.type in {aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED,
                                     aiohttp.WSMsgType.CLOSE}:
                    raise RuntimeError("Moonraker 在订阅成功前关闭 WebSocket")
            raise RuntimeError("Moonraker 没有确认状态订阅")


def _git_head(path: Path) -> str:
    if not (path / ".git").exists():
        return ""
    result = _command(["git", "-C", str(path), "rev-parse", "HEAD"])
    return result.stdout.strip() if result.returncode == 0 else ""


def count_inherited_feishu_targets(values: dict[str, str], config: dict) -> int:
    """Validate configured vs actual Hermes chat routes without sending a message.

    Returns the number of routes that intentionally inherit Hermes's home chat.
    An empty chat ID is not proof of final Feishu delivery.
    """
    webhook_routes = config["platforms"]["webhook"]["extra"]["routes"]
    inherited = 0
    for route_name, key in (("kalico-alert", "KALICO_DIRECT_CHAT_ID"),
                            ("kalico-analysis", "KALICO_AGENT_CHAT_ID")):
        route = webhook_routes[route_name]
        extra = route.get("deliver_extra") or {}
        if not isinstance(extra, dict):
            raise ValueError(f"{route_name}: deliver_extra 必须是映射")
        actual = str(extra.get("chat_id", "") or "")
        expected = values.get(key, "")
        if actual != expected:
            raise ValueError(f"{route_name} 目标群与 monitor.cfg 不一致")
        if not actual:
            inherited += 1
    return inherited


def collect(root: Path, hermes_home: Path, env_path: Path,
            *, network: bool = True) -> list[Check]:
    """Produce independent PASS/FAIL items; continue if one subsystem is broken."""
    checks: list[Check] = []
    config: dict | None = None
    values: dict[str, str] | None = None
    if not env_path.is_file():
        checks.append(Check("Monitor 配置", "FAIL", "monitor.env 不存在"))
    else:
        try:
            values = validate_all(read_env(env_path))
        except (OSError, ValueError, KeyError) as exc:
            checks.append(Check("Monitor 配置", "FAIL", f"配置字段无效：{type(exc).__name__}"))
        else:
            checks.append(Check("Monitor 配置", "PASS", "字段完整、签名密钥有效（明文不显示）"))

    try:
        config = load_hermes(hermes_home / "config.yaml")
    except Exception as exc:
        checks.append(Check("Hermes 配置", "FAIL", f"无法读取配置：{type(exc).__name__}"))
    else:
        checks.append(Check("Hermes 配置", "PASS", "config.yaml 可读取"))

    plugin_dir = hermes_home / "plugins" / "kalico-monitor"
    if config is not None:
        try:
            state = hermes_plugin_state(hermes_home, config)
        except (OSError, ValueError, TypeError) as exc:
            state = "invalid"
            checks.append(Check("Hermes 插件", "FAIL", f"状态检查失败：{type(exc).__name__}"))
        if state == "enabled":
            try:
                commands, tools = _installed_commands(plugin_dir)
                expected = {"kalico_status", "kalico_force", "kalico_monitor_health"}
                if "kalico" in commands and expected <= tools:
                    checks.append(Check("Hermes 插件", "PASS",
                                        "已安装且启用；安装副本声明 /kalico 和 3 个只读工具"))
                else:
                    checks.append(Check("Hermes 插件", "FAIL",
                                        "安装副本缺少 /kalico 或必需只读工具的注册代码"))
            except (OSError, SyntaxError, UnicodeError) as exc:
                checks.append(Check("Hermes 插件", "FAIL",
                                    f"无法检查插件注册代码：{type(exc).__name__}"))
        elif state != "invalid":
            checks.append(Check("Hermes 插件", "FAIL",
                                f"插件状态为 {state}；运行 hermes plugins list --plain --no-bundled"))
        if state == "enabled":
            source_rev, installed_rev = _git_head(root), _git_head(plugin_dir)
            if source_rev and installed_rev and source_rev != installed_rev:
                checks.append(Check("Hermes 插件版本", "FAIL",
                                    "Hermes 安装副本与项目 Git HEAD 不同，需要执行插件更新"))
            elif source_rev and installed_rev:
                checks.append(Check("Hermes 插件版本", "PASS", "已安装版本与项目 Git HEAD 一致"))
            else:
                checks.append(Check("Hermes 插件版本", "WARN",
                                    "无法比较 Git 版本；升级后需确认插件同步"))
    else:
        checks.append(Check("Hermes 插件", "FAIL", "无法检查：Hermes 配置不可读"))

    for label, subcommand, expect in (
        ("Monitor 运行", "is-active", "active"),
        ("Monitor 自启", "is-enabled", "enabled"),
    ):
        try:
            actual = _systemd_state(subcommand)
            checks.append(Check(label, "PASS" if actual == expect else "FAIL",
                                actual or f"未达到 {expect}"))
        except (OSError, subprocess.SubprocessError) as exc:
            checks.append(Check(label, "FAIL", f"{type(exc).__name__}"))

    try:
        result = _command(["loginctl", "show-user", str(__import__("getpass").getuser()),
                           "-p", "Linger", "--value"])
        linger = result.stdout.strip() if result.returncode == 0 else ""
        checks.append(Check("无人登录自启", "PASS" if linger.lower() == "yes" else "FAIL",
                            f"Linger={linger or 'unknown'}"))
    except (OSError, subprocess.SubprocessError) as exc:
        checks.append(Check("无人登录自启", "FAIL", f"{type(exc).__name__}"))

    if values is not None:
        database = Path(values["KALICO_MONITOR_DB"])
        if not database.is_file():
            checks.append(Check("Monitor 心跳", "WARN", "SQLite 尚未创建；需检查服务日志"))
        else:
            try:
                from .quick import read_monitor
                state = read_monitor(database)
                heartbeat = state["heartbeat"]
                age = None if heartbeat is None else time.time() - float(heartbeat)
                if age is not None and 0 <= age <= 90:
                    checks.append(Check("Monitor 心跳", "PASS", f"{int(age)} 秒前"))
                else:
                    checks.append(Check("Monitor 心跳", "WARN", "心跳缺失或超过 90 秒"))
            except Exception as exc:
                checks.append(Check("Monitor 心跳", "WARN", f"读取异常：{type(exc).__name__}"))

    if values is not None and config is not None:
        try:
            webhook = config["platforms"]["webhook"]["extra"]
            routes = webhook["routes"]
            secret = values["HERMES_WEBHOOK_SECRET"]
            if (routes["kalico-alert"]["secret"] != secret or
                    routes["kalico-analysis"]["secret"] != secret):
                raise ValueError("Hermes 两条路由与 Monitor 的签名密钥不一致")
            port = int(webhook.get("port", 8644))
            if values["HERMES_WEBHOOK_URL"] != (
                    f"http://127.0.0.1:{port}/webhooks/kalico-alert"):
                raise ValueError("Monitor 的直接通知地址与 Hermes Webhook 监听端口不一致")
            if values["HERMES_AGENT_WEBHOOK_URL"] and (
                    values["HERMES_AGENT_WEBHOOK_URL"] !=
                    f"http://127.0.0.1:{port}/webhooks/kalico-analysis"):
                raise ValueError("Agent Webhook 地址与 Hermes 路由不一致")
            checks.append(Check("Webhook 路由/签名", "PASS", "两条路由密钥与 Monitor 一致"))
        except (KeyError, TypeError, ValueError) as exc:
            port = None
            checks.append(Check("Webhook 路由/签名", "FAIL", str(exc)))
        # Signature validity does not prove a delivered Feishu message.
        try:
            inherited = count_inherited_feishu_targets(values, config)
            if inherited:
                checks.append(Check("飞书通知目标", "WARN",
                                    f"{inherited} 条路由继承 Hermes 默认群；"
                                    "请测试实际飞书送达"))
            else:
                checks.append(Check("飞书通知目标", "PASS",
                                    "普通通知与分析群 ID 均与 Hermes 路由一致；"
                                    "仍需端到端送达验证"))
        except (KeyError, TypeError, ValueError) as exc:
            checks.append(Check("飞书通知目标", "FAIL", str(exc)))
        # Custom Direct fields require the new Hermes route prompt.
        # Old prompts remain functional but ignore the new 'message' body field.
        try:
            from .custom_config import DEFAULT_MESSAGE_FIELDS, load_extensions, load_handlers
            from .monitor_cfg import cfg_path
            custom_fields, _ = load_extensions(cfg_path(env_path))
            handler_config = load_handlers(cfg_path(env_path))
            customized = (bool(handler_config.templates) or len(custom_fields) > 1 or
                          custom_fields.get("default") != DEFAULT_MESSAGE_FIELDS)
            if customized:
                prompt = config["platforms"]["webhook"]["extra"]["routes"]["kalico-alert"].get("prompt", "")
                checks.append(Check("Direct 消息模板",
                                    "PASS" if "{message}" in prompt else "WARN",
                                    "已引用 {message} 模板" if "{message}" in prompt
                                    else "Hermes 仍使用旧模板；执行 kalico-monitor config --apply"))
        except (KeyError, TypeError, ValueError, OSError) as exc:
            checks.append(Check("Direct 消息模板", "WARN",
                                f"未能确认模板同步：{type(exc).__name__}"))
        try:
            from .custom_config import load_handlers
            from .handlers import verify_routes
            from .monitor_cfg import cfg_path
            handler_config = load_handlers(cfg_path(env_path))
            if handler_config.handlers:
                verify_routes(config["platforms"]["webhook"]["extra"]["routes"],
                              handler_config, values["HERMES_WEBHOOK_SECRET"])
                checks.append(Check("Handler 路由", "PASS", "配置与 Hermes 静态路由一致"))
        except (KeyError, TypeError, ValueError, OSError):
            checks.append(Check("Handler 路由", "FAIL", "路由未同步或无效；执行 config --apply"))
        if network:
            try:
                check_moonraker(values["MOONRAKER_URL"], values["MOONRAKER_API_KEY"])
                checks.append(Check("Moonraker HTTP", "PASS", "GET /server/info 成功"))
            except (OSError, RuntimeError, ValueError) as exc:
                checks.append(Check("Moonraker HTTP", "FAIL", str(exc)))
            try:
                asyncio.run(_websocket_probe(values["MOONRAKER_URL"],
                                             values["MOONRAKER_API_KEY"]))
                checks.append(Check("Moonraker WebSocket", "PASS", "只读状态订阅成功"))
            except (OSError, RuntimeError, ValueError, aiohttp.ClientError,
                    asyncio.TimeoutError) as exc:
                checks.append(Check("Moonraker WebSocket", "FAIL",
                                    f"状态订阅失败：{type(exc).__name__}"))
            if port is not None:
                try:
                    check_webhook_health(port)
                    checks.append(Check("Hermes Gateway", "PASS", "Webhook /health 返回 200"))
                except (OSError, RuntimeError, ValueError) as exc:
                    checks.append(Check("Hermes Gateway", "FAIL", str(exc)))
    if not network:
        checks.append(Check("实时网络检查", "WARN", "已跳过 Moonraker 与 Gateway 的连通性检查"))
    checks.append(Check("飞书与命令端到端", "WARN",
                        "需在飞书实测 /kalico status；自检不会冒充真实消息送达"))
    return checks


def show_checks(checks: list[Check], ui=None) -> bool:
    if ui is None:
        from .terminal_ui import Terminal

        ui = Terminal()
    if ui.rich:
        from rich.table import Table
        from rich.text import Text

        from .cli_output import safe_text

        table = Table(title="KALICO MONITOR / Diagnostics", title_style="accent", expand=True)
        table.add_column(ui.t("状态"), no_wrap=True)
        table.add_column(ui.t("检查项"))
        table.add_column(ui.t("详细信息"))
        for check in checks:
            style = {"PASS": "success", "WARN": "warning", "FAIL": "error"}.get(check.status)
            table.add_row(Text(check.status, style=style or ""), Text(safe_text(ui.t(check.name))), Text(safe_text(ui.t(check.detail))))
        ui.console.print(table)
    else:
        for check in checks:
            ui.line(f"[{check.status}] {ui.t(check.name)}：{ui.t(check.detail)}")
    counts = {status: sum(c.status == status for c in checks)
              for status in ("PASS", "WARN", "FAIL")}
    ui.line(f"PASS {counts['PASS']} / WARN {counts['WARN']} / FAIL {counts['FAIL']}. "
            + ("WARN is not verified." if ui.lang == "en" else "WARN 表示尚未证明通过。"))
    return not counts["FAIL"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Kalico Monitor + Hermes self-check")
    parser.add_argument("--hermes-home", type=Path, default=Path("~/.hermes"))
    parser.add_argument("--env-file", type=Path, default=Path("~/.config/kalico-monitor/monitor.env"))
    parser.add_argument("--offline", action="store_true", help="Skip HTTP/WebSocket probes")
    from .cli_output import add_options, dump, use_table
    from .terminal_ui import Terminal

    add_options(parser)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    result = collect(root, args.hermes_home.expanduser(), args.env_file.expanduser(),
                     network=not args.offline)
    if args.format == "json":
        dump([vars(check) for check in result])
        return 2 if any(c.status == "FAIL" for c in result) else 0
    ui = Terminal(lang=args.lang)
    if args.format != "auto" or not use_table(args.format):
        ui.rich = False
    if args.format == "table":
        from .cli_output import table

        table("DIAGNOSTICS", ["Status", "Check", "Detail"],
              [[c.status, ui.t(c.name), ui.t(c.detail)] for c in result], lang=args.lang)
        return 2 if any(c.status == "FAIL" for c in result) else 0
    return 0 if show_checks(result, ui=ui) else 2


if __name__ == "__main__":
    raise SystemExit(main())
