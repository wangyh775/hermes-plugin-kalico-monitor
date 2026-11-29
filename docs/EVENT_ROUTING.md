# Event routing

English | [简体中文](EVENT_ROUTING.zh-CN.md) · [Home](../README.md)

![Independent routes](media/en/12-routing.svg)

| Mode | Behavior |
|---|---|
| off | Suppress delivery, not source detection |
| direct | Deterministic signed message, no model |
| agent | Hermes analysis endpoint |
| both | Independent Direct and Agent delivery/retry |

Explicit CFG event policy overrides defaults. Unknown event names are rejected; use the registry or define a validated numeric rule. Native events default off. Direct fields or literal templates are configurable. Agent Handler/Skill bindings already exist but are frozen.

```ini
[events]
default: direct
filament_jam_detected: direct
filament_jam_confirmed: both
[message filament_jam_confirmed]
template: "{printer}: {kind} - {force_g} gf"
```

Use a literal template without the surrounding quotes if the desired output should omit them. Confirm the Agent endpoint and chat targets before enabling both. See [custom rules and fields](EVENT_ROUTER.zh-CN.md), [Chinese route reference](EVENT_ROUTING.zh-CN.md) and [reliability](EVENT_RELIABILITY.md).


## Interactive routing

![Route selection](media/cli/en/04-route.svg)

Events & routing supports search, inheritance and explicit route overrides. Direct message editor supports fields, templates, reset and simulated preview. Confirming event changes stages them; save from the main menu. See the [illustrated guide](CLI_UX.md).
