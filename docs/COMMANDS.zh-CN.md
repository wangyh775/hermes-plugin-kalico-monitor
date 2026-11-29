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


## 终端输出与诊断

| 命令 | 用途 |
|---|---|
| `config --lang en` | 英文交互配置 |
| `doctor` | 只读综合诊断（不发送通知） |
| `doctor --offline` | 跳过实时 HTTP/WebSocket 检查 |
| `doctor --format json` | 结构化诊断结果 |
| `events --format table --lang zh` | 事件注册目录表格 |
| `handlers --format json` | Handler 结构化列表 |
| `incidents list --format table` | 故障关联表格 |
| `dead-letters list --format json` | 死信结构化列表 |
| `storage status --format plain` | 存储健康旧格式 |

列表支持 auto/plain/json/table；重定向时 auto 保留旧输出，详情/发现/watch 仍为 JSON。Doctor 遇 FAIL 返回 2，否则 0（WARN 并不代表验证通过）。详见[图文操作手册](CLI_UX.zh-CN.md)。
