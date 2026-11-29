"""Optional INI-style configuration for Monitor-only behavior and event routes.

monitor.cfg is not printer.cfg: it is read by the independent Jetson service.
Connection credentials and HMAC secrets deliberately remain in monitor.env.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from .event_registry import BUILTINS
from .policy import EVENT_MODES, parse_modes

MONITOR_OPTIONS = {
    "progress_report_minutes": "KALICO_PROGRESS_REPORT_MINUTES",
    "stall_minutes": "KALICO_STALL_MINUTES",
    "disconnect_seconds": "KALICO_DISCONNECT_SECONDS",
    "watch_nozzle_force": "KALICO_WATCH_NOZZLE_FORCE",
}
PRINTER_OPTIONS = {"name": "KALICO_PRINTER_NAME", "moonraker_url": "MOONRAKER_URL"}
STATUS_OPTIONS = {"fields": "KALICO_STATUS_FIELDS", "chamber_object": "KALICO_CHAMBER_OBJECT"}
HERMES_OPTIONS = {"direct_chat_id": "KALICO_DIRECT_CHAT_ID", "agent_chat_id": "KALICO_AGENT_CHAT_ID"}
CFG_KEYS = frozenset((*MONITOR_OPTIONS.values(), "KALICO_EVENT_MODES"))
# Compatibility alias for older imports; registry is the canonical definition.
LIFECYCLE_EVENTS = tuple(BUILTINS)
_VALID_KIND = re.compile(r"^[A-Za-z0-9_]+$")


def cfg_path(env_path: Path | None = None, values: dict[str, str] | None = None) -> Path:
    """Use explicit env override, or a cfg next to the service EnvironmentFile."""
    explicit = ((values or {}).get("KALICO_MONITOR_CFG") or
                os.environ.get("KALICO_MONITOR_CFG", ""))
    return (Path(explicit).expanduser() if explicit else
            (env_path or Path("~/.config/kalico-monitor/monitor.env").expanduser()).with_suffix(".cfg"))


def read_cfg(path: Path) -> dict[str, str]:
    return load_cfg(path)[0]


def load_cfg(path: Path):
    """One parser and validator for base settings, rules, templates and handlers."""
    from .custom_config import _parser, load_sections
    parser = _parser(path)
    sections = load_sections(path, parser)
    from .setup import validate_field  # Deferred to keep the parser import-light.
    values: dict[str, str] = {}
    if parser.has_section("discovery"):
        values.update({"KALICO_DISCOVERY_" + key.upper(): value
                       for key, value in parser.items("discovery")})
    if parser.has_section("monitor"):
        for option, raw in parser.items("monitor"):
            if option not in MONITOR_OPTIONS:
                raise ValueError(f"未知 [monitor] 配置项：{option}")
            env_key = MONITOR_OPTIONS[option]
            values[env_key] = validate_field(env_key, raw)
    for section, options in (("printer", PRINTER_OPTIONS), ("status", STATUS_OPTIONS)):
        if parser.has_section(section):
            for option, raw in parser.items(section):
                if option not in options:
                    raise ValueError(f"未知 [{section}] 配置项：{option}")
                values[options[option]] = validate_field(options[option], raw)
    if parser.has_section("hermes"):
        for option, raw in parser.items("hermes"):
            if option not in HERMES_OPTIONS:
                raise ValueError(f"未知 [hermes] 配置项：{option}")
            values[HERMES_OPTIONS[option]] = validate_field(HERMES_OPTIONS[option], raw)
    if parser.has_section("events"):
        pairs = []
        for kind, mode in parser.items("events"):
            if not _VALID_KIND.fullmatch(kind) or mode not in EVENT_MODES:
                raise ValueError(f"无效事件策略：{kind}={mode}（仅支持 off/direct/agent/both）")
            pairs.append(f"{kind}={mode}")
        value = ",".join(pairs)
        parse_modes(value)
        values["KALICO_EVENT_MODES"] = value
    return values, sections


def render_cfg(values: dict[str, str]) -> str:
    """Validate first, then produce a deterministic, secret-free configuration."""
    from .setup import validate_field
    lines = [
        "# Kalico Monitor standalone-service configuration (not printer.cfg).",
        "# Credentials and Hermes webhook settings remain in monitor.env.",
        "[monitor]",
    ]
    for option, key in MONITOR_OPTIONS.items():
        lines.append(f"{option}: {validate_field(key, values[key])}")
    for section, options in (("printer", PRINTER_OPTIONS), ("status", STATUS_OPTIONS)):
        lines.extend(["", f"[{section}]"])
        for option, key in options.items():
            lines.append(f"{option}: {validate_field(key, values[key])}")
    lines.extend(["", "[hermes]"])
    for option, key in HERMES_OPTIONS.items():
        lines.append(f"{option}: {validate_field(key, values.get(key, ''))}")
    lines.extend(["", "[events]", "# default applies to unlisted events."])
    raw = values.get("KALICO_EVENT_MODES", "")
    if raw:
        validated = parse_modes(raw)
        ordered = ["default"] + [name for name in LIFECYCLE_EVENTS if name in validated]
        ordered += [name for name in validated if name not in ordered]
    else:
        validated = parse_modes("")
        # Preserve the inheritance rule: no implicit per-event overrides.
        ordered = ["default"]
    for kind in ordered:
        lines.append(f"{kind}: {validated.get(kind, validated['default'])}")
    lines.append("")
    return "\n".join(lines)


def validated_content(path: Path, values: dict[str, str], extensions: str | None = None):
    """Validate exactly the complete candidate that will be written."""
    import configparser

    from .custom_config import load_sections, preserved_extension_text

    if extensions is None:
        extensions = preserved_extension_text(path)
    content = render_cfg(values) + extensions
    parser = configparser.ConfigParser(
        interpolation=None, strict=True, delimiters=(":", "="))
    parser.optionxform = str
    try:
        parser.read_string(content)
    except configparser.Error as exc:
        raise ValueError("Monitor CFG candidate is invalid") from exc
    if parser.defaults():
        raise ValueError("monitor.cfg 不支持 [DEFAULT] 节")
    return content, load_sections(path, parser)


def save_cfg(path: Path, values: dict[str, str], *, extensions: str | None = None) -> None:
    """Atomic 0600 replacement, failing closed on symlinks or invalid values."""
    content, _ = validated_content(path, values, extensions)
    if path.is_symlink():
        raise ValueError(f"拒绝覆盖符号链接形式的 Monitor CFG：{path}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".monitor-cfg-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
