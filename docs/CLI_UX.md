# Configuration center and terminal user guide

English | [简体中文](CLI_UX.zh-CN.md) · [Home](../README.md)

Applies to the integrated CLI and dynamic discovery functionality. All paired SVGs follow source menus and output structure with synthetic values; **not live screenshots or acceptance evidence**. See [installation](INSTALL.md), [configuration](CONFIGURATION.md) and [commands](COMMANDS.md).

## 1. Open the configuration center

```bash
.venv/bin/kalico-monitor config
bash install.sh --reconfigure
```

![Configuration center](media/cli/en/01-config-center.svg)

Use ↑/↓, Enter, Space for checkboxes, Back to navigate and Ctrl+C to cancel. Exiting with unsaved changes asks for confirmation. Non-TTY, TERM=dumb, NO_COLOR or KALICO_MONITOR_PLAIN use numbered prompts; e.g. `KALICO_MONITOR_PLAIN=1 .venv/bin/kalico-monitor config`. The heading reports local/apply mode, printer name, staged change count and HTTP test status; Not tested is not a disconnected state. HTTP success does not verify WebSocket or Feishu.

## 2. Connections, destinations and monitoring

![Printer and secret settings](media/cli/en/02-connection.svg)

Printer connection: name, URL and optional API key. Enter retains ordinary fields, `-` clears when valid. Hermes & destinations: Direct/Agent endpoints, signing secret and chat IDs; an empty destination inherits the Hermes default chat. Installer mode derives endpoints, local mode allows editing. Secrets are masked; webhook secret can be generated. Monitoring: disconnect ≥5 seconds, stall 0 disables, progress 0 disables or 5–1440 minutes. Data & permissions: database path and inbound chat allowlist (not outbound routing). The legacy watch_nozzle_force switch is retained in CFG but hidden in the UI; enable the existing filament_force bridge using [configuration](CONFIGURATION.md).

## 3. Event manager

![Event categories](media/cli/en/03-events.svg)

Browse categories or search names/descriptions. Registered does not imply live firmware support. Catalog-only events cannot be forwarded. Built-ins inherit the global policy; known native forwardable notifications default off; custom rules inherit their own mode. Explicit settings win. Newly discovered valid events inherit the discovery default (Direct unless configured off), not the global built-in policy. Dynamic entries are available in search, routing and Direct message editing. Unregistered/obsolete policies may only be removed.

![Route selection](media/cli/en/04-route.svg)

| Mode | Meaning |
|---|---|
| Inherit | Remove the event override |
| off | Disable notification, not source tracking |
| direct | Deterministic notification, no LLM |
| agent | Hermes Agent endpoint must be configured |
| both | Independent routes and retries |

Confirm event changes stages edits, not a file save. The critical fault shortcut changes only klippy_shutdown and filament_jam_confirmed. See [routing](EVENT_ROUTING.md).

## 4. Custom numeric rules

![Rule editor](media/cli/en/05-rule.svg)

Custom event rules → Add rule or select an existing rule → Edit. Fill name, Moonraker object, field, comparator gt/ge/lt/le, threshold, duration and cooldown (seconds), severity and mode. Confirm to stage, up to 32 rules. A referenced rule cannot be deleted before its references are removed. Example values are illustrative, not printing recommendations. Verify object via `kalico-monitor discover` and field on the printer.

```ini
[event chamber_high]
source: moonraker
object: temperature_sensor chamber
field: temperature
condition: gt
threshold: 150
duration: 10
cooldown: 60
severity: warning
mode: direct
```

Rules only generate numeric-condition events; no G-code or actions.

## 5. Status fields and Direct messages

![Status field selection](media/cli/en/06-fields.svg)

Status display fields affect /kalico status; select at least one field. Empty chamber object means auto-discover. Direct messages are separate.

![Direct message field selection](media/cli/en/11-direct-fields.svg)

![Simulated preview](media/cli/en/07-preview.svg)

Direct message editor → search (empty shows all) → global default or event → Select message fields, Edit template, Simulated preview or Reset / inherit. Fields and templates are mutually exclusive; placeholders use the existing allowlist, literal `\n` denotes newline, no expressions. Example: `{printer} | {kind}\nforce: {force_g} gf`. Preview uses the production renderer with synthetic data; no webhook, LLM or printer action. Actual Hermes/Feishu formatting is not verified by preview. Agent Handler remains CFG-only and frozen.

## 6. Review, save and apply

![Review and confirmation](media/cli/en/08-review.svg)

Review & confirm configuration validates the complete ENV/CFG candidate and shows redacted field changes and extension additions/modifications/removals. Secrets are hidden. Concurrent file changes, unsafe aliases or symlinks block writing. Cancel before save leaves files unchanged. Atomic per-file replacement, private backups and best-effort rollback are not cross-process locking or cross-file power-loss atomicity.

| Entry point | Files | Hermes and services |
|---|---|---|
| config → confirm | Local write | No synchronization/restart |
| config --apply | Confirm saved settings | Synchronize routes and services |
| install.sh --reconfigure | Stage, review and confirm | Installer confirmation then synchronize |

```bash
.venv/bin/kalico-monitor config --show
.venv/bin/kalico-monitor config --check
.venv/bin/kalico-monitor config --apply
```

![Apply outcome](media/cli/en/10-apply.svg)

PASS, WARN and SKIP are distinct. Failed external checks can retain applied configuration and service state; they are not an installation rollback. Real events and Agent inference require acceptance.

## 7. Diagnostics and output

![Diagnostics](media/cli/en/09-diagnostics.svg)

Diagnostics in the configuration center read saved files, not the draft. Doctor sends no notification; PASS is a successful check, WARN is unverified/risk, FAIL is failure. Exit 2 if any FAIL, otherwise 0 including WARN.

```bash
.venv/bin/kalico-monitor doctor --offline
.venv/bin/kalico-monitor doctor --format table
.venv/bin/kalico-monitor doctor --format json
.venv/bin/kalico-monitor events --format table --lang en
.venv/bin/kalico-monitor handlers --format json
.venv/bin/kalico-monitor incidents list --format table
.venv/bin/kalico-monitor dead-letters list --format json
.venv/bin/kalico-monitor storage status --format plain
```

List auto output is a table in capable terminals and legacy format when redirected; plain preserves legacy, json is structured list output and table explicitly renders a table. Detail queries, discovery and raw WebSocket watch retain JSON; test sends a synthetic notification. Read-only database inspection does not require daemon signing credentials. See [commands](COMMANDS.md).

## 8. Language

`kalico-monitor config --lang en` or `bash install.sh --reconfigure --lang en`. Language / 语言 changes the current session; KALICO_MONITOR_LANG=en sets the default for new commands (zh by default). Translation is presentation-only: identifiers, JSON, user values, templates, notifications, daemon logs and some backend diagnostics remain unchanged.

## 9. Acceptance

Validate keyboard controls, cancellation, narrow SSH terminals, language switching, redaction, save/apply distinction and actual Feishu delivery on a real deployment. Illustrations are not live verification. Dynamic events appear in their source category with observed/unavailable/unconfirmed status. Reopen the editor to read the latest saved catalog; see [discovery](EVENT_DISCOVERY.md).
