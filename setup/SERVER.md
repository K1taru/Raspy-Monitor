# Deploy on raspy as a user service

Use `~/srv/source/<GitHubRepo>` for clones, `~/srv/systemd/` to find installed user units, and `~/srv/backups/<app>` for recovery outside the checkout. Bootstrap creates private `.deploy/` config, data, tools, releases and logs inside each clone. Development uses the root `.env` as usual.

## Prepare and retire the old installation

1. Create `mkdir -p ~/srv/source ~/srv/systemd ~/srv/backups`. Inventory active units, environment files, ports and release symlinks before relocating a checkout. Handle IAM's release directory with its service cutover and verify its Git worktree pointers.
2. Inspect `sudo systemctl cat pi-monitor.service` and `sudo journalctl -u pi-monitor.service`. Preserve the old unit, drop-ins, recoverable configuration and any database under a private migration backup. Keep uploaded files and database sidecar files with their original data. Stop writes before copying a database and validate it.
3. Run `sudo systemctl disable --now pi-monitor.service` if it still exists. Restore kernel fan control and confirm fan and thermal status before removing the old fan helper or its backup files. If the legacy helper is missing or cannot restore cooling, resolve that with the server administrator before proceeding.
4. Remove verified obsolete unit files and drop-ins from `/etc/systemd/system/`, the corresponding rules under `/etc/sudoers.d/`, old helpers under `/usr/local/bin/` and their stale files under `/run/`. Check whether another unit still uses each file. Then run `sudo systemctl daemon-reload` and verify the old unit and listener are gone.
5. Enable the user manager once with `sudo loginctl enable-linger k1taru`.

## Bootstrap a verified build

Use the reviewed package for the exact checked-out commit from the hosted **Verify and package release** job. The ARM64 wheel bundle targets Python 3.13. Check `python3 --version` on raspy and use a build for the same Python minor version. Extract GitHub's artifact ZIP to obtain `release.tgz`. Run from the clone as `k1taru`:

```bash
git clone https://github.com/K1taru/Raspy-Monitor.git ~/srv/source/Raspy-Monitor
cd ~/srv/source/Raspy-Monitor

python3 pi-cicd/scripts/bootstrap.py \
  --app-id raspy-monitor --type python \
  --health-url http://127.0.0.1:8001/ready \
  --artifact /path/to/release.tgz --env-file /path/to/reviewed.env \
  --prepare-command setup/prepare-release.sh \
  --exec '{current}/setup/start-service.sh' '{config}/.env' '{data}' '{logs}'
```

Use the same port in the probe, production env and Cloudflare route. If you have a recovered database, put a verified SQLite copy at `.deploy/data/monitor.db` before starting bootstrap. Use an initial admin account when no database survived. Review `.deploy/config/.env` privately. Keep copies of secrets and data under the private backup location, since deletion or a Git clean that includes ignored files can remove the entire local deployment.

Verify with `systemctl --user status raspy-monitor.service`, `curl --fail http://127.0.0.1:8001/ready`, and `journalctl --user -u raspy-monitor.service`. Check the tunnel, login, recovered history, kernel fan control and service operation after logout. Verify boot startup during the next maintenance window. The user service keeps hardware readings. To opt in to administrator controls, follow the [hardware setup guide](HARDWARE.md).

## CI/CD and monitoring

Use the `pi-cicd` renderer with `--type python --project raspy-monitor --repo-name Raspy-Monitor --service raspy-monitor.service --health-url http://127.0.0.1:8001/ready`. Keep this repository's `scripts/pi-ci.sh` as its build adapter. For the private shared pipeline set `PI_ARM64_BUILD=true` and `PI_PYTHON_VERSION=3.13`, publish and pin the reviewed shared workflows, and verify runner isolation and the healthy baseline before activation. Keep one build workflow when switching fully to the shared pipeline.

For manual updates as the host operator, pull the reviewed main commit with `git pull --ff-only`, obtain its build artifact, then run `bash .deploy/tools/deploy.sh --manual "$(git rev-parse HEAD)" /path/to/release.tgz`. This uses the same readiness and rollback checks.

Service output is in the user journal. Deployment events are in `.deploy/logs/deploy.jsonl` and can be read by an optional monitoring tool. Verify persistent journal storage for cross-boot logs. Each app continues to deploy without a Raspy Monitor instance.
