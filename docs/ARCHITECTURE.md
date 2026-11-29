# Architecture

English | [简体中文](ARCHITECTURE.zh-CN.md) · [Home](../README.md)

![Event transport](media/en/10-sequence.svg)

Monitor is a standalone read-only service. Klipper and its independent filament_force extension expose status/events only through Moonraker HTTP/WebSocket. Monitor does not import the extension, send G-code, call Kiln, or control the printer. Hermes owns channel authorization and optional Agent analysis.

| Module | Responsibility |
|---|---|
| monitor.py | Subscription, connection transitions, route assignment and independent workers |
| event_registry.py | Canonical event definitions |
| events.py / watch.py | Lifecycle state transitions |
| filament_events.py / native_events.py | Source adapters |
| rule_engine.py / reports.py | Threshold events and progress reports |
| storage.py | SQLite outbox and checkpoints |
| monitor_cfg.py / custom_config.py | Configuration |
| notifier.py / message_templates.py | Signed webhook and deterministic message |
| quick.py / status.py | Read-only queries |
| setup.py / bootstrap.py | Installation and configuration |

See [current reliability architecture](EVENT_RELIABILITY.md) for state, retry and database behavior. The diagram is a conceptual event flow, not an exact RPC trace.
