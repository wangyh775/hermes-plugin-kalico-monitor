"""Read-only diagnostic queries. No replay, deletion or printer control."""
from __future__ import annotations

import argparse
import os
import sqlite3

from .cli_output import add_options, records
from .setup import default_path, read_env, validate_field


def inspect(path, group, action, event_id=None):
    with sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=1) as conn:
        conn.row_factory = sqlite3.Row
        if group == "dead-letters":
            if action == "show":
                if not event_id:
                    raise ValueError("event_id required")
                rows = conn.execute("SELECT * FROM dead_letters WHERE id=?", (event_id,))
            else:
                rows = conn.execute("SELECT id,kind,route,reason,created FROM dead_letters ORDER BY created DESC LIMIT 100")
        elif group == "incidents":
            rows = conn.execute("SELECT id,kind,incident_key,severity,created,delivered,suppressed FROM alerts WHERE incident_key IS NOT NULL ORDER BY created DESC LIMIT 100")
        else:
            rows = conn.execute("SELECT key,value FROM metadata WHERE key IN ('storage_health','rpc_health','subscription_health')")
        return [dict(row) for row in rows]


def main(args):
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=("dead-letters", "incidents", "storage"))
    parser.add_argument("action", choices=("list", "show", "status"))
    parser.add_argument("event_id", nargs="?")
    parser.add_argument("--file", type=type(default_path()), default=default_path(),
                        help="Monitor environment file (database location)")
    add_options(parser)
    parsed = parser.parse_args(args)
    if parsed.action not in {"dead-letters": ("list", "show"), "incidents": ("list",), "storage": ("status",)}[parsed.group]:
        parser.error("unsupported action")
    try:
        from pathlib import Path

        values = read_env(parsed.file.expanduser())
        path = Path(validate_field("KALICO_MONITOR_DB", os.getenv("KALICO_MONITOR_DB",
                                                                values["KALICO_MONITOR_DB"])))
        rows = inspect(path, parsed.group, parsed.action, parsed.event_id)
        # Full dead-letter payloads remain JSON by default; table is opt-in.
        fmt = "json" if parsed.action == "show" and parsed.format == "auto" else parsed.format
        records(rows, fmt, title=parsed.group.upper(), ascii_only=True, lang=parsed.lang)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
