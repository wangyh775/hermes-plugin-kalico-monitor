# 动态事件发现与注册（Issue #32）

Monitor 仅复用 Moonraker HTTP/WebSocket JSON-RPC。安装新事件生产插件不需要修改 Monitor 源码，但插件必须通过 Moonraker 暴露可识别的事件。Klipper 内部 send_event 不等于 Moonraker 广播。

## 配置

默认启用，新增有效事件默认 direct（零 LLM）。已有内置事件与 filament_force 的订阅开关、默认策略不变；CFG 显式 off/direct/agent/both 优先于新发现事件的默认策略。关闭发现不影响已经存在的静态事件或历史队列策略。

```ini
[discovery]
enabled: true
moonraker_native: true
moonraker_agent: true
klipper_extension: true
default_mode: direct
```

default_mode 只接受 direct/off；如需 Agent，显式设置该事件路由。

## 接入约定

- 未知原生通知：JSON-RPC 2.0，无 id，method 为 notify_*，params 为单个结构化事件对象；对象 kind 等于 method。
- Agent 扩展：官方 notify_agent_event，params[0] 包含 agent、event、data；data 为下述对象，kind 等于 event。connected/disconnected 仅用于可用性。
- Klipper 扩展：对象状态可提供 event_manifest 和 events，前者可提前声明，后者可被动发现。Monitor 使用 printer.objects.list、printer.objects.query、printer.objects.subscribe。事件目录约定是本项目应用层格式，不是 Moonraker 官方标准。

事件示例：

```json
{"schema":1,"kind":"alarm","event_id":"boot:1","severity":"warning","value":42}
```

每种事件的 event_id 必须稳定且唯一。支持可选 boot_id（32位小写十六进制）和 seq（正整数）；event_id 等于 boot_id:seq 时支持日志游标及已知缺口告警。原始事件作为 Webhook event 载荷，不改变生产端数据。提供目录时，事件等级以首次登记为准。

Klipper get_status() 示例返回：

```json
{"event_manifest":{"schema":1,"events":{"alarm":{"severity":"warning"}}},"events":[]}
```

扫描每次最多32个对象，每5分钟轮转，启动、Klippy ready、重连时重新触发。即使 events 列表为空也可提前订阅，首次有效事件到达后自动注册；单纯存在该列表不会触发通知。只查询 event_manifest/events；最多订阅64个新对象，目录最多256种事件，动态事件载荷上限64 KiB，每次最多处理256条日志。普通状态、高频已知内部事件、认证相关通知、敏感字段、非法 JSON 不自动转发。未知实时信息事件按现有路由限频机制每2秒一次，记录保留；警告和关键事件不使用该限频。生产端不要提供机密数据。

动态键形如 discovered_klipper_<来源与事件>_<16位哈希>，实际名称以命令输出为准。目录按打印机名称存入现有 SQLite metadata；重复扫描不增加注册记录，重启后恢复目录。可用状态代表最近观察/对象发现，不保证真实通知已送达。

```bash
kalico-monitor events
kalico-monitor events --info <动态事件名>
kalico-monitor config
kalico-monitor config --check
```

在现有事件菜单中配置动态事件，或在 [events] 和 [message 动态事件名] 中使用实际键。未发现但符合保留命名空间的配置可预置；不产生虚假事件。

## 限制与验证

原生 Component 通知与 Agent 事件没有通用完整事件名称目录，未声明事件须首次出现后发现；仅枚举 Agent 连接不等于枚举其事件。事件日志有界，不能保证断线期间全部补读。现有 filament_force 专用适配器不受影响。Handler/Skill 冻结，不执行打印机动作或集成 Kiln。实际 Moonraker 与 Hermes/飞书验收需在设备完成。

官方接口：[Extensions](https://moonraker.readthedocs.io/en/latest/external_api/extensions/)、[JSON-RPC Notifications](https://moonraker.readthedocs.io/en/latest/external_api/jsonrpc_notifications/)、[Printer Status](https://moonraker.readthedocs.io/en/latest/external_api/printer/)。


统一 Rich/Questionary 配置中心将动态事件归入原来源分类，支持搜索、继承、显式路由与 Direct 消息编辑。重新进入菜单读取最新持久化目录。不恢复旧版独立编号编辑器，保留新版纯文本回退。


## filament_force 动态接入

每轮扫描优先检查 filament_force，读取可选 event_manifest 与 events。原有9种事件名称及 watch_nozzle_force 开关不变；新增有效事件继承发现默认策略，独立于旧开关。关闭 discovery 或对应传输开关可停止新事件接入，事件路由 off 则仅关闭通知。原生 notify_filament_force_<kind> 与状态日志共享同一适配器、事件 ID、boot_id/seq 游标、受力窗口校验和去重逻辑。新增事件使用稳定 discovered_klipper_* 键，保留原始负载和故障关联。生产端声明目录后可在首次事件发生前注册；旧生产端无目录时首次观察到事件也可发现。普通 paused/resumed 不受影响。序列缺口表示观察到的缺号，实时广播先于旧日志时后续可能补齐，并不证明永久丢失。重新进入事件配置菜单读取最新目录。原生广播仍需生产端实际注册对应通知，状态日志发现不依赖可选组件。历史已丢弃事件只能在上游日志仍保留时补读。不执行打印机动作。
