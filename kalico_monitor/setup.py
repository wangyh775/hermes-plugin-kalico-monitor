"""Local interactive configuration wizard; no printer writes or LLM."""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .policy import parse_modes
from .status_fields import DEFAULT_CONFIG, parse_fields

KEYS = (
    "KALICO_PRINTER_NAME", "MOONRAKER_URL", "MOONRAKER_API_KEY",
    "HERMES_WEBHOOK_URL", "HERMES_WEBHOOK_SECRET", "KALICO_MONITOR_DB",
    "KALICO_ALLOWED_CHAT_IDS", "KALICO_DISCONNECT_SECONDS",
    "KALICO_STALL_MINUTES", "KALICO_PROGRESS_REPORT_MINUTES",
    "KALICO_WATCH_NOZZLE_FORCE", "HERMES_AGENT_WEBHOOK_URL", "KALICO_EVENT_MODES",
    "KALICO_STATUS_FIELDS", "KALICO_CHAMBER_OBJECT",
    "KALICO_DIRECT_CHAT_ID", "KALICO_AGENT_CHAT_ID",
)
SECRET_KEYS = frozenset({"MOONRAKER_API_KEY", "HERMES_WEBHOOK_SECRET"})
PLACEHOLDERS = frozenset({"GENERATE_A_LONG_RANDOM_SECRET", "INSECURE_NO_AUTH"})
LABELS = {
    "KALICO_DIRECT_CHAT_ID": "直推飞书会话 ID",
    "KALICO_AGENT_CHAT_ID": "分析飞书会话 ID",
    "KALICO_PRINTER_NAME": "打印机名称",
    "MOONRAKER_URL": "Moonraker 地址",
    "MOONRAKER_API_KEY": "Moonraker API Key（可选）",
    "HERMES_WEBHOOK_URL": "Hermes Webhook 地址",
    "HERMES_WEBHOOK_SECRET": "Hermes Webhook 密钥",
    "KALICO_MONITOR_DB": "SQLite 数据库绝对路径",
    "KALICO_ALLOWED_CHAT_IDS": "允许查询的会话 ID（逗号分隔）",
    "KALICO_DISCONNECT_SECONDS": "断线确认秒数（至少 5）",
    "KALICO_STALL_MINUTES": "停滞检测分钟数（0 关闭）",
    "KALICO_PROGRESS_REPORT_MINUTES": "定时报告分钟数（0 关闭，5–1440）",
    "KALICO_WATCH_NOZZLE_FORCE": "喷嘴力监控（0 关闭，1 开启）",
    "HERMES_AGENT_WEBHOOK_URL": "Hermes Agent Webhook 地址（可选）",
    "KALICO_EVENT_MODES": "事件策略（例如 klippy_shutdown=both,filament_jam_confirmed=both）",
    "KALICO_STATUS_FIELDS": "状态显示字段（逗号分隔 state,file,progress,nozzle,bed,chamber,elapsed,remaining）",
    "KALICO_CHAMBER_OBJECT": "腔体温度对象（留空自动发现；如 temperature_sensor chamber）",
}
SAFE = re.compile(r"^[A-Za-z0-9_./:@%+,~=-]+$")
CHAT_ID = re.compile(r"^[A-Za-z0-9_:@.\-]+$")


def default_path() -> Path:
    return Path(os.getenv(
        "KALICO_MONITOR_ENV_FILE", "~/.config/kalico-monitor/monitor.env"
    )).expanduser()


def defaults() -> dict[str, str]:
    return {
        "KALICO_DIRECT_CHAT_ID": "",
        "KALICO_AGENT_CHAT_ID": "",
        "KALICO_PRINTER_NAME": "PEEK-01",
        "MOONRAKER_URL": "http://127.0.0.1:7125",
        "MOONRAKER_API_KEY": "",
        "HERMES_WEBHOOK_URL": "http://127.0.0.1:8644/webhooks/kalico-alert",
        "HERMES_WEBHOOK_SECRET": "",
        "KALICO_MONITOR_DB": str(Path.home() / ".local/state/kalico-monitor/alerts.sqlite3"),
        "KALICO_ALLOWED_CHAT_IDS": "",
        "KALICO_DISCONNECT_SECONDS": "25",
        "KALICO_STALL_MINUTES": "0",
        "KALICO_PROGRESS_REPORT_MINUTES": "0",
        "KALICO_WATCH_NOZZLE_FORCE": "0",
        "HERMES_AGENT_WEBHOOK_URL": "",
        "KALICO_EVENT_MODES": "",
        "KALICO_STATUS_FIELDS": DEFAULT_CONFIG,
        "KALICO_CHAMBER_OBJECT": "",
    }


def read_env(path: Path) -> dict[str, str]:
    """Read env as data, never execute it."""
    values = defaults()
    if path.is_symlink():
        raise ValueError("Refusing symbolic link monitor.env")
    if not path.is_file():
        from .monitor_cfg import cfg_path, read_cfg
        values.update(read_cfg(cfg_path(path)))
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$", line)
        if match and match.group(1) in values:
            value = match.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            values[match.group(1)] = value
    from .monitor_cfg import cfg_path, read_cfg
    values.update(read_cfg(cfg_path(path)))
    return values


def validate_field(key: str, value: str) -> str:
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("不能包含换行或控制字符")
    if any(c in value for c in ('"', "'", "\\", "$", chr(96))):
        raise ValueError("不能包含引号、反斜杠或命令替换符号")
    value = value.strip()
    if key in {"MOONRAKER_URL", "HERMES_WEBHOOK_URL", "HERMES_AGENT_WEBHOOK_URL"}:
        if key == "HERMES_AGENT_WEBHOOK_URL" and not value:
            return ""
        url = urlsplit(value)
        if (url.scheme not in {"http", "https"} or not url.hostname
                or url.username is not None or url.password is not None
                or url.query or url.fragment or any(c.isspace() for c in value)):
            raise ValueError("请输入不带账号或查询参数的 HTTP(S) 地址")
        try:
            _ = url.port
        except ValueError as exc:
            raise ValueError("端口号无效") from exc
        if key == "MOONRAKER_URL" and url.path not in {"", "/"}:
            raise ValueError("Moonraker 地址不能包含路径")
        if (key in {"HERMES_WEBHOOK_URL", "HERMES_AGENT_WEBHOOK_URL"} and url.scheme == "http"
                and url.hostname not in {"127.0.0.1", "localhost", "::1"}):
            raise ValueError("非本机 Hermes Webhook 必须使用 HTTPS")
        return value.rstrip("/") if key == "MOONRAKER_URL" else value
    if key == "HERMES_WEBHOOK_SECRET":
        if not value or value in PLACEHOLDERS or len(value) < 16:
            raise ValueError("请输入至少 16 位真实密钥，或选择自动生成")
    elif key == "KALICO_EVENT_MODES":
        parse_modes(value)
        value = ",".join(x.strip() for x in value.split(",") if x.strip())
    elif key == "KALICO_STATUS_FIELDS":
        value = ",".join(parse_fields(value))
    elif key == "KALICO_CHAMBER_OBJECT":
        # Valid Moonraker thermal-object names: preserve internal spaces.
        if value and not re.fullmatch(
            r"(?:temperature_sensor|heater_generic|temperature_fan) [A-Za-z0-9_\-]{1,64}",
            value,
        ):
            raise ValueError("腔体对象应为 temperature_sensor/heater_generic/temperature_fan 加传感器名称")
    elif key == "KALICO_PRINTER_NAME":
        if not value:
            raise ValueError("打印机名称不能为空")
    elif key == "KALICO_MONITOR_DB":
        if not value:
            raise ValueError("数据库路径不能为空")
        path = Path(value).expanduser()
        if not path.is_absolute():
            raise ValueError("数据库路径必须为绝对路径")
        value = str(path)
    elif key in {"KALICO_DIRECT_CHAT_ID", "KALICO_AGENT_CHAT_ID"}:
        if value and not re.fullmatch(r"oc_[A-Za-z0-9_-]+", value):
            raise ValueError("飞书会话 ID 必须为 oc_ 开头")
    elif key == "KALICO_ALLOWED_CHAT_IDS":
        ids = [x.strip() for x in value.split(",") if x.strip()]
        if any(not CHAT_ID.fullmatch(x) for x in ids):
            raise ValueError("会话 ID 含不支持的字符")
        value = ",".join(dict.fromkeys(ids))
    elif key in {"KALICO_DISCONNECT_SECONDS", "KALICO_STALL_MINUTES",
                 "KALICO_PROGRESS_REPORT_MINUTES"}:
        if not value.isdecimal():
            raise ValueError("请输入非负整数")
        number = int(value)
        if key == "KALICO_DISCONNECT_SECONDS" and number < 5:
            raise ValueError("断线确认时间至少为 5 秒")
        if key == "KALICO_PROGRESS_REPORT_MINUTES" and not (
            number == 0 or 5 <= number <= 1440
        ):
            raise ValueError("定时报告为 0（关闭）或 5–1440 分钟")
        value = str(number)
    elif key == "KALICO_WATCH_NOZZLE_FORCE":
        if value.lower() not in {"0", "1", "true", "false", "yes", "no", "on", "off"}:
            raise ValueError("请输入 0 或 1")
        value = "1" if value.lower() in {"1", "true", "yes", "on"} else "0"
    return value


def validate_all(values: dict[str, str]) -> dict[str, str]:
    return {key: validate_field(key, values[key]) for key in KEYS}


def save_env(path: Path, values: dict[str, str]) -> None:
    """Atomic 0600 write, preserving comments and unmanaged keys."""
    if path.is_symlink():
        raise ValueError("Refusing symbolic link monitor.env")
    values = validate_all(values)
    old = path.read_text(encoding="utf-8").splitlines() if path.is_file() else [
        "# Generated by kalico-monitor config; keep secrets out of Git."
    ]
    output, seen = [], set()
    for line in old:
        match = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=", line)
        key = match.group(1) if match else None
        if key in values:
            if key not in seen:
                val = values[key]
                output.append(f'{key}={val if not val or SAFE.fullmatch(val) else chr(34) + val + chr(34)}')
                seen.add(key)
        else:
            output.append(line)
    for key in KEYS:
        if key not in seen:
            val = values[key]
            output.append(f'{key}={val if not val or SAFE.fullmatch(val) else chr(34) + val + chr(34)}')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(prefix=".monitor-env-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(output).rstrip("\n") + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def save_local_config(path: Path, values: dict[str, str], *, extensions: str | None = None,
                      expected=None) -> None:
    """Safely write the ENV and CFG pair, rolling both back on errors.

    Values are prevalidated and prior file bytes captured before any change.
    Ordinary exceptions and a single Ctrl+C trigger best-effort rollback;
    there is no cross-file power-loss journal.
    """
    from .config_transaction import assert_current, check_paths, restore_touched, snapshot
    from .monitor_cfg import cfg_path, save_cfg, validated_content

    values = validate_all(values)
    cfg = cfg_path(path)
    targets = (cfg, path)
    check_paths(targets)
    snapshots = {target: snapshot(target) for target in targets}
    if expected is not None:
        assert_current(expected)
    validated_content(cfg, values, extensions)
    assert_current(snapshots)
    touched: list[Path] = []
    try:
        touched.append(cfg)
        if extensions is None:
            save_cfg(cfg, values)
        else:
            save_cfg(cfg, values, extensions=extensions)
        touched.append(path)
        save_env(path, values)
    except (Exception, KeyboardInterrupt) as exc:
        failures = restore_touched(touched, snapshots)
        if failures:
            raise RuntimeError("Configuration rollback incomplete: " +
                               ", ".join(str(p) for p in failures)) from exc
        raise


def masked(key: str, value: str) -> str:
    if key in SECRET_KEYS:
        return "********（已设置）" if value and value not in PLACEHOLDERS else "（未设置）"
    return value or "（未设置）"


def show(values: dict[str, str], out=print) -> None:
    for key in KEYS:
        out(f"  {LABELS[key]}: {masked(key, values[key])}")


def test_moonraker(values: dict[str, str], out=print, timeout: int = 4) -> bool:
    """Read-only HTTP /server/info connectivity test."""
    try:
        url = validate_field("MOONRAKER_URL", values["MOONRAKER_URL"])
        headers = ({"X-Api-Key": values["MOONRAKER_API_KEY"]}
                   if values["MOONRAKER_API_KEY"] else {})
        request = urllib.request.Request(url + "/server/info", headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=timeout) as response:
            result = json.load(response)
        if not isinstance(result, dict) or "error" in result or "result" not in result:
            out("Moonraker 响应格式异常。")
            return False
    except (OSError, ValueError):
        out("Moonraker 连接失败：检查地址、网络、防火墙与 API Key。")
        return False
    out("Moonraker HTTP 连接成功；尚未验证 WebSocket 与飞书。")
    return True


def wizard(path: Path, ask=input, secret_ask=getpass.getpass, out=print) -> bool:
    from .config_ui import configure_session
    from .extension_ui import ExtensionDraft
    from .monitor_cfg import cfg_path
    from .terminal_ui import Terminal

    ui = Terminal(ask, out, secret_ask)
    draft = ExtensionDraft(cfg_path(path), env_path=path)
    current = read_env(path)
    draft.assert_unchanged()
    values = configure_session(current, ui, path=path, draft=draft)
    if values is None:
        ui.line(ui.t("已放弃，未修改配置文件。"))
        return False
    try:
        draft.assert_unchanged()
        save_local_config(path, values, extensions=draft.text, expected=draft.snapshots)
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        ui.line(f"保存失败或中断；检查配置及回滚状态：{type(exc).__name__}: {exc}", "error")
        raise
    ui.line((f"Saved: {path} and monitor.cfg (mode 0600)" if ui.lang == "en"
             else f"已保存：{path} 和对应 monitor.cfg（权限 0600）"), "success")
    ui.line(ui.t("尚未同步 Hermes 或重启服务；请运行 kalico-monitor config --apply。"))
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Kalico Monitor 本地交互配置")
    parser.add_argument("--lang", choices=("zh", "en"), default=None)
    parser.add_argument("--file", type=Path, default=default_path())
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--apply", action="store_true", help="同步 Hermes 并重启 Monitor")
    actions.add_argument("--check", action="store_true", help="校验有效配置")
    actions.add_argument("--show", action="store_true", help="仅显示脱敏摘要")
    actions.add_argument("--test", action="store_true", help="仅测试 Moonraker HTTP")
    args = parser.parse_args(argv)
    path = args.file.expanduser()
    if args.lang:
        os.environ["KALICO_MONITOR_LANG"] = args.lang
    if args.apply:
        if not sys.stdin.isatty():
            parser.error("--apply requires interactive confirmation")
        from .config_transaction import assert_current, check_paths, snapshot
        from .monitor_cfg import cfg_path

        check_paths((path, cfg_path(path)))
        expected = {p: snapshot(p) for p in (path, cfg_path(path))}
        values = validate_all(read_env(path))
        assert_current(expected)
        from .cli_locale import tr

        if input(tr("同步 Hermes 路由并重启服务？[y/N]：")).strip().lower() not in {"y", "yes"}:
            return
        from .bootstrap import configure
        home = Path(os.getenv("HERMES_HOME", "~/.hermes")).expanduser()
        warnings: list[str] = []
        from .terminal_ui import show_apply_result

        try:
            backups = configure(Path(__file__).resolve().parents[1], home, values["MOONRAKER_URL"],
                                values["KALICO_PRINTER_NAME"], "direct", "", path.absolute(),
                                home / "config.yaml", overrides=values, install_plugin=False,
                                verification_warnings=warnings, expected=expected)
        except KeyboardInterrupt:
            parser.exit(130, "Apply interrupted; rollback attempted. Check diagnostics.\n")
        except (OSError, ValueError, RuntimeError) as exc:
            parser.exit(1, f"Apply failed: {exc}\n")
        show_apply_result(backups, warnings)
        raise SystemExit(2 if warnings else 0)
    if args.check:
        values = validate_all(read_env(path))
        from .custom_config import load_sections
        from .handlers import agent_url
        from .monitor_cfg import cfg_path
        _, rules, handlers, _, _ = load_sections(cfg_path(path))
        from .policy import validate_modes
        modes = parse_modes(values["KALICO_EVENT_MODES"])
        validate_modes(modes, rules)
        for rule in rules:
            modes.setdefault(rule.name, rule.mode)
        if any(v in {"agent", "both"} for v in modes.values()) and not values["HERMES_AGENT_WEBHOOK_URL"]:
            parser.error("agent/both requires Hermes Agent Webhook; run config --apply")
        for handler in handlers.handlers.values():
            try:
                agent_url(values["HERMES_AGENT_WEBHOOK_URL"], handler)
            except ValueError as exc:
                parser.error(str(exc))
        print("配置校验通过")
        return
    if args.show:
        show(read_env(path))
        return
    if args.test:
        raise SystemExit(0 if test_moonraker(read_env(path)) else 1)
    if not sys.stdin.isatty():
        parser.error("交互配置需要终端 TTY；非交互模式可用 --show 或 --test")
    try:
        wizard(path)
    except (EOFError, KeyboardInterrupt):
        parser.exit(130, "\n配置操作已取消或中断；如已开始保存，请检查回滚状态。\n")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Configuration failed: {exc}\n")


if __name__ == "__main__":
    main()
