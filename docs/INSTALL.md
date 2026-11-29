# Installation and upgrade

English | [简体中文](INSTALL.zh-CN.md) · [Home](../README.md)

Linux deployment uses a reachable Moonraker and configured Hermes Gateway. Prefer Hermes and Monitor on the same host. Remote Hermes webhooks require HTTPS. Back up config and database; never commit credentials.

```bash
git clone https://github.com/wangyh775/hermes-plugin-kalico-monitor.git
cd hermes-plugin-kalico-monitor
bash install.sh
bash install.sh --check
bash install.sh --check-autostart
```

Use `bash install.sh --reconfigure` for configuration changes. The installer can install the Hermes plugin, configure signed routes and set up the systemd user service. Check `systemctl --user status kalico-monitor` and `journalctl --user -u kalico-monitor -f`. Upgrade from the intended merged release after backing up monitor.env, monitor.cfg, DB and Hermes settings; synchronize configuration and validate actual chat receipt. See [complete installation guide](INSTALL.zh-CN.md) and [one-click guide](ONE_CLICK_INSTALL.zh-CN.md).


## Updated interactive setup and diagnostics

![Configuration center](media/cli/en/01-config-center.svg)

`bash install.sh --reconfigure` opens the shared staged editor; review and confirm application. Standalone `kalico-monitor config` only writes local settings; `config --apply` synchronizes Hermes and services. See the [illustrated guide](CLI_UX.md).

```bash
.venv/bin/kalico-monitor doctor --offline
.venv/bin/kalico-monitor doctor
```

Doctor is read-only and sends no notification; offline skips network probes. Verify actual event delivery separately.
