# Configuration

> See the [illustrated configuration center guide](CLI_UX.md) for staged event routing, numeric rules and Direct message templates. The legacy force switch remains in CFG but is hidden in the menu.

![Configuration center](media/cli/en/01-config-center.svg)


English | [简体中文](CONFIGURATION.zh-CN.md) · [Home](../README.md)

Use the standalone monitor.cfg alongside monitor.env. CFG business values override ENV; secrets/API keys and webhook endpoints remain in ENV. The wizard preserves validated extension sections.

```ini
[monitor]
watch_nozzle_force: 1
disconnect_seconds: 25
stall_minutes: 0
progress_report_minutes: 0
[events]
default: direct
filament_jam_confirmed: both
[message filament_jam_confirmed]
fields: printer,kind,severity,force_g,window_summary
[event chamber_high]
source: moonraker
object: heater_generic chamber
field: temperature
condition: gt
threshold: 150
duration: 10
cooldown: 60
mode: direct
[reliability]
subscription_refresh: 30
subscription_timeout: 20
observation_gap: 35
field_max_age: 120
connect_timeout: 5
```

Illustrative thresholds and object names only; configure actual hardware and Agent endpoint before use. The watch_nozzle_force switch only subscribes to filament_force.events. Deprecated nozzle_force_anomaly: off warns and can be removed. See the [full Chinese configuration reference](CONFIGURATION.zh-CN.md), [routing and custom rules](EVENT_ROUTER.zh-CN.md), [Handler syntax](EVENT_HANDLERS.md) (frozen) and [reliability settings](EVENT_RELIABILITY.md). Use config --check before config --apply. Do not disclose credentials.


Dynamic discovery uses the existing event and Direct message editors. See [discovery configuration](EVENT_DISCOVERY.md); explicit policies override the discovery default.
