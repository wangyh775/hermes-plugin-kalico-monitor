"""Human-facing tables with stable machine output and no runtime dependencies."""
from __future__ import annotations

import json
import os
import sys

from .cli_locale import LANGUAGES, language, tr

FORMATS = ("auto", "plain", "json", "table")


def add_options(parser):
    parser.add_argument("--format", choices=FORMATS, default="auto",
                        help="output format (auto preserves legacy output on pipes)")
    parser.add_argument("--lang", choices=LANGUAGES, default=None, help="UI language: zh/en")


def use_table(fmt):
    return fmt == "table" or (fmt == "auto" and sys.stdout.isatty()
                              and os.getenv("TERM") not in {"", "dumb"}
                              and "NO_COLOR" not in os.environ
                              and "KALICO_MONITOR_PLAIN" not in os.environ)


def dump(data, *, ascii_only=False):
    print(json.dumps(data, ensure_ascii=ascii_only, indent=2))


def safe_text(value):
    if value is None:
        return "—"
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False)
    return "".join(c if c.isprintable() or c in "\n\t" else f"\\x{ord(c):02x}" for c in str(value))


def table(title, columns, rows, *, lang=None, console=None):
    """Rows are (value, ...) or plain strings; never interpret markup or escapes."""
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text

    no_color = ("NO_COLOR" in os.environ or "KALICO_MONITOR_PLAIN" in os.environ
                or os.getenv("TERM") in {"", "dumb"})
    console = console or Console(no_color=no_color, color_system=None if no_color else "auto")
    result = Table(title=Text(title), header_style="bold cyan", expand=True,
                   show_lines=False)
    for column in columns:
        result.add_column(Text(column))
    for row in rows:
        result.add_row(*(Text(safe_text(value), style={
            "PASS": "green", "WARN": "yellow", "FAIL": "red",
            "direct": "cyan", "agent": "blue", "both": "magenta", "off": "dim",
            "catalog": "dim",
        }.get(str(value), "")) for value in row))
    if not rows:
        console.print(Text(tr("无记录", language(lang)), style="dim"))
        return
    console.print(result)


def records(data, fmt, *, title, columns=None, ascii_only=False, lang=None):
    if not use_table(fmt):
        dump(data, ascii_only=ascii_only)
        return
    keys = columns or (list(data[0]) if data else [])
    table(title, keys, [[row.get(key) for key in keys] for row in data], lang=lang)
