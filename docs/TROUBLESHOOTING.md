# Troubleshooting

English | [简体中文](TROUBLESHOOTING.zh-CN.md) · [Home](../README.md)

| Symptom | Check |
|---|---|
| Service absent | systemctl --user status kalico-monitor; login-free startup |
| No /kalico | Hermes plugin enabled, installed copy updated, Gateway reloaded and chat authorized |
| No printer status | Moonraker URL/API key, discover, config --test |
| Force events absent | watch_nozzle_force, filament_force.events, subscription health and producer retention |
| Duplicate notices | Distinguish paused from filament events and separate both routes; compare IDs |
| HTTP 502 / no chat_id | Hermes logs, target IDs and inherited defaults |
| Pending notifications | /kalico health, route policy, endpoints, signature and clock |
| Dead letters | dead-letters list/show; diagnose before any retry; no automatic replay |

Use config --check, install.sh --check and service logs. Redact secrets and preserve the DB. See [Chinese detailed troubleshooting](TROUBLESHOOTING.zh-CN.md).


## Doctor diagnostics

![Diagnostic example](media/cli/en/09-diagnostics.svg)

`kalico-monitor doctor` checks saved configuration, services, Moonraker, Hermes routes and heartbeat without sending notifications. Use `doctor --offline` to skip network probes or `doctor --format json` for structured output. FAIL exits 2; WARN is unverified. This illustration is not live evidence. See the [illustrated guide](CLI_UX.md).
