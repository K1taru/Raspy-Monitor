# Enable administrator hardware controls on raspy

The dashboard runs as the `k1taru` user service. The optional system service handles only fan settings, CPU governor selection, and reboot over a local Unix socket. It uses no sudoers rule. The socket is restricted to `k1taru`, so other processes running as that same user share access to it. Fan and CPU governor changes require an active administrator session and a valid CSRF token. Reboot also requires the current password and a fresh TOTP code.

## Install and enable

1. Pull the reviewed commit and download its matching release artifact. For an existing manual deployment, refresh the installed launcher from that reviewed checkout before activating the release:

   ```bash
   cd ~/srv/source/Raspy-Monitor
   install -m 0700 pi-cicd/assets/runtime/deploy.sh .deploy/tools/deploy.sh
   bash .deploy/tools/deploy.sh --manual "$(git rev-parse HEAD)" "$HOME/raspy-monitor-artifact/$(git rev-parse HEAD)/release.tgz"
   ```

   For a first install, bootstrap using the [server guide](SERVER.md). Then install the optional system units from the same reviewed checkout:

   ```bash
   cd ~/srv/source/Raspy-Monitor
   sudo install -D -o root -g root -m 0644 Backend/hardware/broker.py \
     /usr/local/libexec/raspy-monitor-hardware.py
   sudo install -o root -g root -m 0644 setup/systemd/raspy-monitor-hardware.socket \
     setup/systemd/raspy-monitor-hardware.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now raspy-monitor-hardware.socket
   ```

   The units are configured for `k1taru`. On a different host, set both the socket owner and the user passed to the service command to the deployment account before installation.

2. Edit `.deploy/config/.env` and add or update exactly one `HARDWARE_CONTROLS=true` line. Then run:

   ```bash
   systemctl --user restart raspy-monitor.service
   curl -fsS http://127.0.0.1:8001/ready
   curl -fsS http://127.0.0.1:8001/capabilities
   ```

   The capability should report `{"hardware_controls":true}`. Reload the dashboard as an administrator. If the setting stays false, check `sudo journalctl -u raspy-monitor-hardware.service -n 30 --no-pager`. Adjust the port in the URLs if you configured another one.

## Verify cooling and rollback

With hardware controls enabled, Raspy Monitor starts in **Auto** and immediately takes over the Pi 5 fan. It runs the saved curve from 0% to 100% and renews its cooling lease every two seconds. The hardware service runs the fan at full speed from 60°C. If cooling still cannot hold the CPU below 75°C, the hardware service hands control back to the kernel. Missing temperature readings, an expired lease, or a hardware service failure also trigger the fallback. At low nonzero PWM values, actual fan RPM depends on the attached fan and may not match the requested percentage.

Inspect the dashboard after startup. Its fan mode should read **Auto**. Stop the app and check that the Pi resumes cooling:

```bash
systemctl --user stop raspy-monitor.service
sleep 9
cat /sys/class/thermal/thermal_zone0/mode
systemctl --user start raspy-monitor.service
```

The command should print `enabled` after the stop. Once the app starts again, it returns to Auto. Check these steps on the Pi before relying on the feature.

To disable the feature, set `HARDWARE_CONTROLS=false`, restart the user service, and run `sudo systemctl disable --now raspy-monitor-hardware.socket`. Confirm the thermal zone reports `enabled`.
