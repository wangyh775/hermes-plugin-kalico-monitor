# Hermes Kalico Monitor

**Kalico / Klipper 实时监控与 Hermes 消息通知插件**

[English](README.md) · [安装与部署](docs/INSTALL.zh-CN.md) · [配置参考](docs/CONFIGURATION.zh-CN.md) · [事件与命令](docs/EVENTS.zh-CN.md) · [事件路由](docs/EVENT_ROUTING.zh-CN.md) · [故障排查](docs/TROUBLESHOOTING.zh-CN.md) · [架构与可靠性](docs/EVENT_RELIABILITY.zh-CN.md) · [系统架构](docs/ARCHITECTURE.zh-CN.md) · [命令](docs/COMMANDS.zh-CN.md) · [集成](docs/INTEGRATION.zh-CN.md) · [验收](docs/TESTING.zh-CN.md) · [动态事件发现](docs/EVENT_DISCOVERY.zh-CN.md)

> **状态**：实验性项目。当前 `plugin.yaml` 标记 v0.3.0，`pyproject.toml` 仍标记 0.2.0，尚未完成统一正式发布和真实打印机—Hermes Gateway—飞书端到端验收。模拟测试不等于实机可靠性或安全认证。

本项目面向高温 PEEK 等 3D 打印设备，通过 Moonraker 实时订阅 Kalico 状态，自动识别打印完成、暂停、故障、连接异常和可选 filament_force 插件事件，经 Hermes Webhook 向飞书等已连接渠道发送通知。常规告警不调用 LLM，也不依赖摄像头或 Obico。



## 交互式配置中心

![配置中心主界面（源码对应示意）](docs/media/cli/zh-CN/01-config-center.svg)

统一管理打印机连接、Hermes 通知目标、事件策略、自定义规则、Direct 消息和状态字段；支持中英文、方向键/空格、脱敏差异预览及 Doctor 诊断。

```bash
.venv/bin/kalico-monitor config
bash install.sh --reconfigure
```

普通 config 仅保存本地配置，应用与重启需确认；安装器模式将同步 Hermes。详见[图文操作手册](docs/CLI_UX.zh-CN.md)和[完整命令参考](docs/COMMANDS.zh-CN.md)。图为源码对应的界面示意，非实机截图。

## 动态事件发现

通过现有 Moonraker 连接自动发现符合协议的新事件，注册到 SQLite，并同步进入统一事件路由与 Direct 消息编辑器。新有效事件默认 Direct，CFG 显式策略优先。详见[动态发现协议与边界](docs/EVENT_DISCOVERY.zh-CN.md)。

## Monitor CFG 与逐事件通知配置

PR #19 已合并，支持独立 `monitor.cfg`、四种事件路由、飞书双路目标、事件列表与观察、模拟通知及配置应用。PR #20 修复默认策略继承、禁用事件的历史重试、飞书目标清空和两份配置回滚。在「Hermes 与通知目标」中输入 `-` 可清除显式群 ID 并继承 Hermes 默认群。完整说明见[配置参考](docs/CONFIGURATION.zh-CN.md#monitor-cfg-配置与事件管理)。项目尚未完成实机—Hermes—飞书端到端验收。


## 架构

```text
打印机控制主机                         AI 服务主机（RK3588 / Jetson / PC）
Kalico + Moonraker --LAN HTTP/WS--> Kalico Monitor (systemd + SQLite)
                                        |
                                        v
                                  Hermes Gateway -> 飞书
                                  Hermes 插件 -----> Moonraker 只读查询
```

**可以同机，也可以局域网分机部署**。Monitor 与 Hermes Gateway 建议同机；打印机与 AI 主机只需网络互通，不必同网段。打印机本地独立负责加热、运动、故障保护及 filament_force 的暂停/首层 Z 修正；本项目**不发送任何 G-code 或打印机控制指令**。

## 功能

| 功能 | 状态 |
| --- | --- |
| Moonraker WebSocket 实时状态订阅 | 已实现 |
| 打印完成、暂停、取消、错误及 Klippy/Moonraker 故障告警 | 已实现 |
| SQLite 告警持久化、失败重试和去重 | 已实现 |
| 打印过程定时状态报告 | 可选，默认关闭 |
| 停滞检测 | 可选，默认关闭 |
| `filament_force` 堵头诊断与恢复事件 | 可选，默认关闭；依赖 klipper-filament-force |
| `/kalico status/temp/force/alerts/health` 零 LLM 查询 | 已实现；由 Hermes 授权，可选附加聊天白名单 |
| 按事件设置 `direct` / `agent` / `both` | 已实现，默认全部 `direct` |
| SQLite 双路投递、独立重试与幂等 ID | 已实现 |
| `monitor.cfg` 数值阈值事件、Direct 消息字段配置 | 已实现（只读；详见事件路由文档） |

## 自定义 /kalico status 显示内容

在 `bash install.sh --reconfigure` 或 `kalico-monitor config` 的「状态显示字段」中勾选内容及设置腔体温度对象；最后通过「预览并确认配置」保存。默认包含打印状态、文件名、打印进度、喷嘴温度、热床温度、腔体温度、已打印时间及预计剩余时间。

配置文件示例：

```ini
KALICO_STATUS_FIELDS=state,file,progress,nozzle,bed,chamber,elapsed,remaining
KALICO_CHAMBER_OBJECT=
```

腔体温度留空时按对象名称尝试自动发现，不支持时显示 `—`。剩余时间使用 `print_duration` 和 G-code 文件进度粗略估算，不代表切片器提供的预测；状态或数据不足时显示 `—`。详见 [配置参考](docs/CONFIGURATION.zh-CN.md)。

## Linux 一键安装（推荐）

如果 Hermes 已经完成飞书及模型配置，可使用一键安装入口：

```bash
bash install.sh
```

Linux 安装成功后，还会配置 **Kalico Monitor 无人登录开机自启**（systemd 用户服务 + Linger），首次可能请求 sudo 授权；不修改 Hermes 启动。之后可用 `bash install.sh --check-autostart` 检查，或 `bash install.sh --enable-autostart` 单独补配。

向导会配置 Moonraker、自动合并 Hermes Webhook、安装插件、管理 systemd，并使用安全的测试通知验证飞书通道。默认 `PEEK-01` 与关键故障 `both`；具体权限前提、备份、回滚和限制见 [Linux 一键安装](docs/ONE_CLICK_INSTALL.zh-CN.md)。

## 安装后完整自检

安装和二次配置结束后，`install.sh` 自动进行只读自检。可随时单独执行：

```bash
bash install.sh --check
```

分项报告包括 Monitor 配置和 SQLite 心跳、systemd/Linger、Hermes 插件安装/启用状态与只读命令注册代码、Webhook 配置与密钥、Moonraker HTTP/WebSocket 连接、Hermes Gateway 健康检查。**FAIL 代表明确失败，WARN 表示尚未证明通过**；失败不会自动暂停打印或禁用 Monitor。飞书实际命令加载和消息最终接收仍需在真实会话验收。

代码更新不止 `git pull`：本地源码、运行中的 Monitor 服务和 Hermes 安装副本是独立的。更新后需要按情况更新 Python 环境、重启 Monitor、同步 Hermes 插件并重载 Gateway，最后运行自检。详细步骤见 [安装与部署](docs/ONE_CLICK_INSTALL.zh-CN.md)。

## 已安装后的二次交互配置

无需重新安装 Hermes 插件，直接在仓库目录执行：

```bash
bash install.sh --reconfigure
```

向导读取当前 `monitor.env`，展示已有值并允许逐项修改 Moonraker 地址、打印机名称、API Key、报告周期、停滞检测、断线阈值、事件路由及可选聊天限制。也可以只更改 `klippy_shutdown` / `filament_jam_confirmed` 的 `direct/agent/both` 模式，其他事件规则会保留。按回车保留原值，选择取消不会修改文件；提交后自动备份、同步 Hermes 路由及重启服务，并重新测试连通性。修改飞书与大模型本身仍由 Hermes 负责。详见 [Linux 安装与重配置](docs/ONE_CLICK_INSTALL.zh-CN.md)。

## 手动安装（Linux）

```bash
git clone https://github.com/wangyh775/hermes-plugin-kalico-monitor.git
cd hermes-plugin-kalico-monitor
bash scripts/setup-user-service.sh
.venv/bin/kalico-monitor config
```

填写 `MOONRAKER_URL`、`HERMES_WEBHOOK_SECRET`、`KALICO_MONITOR_DB` 等。`KALICO_ALLOWED_CHAT_IDS` 是可选的额外限制；入站权限由 Hermes 负责。需要 AI 分析时，在「Hermes 与通知目标」设置 Agent Webhook 地址，在「事件管理与路由」设置通知模式。将 [Webhook 示例](docs/hermes-webhook.example.yaml) 合并进 `~/.hermes/config.yaml`（**不要覆盖原配置**），配置相同 Secret 和目标飞书群 ID。

```bash
hermes plugins install "file://$PWD" --enable
systemctl --user enable --now kalico-monitor
journalctl --user -u kalico-monitor -f
```

脚本只准备服务，不自动启动；Hermes 插件与 Monitor 是两个独立组件。以上仅是概览，**首次部署请按照 [完整安装指南](docs/INSTALL.zh-CN.md)** 操作，包括前台验证、权限及实机验收。

## 常用配置

```ini
KALICO_PRINTER_NAME=PEEK-01
MOONRAKER_URL=http://192.168.1.100:7125
HERMES_WEBHOOK_URL=http://127.0.0.1:8644/webhooks/kalico-alert
HERMES_WEBHOOK_SECRET=替换为随机密钥
KALICO_DISCONNECT_SECONDS=25
KALICO_STALL_MINUTES=0
KALICO_PROGRESS_REPORT_MINUTES=30
KALICO_WATCH_NOZZLE_FORCE=0
HERMES_AGENT_WEBHOOK_URL=http://127.0.0.1:8644/webhooks/kalico-analysis
KALICO_EVENT_MODES=klippy_shutdown=both,filament_jam_confirmed=both
```

`192.168.1.100` 是示例 IP。默认关闭定时报告、喷嘴力监控和 LLM 路由；上例主动开启 30 分钟报告及两种异常的 `both` 模式。**Agent 路由和地址必须同步在 Hermes 中配置，否则对应事件无法正常发送**。详细默认值、参数限制和分机部署见 [配置参考](docs/CONFIGURATION.zh-CN.md)。

## filament_force 模块兼容性

Monitor 通过 `filament_force.events` 获取结构化诊断事件；旧 `nozzle_force_monitor` 告警源已退役。`/kalico force` 改为读取新模块状态。

## 测试与安全

```bash
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q
```

测试使用模拟 Moonraker 事件和本地 SQLite。当前未验证实际 Hermes Gateway 与飞书版本兼容性；Webhook 配置须在部署版本实测。高温设备必须保留独立过温保护、急停和断电措施，不能依赖 Hermes 代替安全联锁。

项目来源及许可说明见 [NOTICE.md](NOTICE.md)；开发约定见 [仓库指南](docs/REPOSITORY_SETUP.zh-CN.md)。

## 升级与事件路由

原 PR #7（交互配置向导）与 PR #8（Hermes 权限及双路事件路由）均已合并。既有部署升级时运行 `git pull`，再执行 `.venv/bin/python -m pip install -e .` 和 `.venv/bin/kalico-monitor config` 检查新增字段。配置保存后重启 Monitor；如 Hermes 配置有变更，还需按 Hermes 部署方式重载 Gateway。内置事件继承默认策略，已知原生通知默认关闭；默认策略为 `direct` 时不会自动调用 LLM。

事件模式说明、幂等机制、旧 SQLite 兼容和风险边界见 [事件路由](docs/EVENT_ROUTING.zh-CN.md)。GitHub CI 已覆盖 Python 3.10、3.12 与 Ruff；**尚未完成真实飞书和 Hermes 端到端验收**。

### filament_force 事件接入

启用 KALICO_WATCH_NOZZLE_FORCE=1 后订阅 `filament_force.events`（不再订阅旧 `nozzle_force_monitor`）。支持堵头、断料、诊断结果、确认高阻力、Z 补偿和恢复状态事件。每条事件携带唯一 ID，Monitor 保存 SQLite payload 并在 Hermes 签名 Webhook 的 event 字段转发受力窗口等结构化数据。详见 [事件文档](docs/EVENTS.zh-CN.md)。

### 自定义事件与 Direct 消息字段

新增 `[message]`、`[message 事件名]`、`[event 事件名]` 配置节：分别用于直推字段、单事件字段和只读 Moonraker 阈值规则。详情参见 [事件路由与通知模板](docs/EVENT_ROUTER.zh-CN.md)。Monitor 只生成及路由事件，不执行 Kiln/Moonraker 打印控制。
