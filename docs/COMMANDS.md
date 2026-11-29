# Commands

English | [简体中文](COMMANDS.zh-CN.md) · [Home](../README.md)

Run `.venv/bin/kalico-monitor` from the repository.

| Command | Purpose |
|---|---|
| `config` | Interactive setup |
| `config --show` | Masked settings |
| `config --check` | Validate |
| `config --test` | Moonraker HTTP test |
| `config --apply` | Confirm and synchronize |
| `events` | Event registry |
| `events --native` | Native catalog |
| `events --info NAME` | Event details |
| `events --watch` | Base raw notifications |
| `discover` | List objects |
| `test NAME` | Synthetic notification; may invoke Agent |
| `handlers` | Inspect frozen Handler settings |
| `dead-letters list` | Read dead letters |
| `dead-letters show ID` | Read record |
| `incidents list` | Read incidents |
| `storage status` | Read storage health |

Hermes zero-LLM commands: `/kalico status`, `temp`, `force`, `alerts`, `health`, `help`.

force reads filament_force; watch subscribes only to base objects. Synthetic notifications do not create printer faults. No motion commands.
