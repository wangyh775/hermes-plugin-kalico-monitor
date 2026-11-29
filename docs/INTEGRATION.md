# Integration

English | [简体中文](INTEGRATION.zh-CN.md) · [Home](../README.md)

Install filament_force independently on the printer, enable its event journal, and set Monitor watch_nozzle_force: 1. Monitor reads only the Moonraker API, discovering optional objects and falling back to base subscription when unavailable. /kalico force queries filament_force. No source-code dependency or legacy force module.

```json
{"jsonrpc":"2.0","method":"printer.objects.subscribe","params":{"objects":{"filament_force":["events"]}},"id":1}
```

Valid schema-1 events are deduplicated by source event_id; original window samples remain in SQLite and signed webhook event. Known sequence gaps are reported; missing pre-observation/evicted entries cannot be recovered. See [producer protocol](https://github.com/wangyh775/klipper-filament-force/blob/main/docs/events.md). Hermes authorizes incoming chats and routes outgoing notifications. Monitor does not implement printer control or Kiln integration. Use the [acceptance checklist](TESTING.md).
