# Configuration center — CLI UX (A–C)

Run `kalico-monitor config` (local save only), or `bash install.sh --reconfigure`
(stage changes, confirm, then synchronize the existing Hermes and systemd setup).
Both share the same menus, field validators, event registry and staged review.
Use arrow keys and Enter; Space toggles status fields. Select Back to return,
or Ctrl+C to cancel. Set `KALICO_MONITOR_PLAIN=1` or `NO_COLOR=1` for
plain numbered prompts. Noninteractive inspection flags retain their output.

The Event Manager groups registered events by source, supports searching by name
or description, and edits existing custom rules' notification modes. Catalog-only
events are read-only; native forwardable events inherit off, built-in events
inherit the global policy, and custom rules inherit their own configured mode.
Registry membership is not evidence of live firmware support.
Message templates and rule creation still use monitor.cfg (phase D).
The old nozzle-force setting is retained for file compatibility, not exposed
in the new configuration menu. Secrets are masked, including in the diff.
Installer-managed webhook URLs are derived by bootstrap; local mode can edit them.
Local save never applies Hermes settings or restarts services.

## 中文

`kalico-monitor config` 仅保存本地配置；`bash install.sh --reconfigure`
使用同一配置中心，确认后沿用原有安装器同步 Hermes 和服务。
方向键选择、Enter 确认、Space 勾选字段；返回菜单或 Ctrl+C 取消。
`KALICO_MONITOR_PLAIN=1` / `NO_COLOR=1` 可使用纯文本编号菜单。
事件按来源分类，支持名称/描述搜索；目录事件只读，原生事件默认关闭，
内置事件继承全局策略，自定义规则继承自身策略。注册不代表实际观测。
消息模板与新增规则仍通过 monitor.cfg 管理。旧喷嘴力配置保留兼容读取，
但不再显示。密钥和差异预览均脱敏。未执行保存不会写入配置。

## Phase D/E

Custom Events and Direct Messages edit a staged CFG extension draft. Rule edits use the existing parser; deletion fails while an event has references. Message fields/templates are mutually exclusive; reset inherits the default. Preview uses fake data, never sends a notification. A full CFG validation occurs before committing; edits to the file during a session cause a conflict warning. `kalico-monitor doctor [--offline]` checks saved configuration and services, not the draft. The same diagnostic view is available in the configuration center. Existing `config --apply` and installer confirmation are still required to restart services.

自定义规则、Direct 消息字段及模板在草稿中编辑，支持恢复继承及模拟预览；有引用的规则不能直接删除。完整 CFG 校验通过后才保存；编辑期间发现磁盘 CFG 被修改则拒绝覆盖。综合诊断只读取已保存配置，不发送通知。Agent Handler 编辑仍使用 CFG。

The installer and `config --apply` share the application summary; PASS, WARN and SKIP are distinguished, and simulated previews do not imply actual notification delivery.

## Phase F — output and language

- `kalico-monitor config --lang en` / `bash install.sh --reconfigure --lang en` (default `zh`). Switch Language / 语言 in the configuration center; this is session-only. `KALICO_MONITOR_LANG=en` sets the default for new commands.
- `kalico-monitor events --format table --lang en`, `handlers --format json`, `incidents list --format table`, `dead-letters list --format json`, `storage status --format plain`, `doctor --format json`.
- `auto` renders lists as tables in capable terminals; redirected outputs preserve legacy formats. `plain` preserves legacy formats; `json` provides structured list output; `table` explicitly requests tables. Detail queries, discovery and raw WebSocket watch retain JSON; test sends remain unchanged.
- CLI-owned navigation/labels are localized; backend diagnostics/errors, user values, persisted event IDs, raw JSON, actual notification rendering and custom templates remain unchanged. No locale changes to daemon logs or the Hermes bot.

中文：配置中心支持会话内中英文切换；环境变量可设置新命令默认语言。表格只改变终端显示，不改变事件语义、JSON 结构或消息通知语言。部分底层错误、诊断详情保留原文。

## Phase G — transaction and terminal hardening

Both CFG and ENV are checked for changes since opening the editor. Apply checks all transaction targets before writing; symlinks and aliased targets are refused. Single Ctrl+C during writes triggers best-effort rollback, with failures reported. This is optimistic detection, not a cross-process lock or power-loss journal. Plain checkbox cancellation does not materialize inherited settings. DB inspection reads the configured DB path without a webhook secret; `--file` selects the environment file. Templates that cannot round-trip through INI (e.g. comment-prefixed lines) are rejected. Existing ambiguous duplicate default message sections must be corrected manually.

中文：编辑期间检测 ENV/CFG 外部修改；应用前检查目标路径，拒绝符号链接及别名。单次 Ctrl+C 触发尽力回滚，不等价于并发锁或断电事务。取消消息字段不会生成覆盖项。存储检查无需签名密钥。无法无损写回 INI 的模板拒绝暂存；重复默认消息节需手工修复。

Configuration backups are opened exclusively with mode 0600 before any data is copied. Automated prompt tests exercise Questionary arrow keys, Space, Enter and Ctrl+C using a virtual input/output session; this is not an SSH or device acceptance test.
