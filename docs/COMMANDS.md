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


## Terminal output and diagnostics

| Command | Purpose |
|---|---|
| `config --lang en` | English configuration UI |
| `doctor` | Read-only diagnostics, no notification |
| `doctor --offline` | Skip live network probes |
| `doctor --format json` | Structured check results |
| `events --format table --lang en` | Event registry table |
| `handlers --format json` | Structured handler list |
| `incidents list --format table` | Incident table |
| `dead-letters list --format json` | Structured dead letters |
| `storage status --format plain` | Legacy storage status output |

List formats: auto/plain/json/table. Redirected auto preserves legacy output; detail/discover/watch remain JSON. Doctor returns 2 if any FAIL, otherwise 0 including WARN. See the [illustrated guide](CLI_UX.md).
