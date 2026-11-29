# 系统架构

简体中文 | [English](ARCHITECTURE.md) · [首页](../README.zh-CN.md)

![事件传输](media/zh-CN/10-sequence.svg)

Monitor 是独立只读服务，Klipper 与独立 filament_force 扩展仅通过 Moonraker HTTP/WebSocket 提供状态与事件。Monitor 不导入插件源码、不发送 G-code、不调用 Kiln、不控制打印机。Hermes 负责渠道授权及可选 Agent 分析。

| 模块 | 职责 |
|---|---|
| monitor.py | 订阅、连接状态转换、统一路由分配与独立投递 |
| event_registry.py | 统一事件注册 |
| events.py / watch.py | 生命周期转换 |
| filament_events.py / native_events.py | 事件来源适配 |
| rule_engine.py / reports.py | 阈值事件与进度报告 |
| storage.py | SQLite 队列及检查点 |
| monitor_cfg.py / custom_config.py | 配置 |
| notifier.py / message_templates.py | 签名 Webhook 与确定性消息 |
| quick.py / status.py | 只读查询 |
| setup.py / bootstrap.py | 安装与配置 |

详见[现行可靠性架构](EVENT_RELIABILITY.zh-CN.md)。图为概念流程，不是精确 RPC 抓包。
