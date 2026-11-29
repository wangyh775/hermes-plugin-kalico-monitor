# 交互式配置中心与终端操作手册

简体中文 | [English](CLI_UX.md) · [首页](../README.zh-CN.md)

适用于整合后的 CLI 配置中心与动态事件发现功能。下列 SVG 均根据源码菜单及输出结构绘制，示例地址、数值和诊断结果仅用于说明，**不是实机截图**。请参见[安装部署](INSTALL.zh-CN.md)、[配置参考](CONFIGURATION.zh-CN.md)与[命令参考](COMMANDS.zh-CN.md)。

## 1. 打开配置中心

```bash
# 仓库目录；本地保存模式
.venv/bin/kalico-monitor config
# 已部署后的统一交互配置与同步应用
bash install.sh --reconfigure
```

![配置中心主菜单](media/cli/zh-CN/01-config-center.svg)

方向键 ↑ ↓ 选择，Enter 确认，Space 勾选，选择「返回」回上一级。Ctrl+C 取消交互；有未保存修改时通过退出确认放弃。非 TTY、TERM=dumb、设置 NO_COLOR 或 KALICO_MONITOR_PLAIN 时使用编号菜单；例如 `KALICO_MONITOR_PLAIN=1 .venv/bin/kalico-monitor config`。

顶部显示本地/应用模式、打印机名称、未保存修改数和 Moonraker HTTP 测试状态；「未测试」不是断线。测试 HTTP 不证明 WebSocket 或飞书可用。菜单按实际功能分类，不需要记旧版菜单编号。

## 2. 配置连接、通知目标及监控参数

![连接与密钥配置](media/cli/zh-CN/02-connection.svg)

- 打印机连接：打印机名称、Moonraker 地址及可选 API Key；普通字段回车保留，输入 `-` 清空（必填项仍需通过校验）。
- Hermes 与通知目标：Direct/Agent Webhook、签名密钥、各自飞书会话 ID。空会话 ID 继承 Hermes 默认群；本地模式可编辑端点，安装器模式由 Hermes 配置派生端点。密钥隐藏、可保留/重新输入，Webhook Secret 支持自动生成。
- 监控参数：断线确认至少 5 秒；停滞检测 0 关闭；进度报告 0 关闭，否则 5–1440 分钟。数据与授权：SQLite 路径与入站会话白名单，白名单不等于出站目标。
- 旧 `watch_nozzle_force` 保留 CFG 兼容，配置中心不展示该开关；如需启用现有 filament_force 接入，按[配置参考](CONFIGURATION.zh-CN.md)手动设置。Monitor 不接管传感器检测。

## 3. 事件管理中心

![按来源选择事件](media/cli/zh-CN/03-events.svg)

选择「事件管理与路由」，按来源分组或搜索事件名称/描述。目录中的事件不代表已在当前打印机实际观测；仅供目录查询的事件不可转发。注册的内置事件继承全局策略，已知可转发原生通知默认 off，自定义规则继承自身 mode；显式策略优先。动态事件继承发现默认策略（默认 Direct），而不是内置事件全局策略；支持搜索、路由和 Direct 消息编辑。未知/废弃策略只能移除。

![路由选择示例](media/cli/zh-CN/04-route.svg)

| 模式 | 行为 |
|---|---|
| 继承 | 清除当前事件独立覆盖 |
| off | 停止通知，不停止事件采集与历史记录 |
| direct | 无 LLM 的确定性通知 |
| agent | 交由 Hermes Agent；必须配置有效端点 |
| both | 双路独立投递与重试 |

选择通知方式后返回分类，选择「确认事件修改」仅暂存变更，仍需在主菜单审查并保存。关键故障快捷策略同时修改 klippy_shutdown 与 filament_jam_confirmed，其他事件不变。详见[事件路由](EVENT_ROUTING.zh-CN.md)。

## 4. 自定义规则

![自定义规则编辑与暂存](media/cli/zh-CN/05-rule.svg)

主菜单「自定义事件规则」→「新增规则」/选择现有规则→编辑。填写名称、Moonraker 对象、数值字段、比较方式 gt/ge/lt/le、阈值、持续时间（秒）、冷却时间（秒）、严重等级和默认路由。确认后进入草稿；最多32条。示例腔体 150°C 仅说明配置语法，不是工艺推荐。先用 `kalico-monitor discover` 核实对象，字段和阈值需要实机验证。

对应 CFG：

```ini
[event chamber_high]
source: moonraker
object: temperature_sensor chamber
field: temperature
condition: gt
threshold: 150
duration: 10
cooldown: 60
severity: warning
mode: direct
```

规则删除时如有路由、消息、Handler 等引用则拒绝，先移除相关引用。仅生成数值事件，不执行 G-code 或动作。

## 5. 状态字段与 Direct 消息

![状态字段勾选](media/cli/zh-CN/06-fields.svg)

「状态显示字段」控制 /kalico status 的输出内容，至少选一项；腔体对象留空为自动发现。消息编辑属于另一项功能，不改变状态快捷命令。

![Direct 消息字段勾选](media/cli/zh-CN/11-direct-fields.svg)

![Direct 模拟预览](media/cli/zh-CN/07-preview.svg)

主菜单「Direct 消息编辑」→搜索/留空显示全部→全局默认消息或单个事件→选择字段 / 编辑模板 / 模拟预览 / 恢复默认/继承。字段列表与模板互斥，选择一种覆盖另一种。模板使用白名单字段 `{printer}`、`{kind}`、`{force_g}` 等，输入字面 `\n` 表示换行；不支持表达式。示例模板：`{printer} | {kind}\nforce: {force_g} gf`。

预览复用生产消息渲染器，使用固定模拟数据，不发送 Webhook、不调用 LLM、不修改打印机；仅显示本地文本，不保证 Hermes 或飞书的最终渲染效果。Agent Handler 配置仍通过 CFG 编辑，保持冻结。

## 6. 保存、审查与应用

![配置审查和保存确认](media/cli/zh-CN/08-review.svg)

「预览并确认配置」会校验完整候选 ENV/CFG、显示脱敏字段差异及扩展节增删改。密钥不显示明文。磁盘文件在会话中发生修改、配置路径别名或符号链接不安全时拒绝写入。取消不写盘；单文件原子替换、私有备份与尽力回滚不能保证跨文件断电原子性，也不构成跨进程锁。

| 操作 | 本地 ENV/CFG | Hermes / 服务 |
|---|---|---|
| config → 确认保存 | 写入 | 不同步、不重启 |
| config --apply | 使用已保存配置并确认应用 | 同步路由及服务 |
| install.sh --reconfigure | 暂存、审查、确认 | 安装器后续确认并同步 |

```bash
.venv/bin/kalico-monitor config --show
.venv/bin/kalico-monitor config --check
.venv/bin/kalico-monitor config --apply
```

![配置应用结果](media/cli/zh-CN/10-apply.svg)

PASS/WARN/SKIP 含义不同。外部验证失败时可能保留已写入配置与服务，不等于安装回滚；应按实际报错排查，真实事件和 Agent 推理仍需验收。

## 7. 综合诊断与输出格式

![Doctor 综合诊断示例](media/cli/zh-CN/09-diagnostics.svg)

主菜单「综合诊断（已保存配置）」读取磁盘配置，不包含草稿；独立命令可指定离线检查、语言和格式。Doctor 不发送通知；PASS 表示该项检查通过，WARN 未验证/有风险，FAIL 失败。有 FAIL 返回码 2，无 FAIL 返回 0（包括 WARN）。

```bash
.venv/bin/kalico-monitor doctor --offline
.venv/bin/kalico-monitor doctor --format table
.venv/bin/kalico-monitor doctor --format json
.venv/bin/kalico-monitor events --format table --lang zh
.venv/bin/kalico-monitor handlers --format json
.venv/bin/kalico-monitor incidents list --format table
.venv/bin/kalico-monitor dead-letters list --format json
.venv/bin/kalico-monitor storage status --format plain
```

列表默认 auto（交互终端表格，重定向保留旧格式）；plain 保留旧输出，json 为结构化列表，table 显式表格。详情、discover、原始 WebSocket watch 仍为 JSON；test 仍为实际模拟通知。数据库只读诊断不要求守护进程签名密钥。详见[命令参考](COMMANDS.zh-CN.md)。

## 8. 中英文界面

`kalico-monitor config --lang en` 或 `bash install.sh --reconfigure --lang en`；主菜单 Language / 语言仅切换当前会话。环境变量 `KALICO_MONITOR_LANG=en` 设置新命令默认语言（默认 zh）。仅本地 CLI 标签/导航翻译；事件 ID、JSON、用户配置、消息模板、通知、守护进程日志及部分底层错误保持原样。

## 9. 验收

在实机 SSH 终端验证箭头/空格/取消、窄窗口与中英文、脱敏差异、保存和 apply 区分、Doctor 及真实飞书通知。图示不是现场验证结果；动态事件按来源分类，显示已观察/不可用/未确认；重新进入菜单可读取最新持久化目录。详见[动态事件发现](EVENT_DISCOVERY.zh-CN.md)。历史开发阶段不再作为用户操作目录。
