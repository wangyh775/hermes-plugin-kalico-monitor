# 系统集成

简体中文 | [English](INTEGRATION.md) · [首页](../README.zh-CN.md)

在打印机独立安装 filament_force，启用事件日志，在 Monitor 设置 watch_nozzle_force: 1。Monitor 只读 Moonraker API，发现可选对象，不可用时回退基础订阅。/kalico force 查询 filament_force。无源码依赖及旧受力模块。

```json
{"jsonrpc":"2.0","method":"printer.objects.subscribe","params":{"objects":{"filament_force":["events"]}},"id":1}
```

合法 schema-1 事件按源 event_id 去重，SQLite 和签名 Webhook event 保留原始受力样本。已知序号缺口告警；首次观察前或日志淘汰的数据不能恢复。参见[生产方协议](https://github.com/wangyh775/klipper-filament-force/blob/main/docs/events.md)。Hermes 负责会话授权与通知，Monitor 不控制打印机、不集成 Kiln。参见[验收清单](TESTING.zh-CN.md)。
