# Events

English | [简体中文](EVENTS.zh-CN.md) · [Home](../README.md)

Use `kalico-monitor events`, `events --native` and `events --info NAME` for the authoritative version-specific registry. Lifecycle kinds such as started/paused/resumed derive from print_stats, not same-named native notifications. Native notifications are opt-in; some are catalog-only. Custom rules generate numeric threshold events. See [event registry](EVENT_REGISTRY.md) and [full event reference](EVENTS.zh-CN.md).

The producer event dictionary is preserved in the signed envelope's event field. Source boot_id:seq is independent of Monitor task generation. Initial incident_id may be null and follow-ups reference it; source times are not UTC. Window samples are calibrated signed force with relative MCU print-time seconds; peak-preserving downsampling is not full ADC capture. Long outages may lose unread bounded journal entries. Source specification: [producer protocol](https://github.com/wangyh775/klipper-filament-force/blob/main/docs/events.md).

See [envelope schema](event-envelope-v1.schema.json) and [synthetic sample](examples/jam-event.json). HMAC-SHA256 covers timestamp + "." + exact body; X-Request-ID identifies alert and route. Direct delivered/duplicate and Agent accepted/duplicate have distinct meanings. Acceptance is not inference completion or guaranteed chat receipt.
