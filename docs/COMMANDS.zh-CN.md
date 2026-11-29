# 命令参考

简体中文 | [English](COMMANDS.md) · [首页](../README.zh-CN.md)

在仓库中使用 `.venv/bin/kalico-monitor`。

| Command | 用途 |
|---|---|
| `config` | 交互配置 |
| `config --show` | 脱敏配置 |
| `config --check` | 校验 |
| `config --test` | HTTP 测试 |
| `config --apply` | 确认应用 |
| `events` | 事件注册表 |
| `events --native` | 原生事件目录 |
| `events --info NAME` | 事件详情 |
| `events --watch` | 基础原生通知观察 |
| `discover` | 对象列表 |
| `test NAME` | 模拟通知；可能调用 Agent |
| `handlers` | 查询冻结的 Handler 配置 |
| `dead-letters list` | 查询死信 |
| `dead-letters show ID` | 查询详情 |
| `incidents list` | 查询故障关联 |
| `storage status` | 查询存储健康 |

Hermes 零 LLM 命令： `/kalico status`, `temp`, `force`, `alerts`, `health`, `help`.

force 查询 filament_force；观察命令仅订阅基础对象，模拟通知不制造真实故障。无打印动作命令。
