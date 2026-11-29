# Hermes Kalico Monitor

**Realtime, read-only Kalico/Klipper monitoring and Hermes notifications.**

[中文说明](README.zh-CN.md) · [Chinese deployment guide](docs/INSTALL.zh-CN.md) · [Configuration](docs/CONFIGURATION.zh-CN.md) · [Events](docs/EVENTS.zh-CN.md) · [Event routing](docs/EVENT_ROUTING.zh-CN.md) · [Troubleshooting](docs/TROUBLESHOOTING.zh-CN.md) · [Architecture and reliability](docs/EVENT_RELIABILITY.md) · [English handbook](docs/ARCHITECTURE.md) · [Commands](docs/COMMANDS.md) · [Integration](docs/INTEGRATION.md) · [Acceptance](docs/TESTING.md) · [Dynamic event discovery](docs/EVENT_DISCOVERY.md)

**Status:** Experimental. The plugin manifest currently says v0.3.0 while Python packaging still says 0.2.0; no real printer-to-Hermes-to-Feishu end-to-end validation has been completed. This is not a safety system.



## Interactive configuration center

![Configuration center (source-aligned illustration)](docs/media/cli/en/01-config-center.svg)

One staged editor for printer connection, Hermes destinations, event policy, custom rules, Direct messages and status fields. Keyboard navigation, masked diff review, bilingual labels and Doctor diagnostics.

```bash
.venv/bin/kalico-monitor config
bash install.sh --reconfigure
```

Local config saves files only; application and service restart require confirmation. Installer mode synchronizes Hermes. See the [illustrated user guide](docs/CLI_UX.md) and [command reference](docs/COMMANDS.md). Illustration, not a live screenshot.

## Dynamic event discovery

New compatible events are automatically discovered through the existing Moonraker connection, registered in SQLite and included in the unified routing and Direct message editors. New valid events default to Direct; explicit CFG overrides win. See the [discovery contract and limits](docs/EVENT_DISCOVERY.md).

## Monitor CFG and event management

PR #19 introduced a standalone `monitor.cfg` alongside `monitor.env`. It is not Klipper's printer.cfg. Explicit CFG business settings override legacy ENV values; the installer still mirrors some fields for compatibility. API keys and webhook secrets remain in ENV. See the [CFG reference and example](docs/CONFIGURATION.md).

The shared configuration center provides Events & routing and Hermes & destinations. Routes support off/direct/agent/both. After applying a new policy and restarting Monitor, pending routes no longer allowed are suppressed rather than retried; delivered history remains. Inbound authorization is separate from outbound targets. Use `-` in the relevant destination field to inherit the Hermes default chat.

```bash
.venv/bin/kalico-monitor config --check
.venv/bin/kalico-monitor config --apply
.venv/bin/kalico-monitor events
.venv/bin/kalico-monitor events --watch
.venv/bin/kalico-monitor discover
.venv/bin/kalico-monitor test paused
```

Apply requests confirmation, synchronizes Hermes routes and restarts the service. Watch observes raw Moonraker notifications; discover lists status objects, not arbitrary Kalico internal events. Test sends a real, explicitly synthetic notification according to policy, potentially invoking an LLM, without changing printer state or the production queue. Agent acceptance is not final delivery.

PR #20 adds regression coverage for policy suppression, SQLite migration, and paired config rollback. End-to-end Feishu delivery and real-printer integration still require separate verification; keep the deployment experimental.


## Architecture

```text
Printer host                                  AI host (RK3588 / Jetson / Linux PC)
Kalico + Moonraker -- LAN HTTP/WebSocket --> Kalico Monitor (systemd + SQLite)
                                                   |
                                                   v
                                            Hermes Gateway -> Feishu
                                            Hermes plugin -> read-only Moonraker HTTP
```

The printer and AI host may be separate machines on a mutually reachable LAN; they need not share a subnet. For simpler deployment, run the Monitor and Hermes Gateway on the same host so the Hermes Webhook stays on localhost. **The monitor never sends G-code, movement, heating, pause, or resume commands.** Klippy remains responsible for real-time control and any optional local force-based pause/Z correction.

## Implemented features

- Moonraker WebSocket status subscription; print completion, pause, cancellation, errors, Klippy shutdown/disconnect/recovery, and Moonraker outage/recovery.
- SQLite outbox with stable alert IDs, retries, and deduplication; signed Hermes V2 Webhook with `deliver_only: true` for normal zero-LLM notifications.
- Optional print-progress reports (`KALICO_PROGRESS_REPORT_MINUTES=30`; default 0/off).
- Optional stall detection (`KALICO_STALL_MINUTES`; default 0/off).
- Current `klipper-filament-force` event bridge (`watch_nozzle_force=1`); legacy nozzle-force alarms removed.
- Hermes-authorized zero-LLM `/kalico status`, `temp`, `force`, `alerts`, `health` and `help` slash commands, plus three read-only Agent tools.

- Per-event `direct`, `agent`, or `both` delivery via `KALICO_EVENT_MODES`, with an optional second Hermes Agent webhook. Durable independent retry records in SQLite and route-specific idempotency IDs; the default remains `direct`.
- Interactive `kalico-monitor config` wizard, including optional event policies in menu `8`, masked secrets, and read-only connectivity check.

**Boundaries:** Numeric custom rules use CFG, not arbitrary YAML or expressions. No multi-printer aggregation or remote printer control. The independent filament_force journal includes first-layer Z adjustment events when emitted by the producer; old raw force monitoring is not used.

## Linux one-click installer

If Hermes is already configured with Feishu and an LLM, use the automated bootstrap:

```bash
bash install.sh
```

The Linux setup also verifies and enables **login-free boot for Kalico Monitor** using a systemd user unit and logind Linger (may request sudo authorization). This does not change Hermes startup. To check or retry independently, run `bash install.sh --check-autostart` or `bash install.sh --enable-autostart`.

It prompts for the Moonraker URL, safely merges Hermes webhook routes without replacing existing Feishu/model settings, installs the Hermes plugin, manages the Monitor systemd user service, creates timestamped backups, and verifies the HTTP endpoints plus a harmless signed Feishu test notification. Default printer is `PEEK-01` and critical events use `both`. Full prerequisites, safeguards and limits: [Linux one-click guide](docs/ONE_CLICK_INSTALL.zh-CN.md).

## Reconfigure an existing installation

Run `bash install.sh --reconfigure` to interactively edit the existing Moonraker URL, printer name, status-report intervals, monitoring flags, optional chat restrictions and per-event routing. Existing values are preloaded; Enter preserves them, Cancel makes no changes, and only confirmed changes are applied. The installer backs up the old files, safely updates Hermes integration, restarts the relevant services and repeats connectivity checks. It does not reinstall the Hermes plugin in this mode.

## Manual quick start

```bash
git clone https://github.com/wangyh775/hermes-plugin-kalico-monitor.git
cd hermes-plugin-kalico-monitor
bash scripts/setup-user-service.sh
.venv/bin/kalico-monitor config  # interactive setup (or edit monitor.env manually)
```

Set `MOONRAKER_URL`, `HERMES_WEBHOOK_SECRET`, and `KALICO_MONITOR_DB`. `KALICO_ALLOWED_CHAT_IDS` is optional because Hermes Gateway handles inbound authorization. For model-assisted events also set `HERMES_AGENT_WEBHOOK_URL` and `KALICO_EVENT_MODES`. Merge [the Hermes Webhook example](docs/hermes-webhook.example.yaml) into `~/.hermes/config.yaml`; do not overwrite existing platform configuration. The webhook route secret must match for each enabled route. `agent` / `both` events require a configured `kalico-analysis` route. See the [event routing guide](docs/EVENT_ROUTING.zh-CN.md).

```bash
hermes plugins install "file://$PWD" --enable
systemctl --user enable --now kalico-monitor
journalctl --user -u kalico-monitor -f
```

The setup script **does not start** the daemon or modify Hermes settings. Installing the plugin does not start the independent Monitor service. See the [detailed Chinese installation guide](docs/INSTALL.zh-CN.md) for same-host and LAN-separated deployments, permissions, validation, and systemd variants.

## Testing and safety

```bash
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q
```

Tests are simulated; real Moonraker, Hermes Gateway and Feishu integration must still be validated. Independent thermal cutoffs, E-stop and power isolation are mandatory for high-temperature printers. See [NOTICE.md](NOTICE.md) for attribution.

## Upgrade notes

PR #7 (configuration wizard) and PR #8 (per-event Hermes routing) have been merged into `main`. Existing installs can update with `git pull`, reinstall using `.venv/bin/python -m pip install -e .`, then run `.venv/bin/kalico-monitor config` and restart the user service. The default remains zero-LLM direct delivery. GitHub CI passed on Python 3.10 and 3.12 with Ruff; real Gateway/Feishu end-to-end validation is still required. A `status=accepted` response acknowledges Agent task admission, not final analysis completion or Feishu delivery.

### filament_force event bridge

Enable KALICO_WATCH_NOZZLE_FORCE=1 to subscribe to the current filament_force.events journal. JAM, runout, diagnosis, confirmed resistance, Z adjustment and recovery events have independent routing. SQLite deduplicates source event IDs and retains the structured payload, forwarded in the signed Hermes webhook as event. Force traces are bounded peak-preserving samples, not full-rate ADC recordings. See [event protocol](https://github.com/wangyh775/klipper-filament-force/blob/feature/diagnostic-recovery-fsm/docs/events.md).

Per-event Direct fields and read-only Moonraker threshold rules: [Configuration guide](docs/EVENT_ROUTER.zh-CN.md).
