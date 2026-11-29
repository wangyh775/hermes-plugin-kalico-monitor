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
