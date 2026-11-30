# Deploy on raspy as a user service

Use `~/srv/source/<GitHubRepo>` for clones, `~/srv/systemd/` to find installed user units, and `~/srv/backups/<app>` for recovery outside the checkout. Bootstrap creates private `.deploy/` config, data, tools, releases and logs inside each clone. Development uses the root `.env` as usual.

Follow the [security operations guide](SECURITY.md) before bootstrap or automatic pickup of the first security release.

## Prepare and retire the old installation

1. Create `mkdir -p ~/srv/source ~/srv/systemd ~/srv/backups`. Inventory active units, environment files, ports and release symlinks before relocating a checkout. Handle IAM's release directory with its service cutover and verify its Git worktree pointers.
2. Inspect `sudo systemctl cat pi-monitor.service` and `sudo journalctl -u pi-monitor.service`. Preserve the old unit, drop-ins, recoverable configuration and any database under a private migration backup. Keep uploaded files and database sidecar files with their original data. Stop writes before copying a database and validate it.
3. Run `sudo systemctl disable --now pi-monitor.service` if it still exists. Restore kernel fan control and confirm fan and thermal status before removing the old fan helper or its backup files. If the legacy helper is missing or cannot restore cooling, resolve that with the server administrator before proceeding.
4. Remove verified obsolete unit files and drop-ins from `/etc/systemd/system/`, the corresponding rules under `/etc/sudoers.d/`, old helpers under `/usr/local/bin/` and their stale files under `/run/`. Check whether another unit still uses each file. Then run `sudo systemctl daemon-reload` and verify the old unit and listener are gone.
5. Enable the user manager once with `sudo loginctl enable-linger k1taru`.

## Bootstrap a verified build

Use the reviewed package for the exact checked-out commit from the hosted **Verify and package release** job. The Pi needs Python 3.12 or newer for the release tools. Check `python3 --version` on raspy and set the repository variable `PI_PYTHON_VERSION` to the same Python minor version before the hosted build. The default is 3.13. The Pi downloads the artifact directly from GitHub; no transfer from a workstation is required. First create a fine-grained personal access token scoped to this repository with **Actions: read** and **Deployments: write**. Run from the clone as `k1taru`:

```bash
git clone https://github.com/K1taru/Raspy-Monitor.git ~/srv/source/Raspy-Monitor
cd ~/srv/source/Raspy-Monitor
install -d -m 700 .deploy/config
install -m 600 /dev/null .deploy/config/actions-token
nano .deploy/config/actions-token
python3 scripts/pi-cicd/pull-service.py --bootstrap-download
SHA=$(git rev-parse HEAD)

python3 pi-cicd/scripts/bootstrap.py \
  --app-id raspy-monitor --type python \
  --health-url http://127.0.0.1:8001/ready \
  --artifact "$PWD/.deploy/bootstrap/$SHA/release.tgz" --env-file /path/to/reviewed.env \
  --prepare-command setup/prepare-release.sh \
  --exec '{current}/setup/start-service.sh' '{config}/.env' '{data}' '{logs}'
```

Use the same port in the probe, production env and Cloudflare route. If you have a recovered database, put a verified SQLite copy at `.deploy/data/monitor.db` before starting bootstrap. Provision an administrator with the account CLI after bootstrapping the new release when no database survived. Review `.deploy/config/.env` privately. Keep copies of secrets and data under the private backup location, since deletion or a Git clean that includes ignored files can remove the entire local deployment.

Verify with `systemctl --user status raspy-monitor.service`, `curl --fail http://127.0.0.1:8001/ready`, and `journalctl --user -u raspy-monitor.service`. Check the tunnel, login, recovered history, kernel fan control and service operation after logout. Verify boot startup during the next maintenance window. The user service keeps hardware readings. To opt in to administrator controls, follow the [hardware setup guide](HARDWARE.md).

## CI/CD and monitoring

The public repository's `release.yml` runs `scripts/pi-ci.sh` on a GitHub-hosted ARM64 runner for pull requests and pushes to `main`. It builds the React frontend, prepares ARM64 Python wheels, and runs `setup/verify-release.sh`. The Pi has **no GitHub Actions runner**. Its user timer checks GitHub every two minutes, selects a successful first-attempt push run by `K1taru` for the current public `main` SHA, and downloads that run's matching artifact. The puller checks the artifact digest and commit marker; the installed deploy script checks `main` again before activation, backs up data, switches the user service, checks `/ready`, and rolls back if needed. A failed build leaves the healthy release running. The Pi does no build or test work.

Before enabling deployment:

1. Allow only `K1taru` to change `main` or executable workflows, require the hosted test check on `main`, and disable force pushes and branch deletion. Fork pull requests are outside this deployment design.
2. Finish the bootstrap above from a **verified hosted artifact** for the exact commit and confirm the healthy baseline in `.deploy/last-good.json`. Match `PI_PYTHON_VERSION` to the Pi's `python3` minor version so the ARM64 wheels install. Back up the app database and `.deploy/config/.env` before migrating from the old system service.
3. Run `bash setup/ci-cd/install-tools.sh` as `k1taru` from the production clone. This installs reviewed deployment scripts into `.deploy/tools` while preserving the local config and prepare command. Reinstall these tools deliberately when their checked-in versions change.
4. Before bootstrap, create a fine-grained personal access token scoped only to `K1taru/Raspy-Monitor` with **Actions: read** and **Deployments: write**. Save it privately on the Pi at `.deploy/config/actions-token` with owner `k1taru` and mode `0600`; never put it in Git or a command argument. The puller reads hosted runs and artifacts and writes GitHub deployment statuses; it does not need Contents write. Rotate the token before expiry. Replace an older Actions-read-only token before installing this version of the puller.
5. Confirm the app is a `k1taru` **user** service pointing at `.deploy/current`, and `/ready` succeeds on `127.0.0.1:8001`. The Pi needs outbound HTTPS to GitHub and its artifact storage, but no inbound deployment listener or SSH access from Actions.

On the Pi, check the baseline without changing the release:

```bash
cd ~/srv/source/Raspy-Monitor
TARGET_SHA="$(python3 .deploy/tools/release.py read .deploy/last-good.json sha)" \
  bash .deploy/tools/deploy.sh --dry-run
```

Install and enable the user timer after the dry run succeeds:

```bash
mkdir -p ~/.config/systemd/user
install -m 600 setup/ci-cd/raspy-monitor-pull.service ~/.config/systemd/user/
install -m 600 setup/ci-cd/raspy-monitor-pull.timer ~/.config/systemd/user/
systemctl --user daemon-reload
python3 .deploy/tools/pull-service.py --check
systemctl --user enable --now raspy-monitor-pull.timer
systemctl --user list-timers raspy-monitor-pull.timer
```

Push a reviewed commit to `main` and inspect the hosted build. The Pi should deploy within about two minutes of a successful run. A failed test leaves the Pi untouched; an unhealthy deployment restores the previous release. Inspect `journalctl --user -u raspy-monitor-pull.service` and `.deploy/logs/deploy.jsonl`. GitHub [warns against using self-hosted runners for public repositories](https://docs.github.com/en/actions/reference/security/secure-use); this design keeps the runner off the public repository.
Only first-attempt runs are eligible; after a failed or expired run, push a new commit instead of rerunning the old workflow.

The Pi also reports each attempted release to [GitHub Deployments](https://github.com/K1taru/Raspy-Monitor/deployments) under `production`: `in_progress` when it starts, `success` after the local readiness check, `failure` when the previous healthy release is restored, or `error` when the result needs inspection. If the currently installed SHA is already healthy, the next poll creates or repairs its success status. A failed hosted build has no Pi deployment attempt; see its failure under GitHub Actions. GitHub reporting failure stops a new attempt before activation, and a missed final status is retried on the next poll when the release is healthy.

To enable reporting on an already running Pi after the reporting code reaches `main`:

```bash
cd ~/srv/source/Raspy-Monitor
git switch main
git pull --ff-only origin main
bash setup/ci-cd/install-tools.sh
nano .deploy/config/actions-token  # replace the old token with Actions: read + Deployments: write
chmod 600 .deploy/config/actions-token
systemctl --user start raspy-monitor-pull.service
systemctl --user show raspy-monitor-pull.service -p Result -p ExecMainStatus
```

The start reports the already healthy release even if the timer deployed that SHA before the new tools were installed. Check the [Deployments view](https://github.com/K1taru/Raspy-Monitor/deployments) for its SHA and `production` status. The timer continues polling normally.

For manual updates as the host operator, pull the reviewed main commit with `git pull --ff-only`, obtain its build artifact, then run `bash .deploy/tools/deploy.sh --manual "$(git rev-parse HEAD)" /path/to/release.tgz`. This uses the same readiness and rollback checks.

Service output is in the user journal. The [CI/CD dashboard](CICD-DASHBOARD.md) shows recent events from `.deploy/logs/deploy.jsonl` alongside hosted build results, reported deployments, and live Pi status. Verify persistent journal storage for cross-boot logs. Each app continues to deploy without a Raspy Monitor instance.
