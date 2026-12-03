# Private repository runner operations

This reference documents the existing private-repository self-hosted runner setup. For K1taru’s public repositories, use [public-pull.md](public-pull.md) instead.


## GitHub settings

- [ ] Use a private repo. Audit all workflow authors and repo write access. Only activate the runner in a trusted repo or through a runner group restricted to trusted workflow refs and selected repositories. Fork approval is not runner isolation.
- [ ] Protect main with required pull requests and actual hosted test status checks. Disable force pushes/deletions. Limit push/merge access to K1taru and minimize bypasses. Check feature access for the repo's plan. Solo maintenance does not require a second-person review if no second reviewer exists.
- [ ] Require fork PR workflow approval for **all outside collaborators**. Inspect workflow changes and do not approve untrusted code to execute on the Pi.
- [ ] Enable GitHub 2FA. The actor check is defense in depth. Keep branch protection enabled.
- [ ] Configure production to allow main only. Keep approval rules compatible with unattended deployment. Set read-only default workflow permissions.
- [ ] Create private K1taru/ci-templates, review its generated files and allow private project repos to call them. Replace UNPUBLISHED with a verified full publish commit, then rename ci.yml.pending to ci.yml. Keep actions version pinned. Verify called workflows actually resolve before activation.
- [ ] Set PI_NODE_VERSION or PI_PYTHON_VERSION when needed. Match the server. For non-default hardware set PI_RUNNER_LABEL, PI_RUNNER_ARCH and PI_PLATFORM. Use a runner scope and label that only routes to intended production hosts.
- [ ] Set NTFY_URL and NTFY_TOKEN as GitHub Actions secrets in private callers and ci-templates. Use an HTTPS ACL-protected topic and narrow publish-only credential. Never put tokens in Git, shell history or logs. For GHCR, allow package read access for the caller repo; package write is used only by its build.
- [ ] In ci-templates, set WATCHDOG_TOKEN to a fine-grained credential scoped to monitored projects with Actions read, Contents read and Administration read for listing repository runners. For a selected org runner group, use the applicable organization read permission too. Set WATCHDOG_TARGETS as a JSON variable, for example `[{"repo":"K1taru/status-web","label":"raspy","queue_minutes":15}]`. For org scope also specify runner_org and numeric runner_group_id. Rotate the credential before expiry. Enable the watchdog on the default branch and check its last successful run.
- [ ] No deployment schedules or external dispatch hooks. The only schedule checks runner health, queued jobs and recent failures. Allow for delays, repeated alerts and GitHub's 24-hour queue expiry.

## On the server

1. Install the official Linux ARM64 runner as k1taru in /home/k1taru/actions-runner. Verify the supplied checksum and register with the GitHub-provided short-lived token and raspy label. Keep default auto-updates enabled by omitting --disableupdate. Install the generated runner.service as /etc/systemd/system/pi-actions-runner.service (root-owned 0644) or apply its settings to the official svc.sh service. Enable only one service per runner. Verify network-online.target waits for the appropriate network manager.
2. Install the executable job-completed.sh alongside runsvc.sh. Set ACTIONS_RUNNER_HOOK_JOB_COMPLETED=/home/k1taru/actions-runner/job-completed.sh in the runner's .env and restart it. The hook cleans only the finished job's own workspace inside _work. The workflow separately deletes its artifact/registry temp directories. Inspect leftovers after a hard shutdown while the runner is stopped. Keep data, backups and rollback releases outside _work.
3. For Docker use rootless Docker and Compose as k1taru. Enable lingering with `sudo loginctl enable-linger k1taru`, then `systemctl --user enable --now docker` as k1taru. Confirm the socket is /run/user/<uid>/docker.sock. The workflow does not join a rootful docker group or grant sudo for Docker. Keep app image and sidecars immutable by digest. Bind published ports to 127.0.0.1, since Docker port publishing can bypass ufw. Use Cloudflare Tunnel for all public ingress. No port forwarding, inbound deployment listener, or SSH from Actions.
4. Use a credential-free HTTPS clone origin of https://github.com/K1taru/<project>.git. Set up the data/backup/release directories and install reviewed project/scripts/pi-cicd files under /home/k1taru/srv/source/<GitHubRepo>/.deploy/tools. Keep k1taru as the non-root deployment user and install a supported Python 3.12+ for host helpers and safe extraction. The app service must run as k1taru and point its WorkingDirectory and executable to <repo>/.deploy/current. For an existing cron, use that symlink and a trusted local health-check executable where needed. Keep app env files and data outside releases.
5. Enable lingering for the app user once. For native apps run scripts/bootstrap.py from the standalone package inside the clone. It installs a user unit and its link in ~/srv/systemd. Deploy and rollback use systemctl --user.
6. Seed the baseline from an independently verified running release. In the same layout create a detached Git worktree for the actual healthy SHA at <repo>/.deploy/releases/<sha>. Install the matching hosted artifacts/dependencies or retain the digest-pinned Compose images. As k1taru, load the installed common.sh, use switch_release with that SHA, restart_release with that SHA and digest (empty digest for Node/Python), and verify health. Only then call `write_state "$GOOD" "<sha>" "<digest-or-empty>"`. For Docker use retain_images with the same arguments. Run live changes only with deployment authorization. A new service with no healthy version needs a reviewed first install. Back up persistent data before migrating it.

## Verify before activation

On the server:

```bash
ss -tlnp
sudo ufw status verbose
systemctl status pi-actions-runner.service --no-pager
systemctl show pi-actions-runner.service -p User -p Restart -p After -p ActiveState
journalctl -u pi-actions-runner.service -n 40 --no-pager
systemctl --user status docker --no-pager
docker info
sudo visudo -c
sudo -l -U k1taru
```

Check IPv4 and IPv6 listeners and use an authorized external machine to scan the owned origin addresses, not the Cloudflare hostname. Inspect router rules and port forwards separately. On hosts with public IPv6, scan it too.

```bash
nmap -Pn -sT -p- <owned-origin-ipv4>
nmap -6 -Pn -sT -p- <owned-origin-ipv6>
```

TCP scans cannot establish UDP exposure or distinguish all CGNAT/filtering cases. Check `ss -ulnp` and review applicable UDP firewall rules. Inspect effective Compose ports with `docker compose config` and compare public endpoint behavior with the Cloudflare Tunnel configuration. Keep an independent local management path before changing existing SSH or firewall settings.

Confirm GitHub marks the runner online. From the host, run the installed local dry run as k1taru with the actual baseline SHA:

```bash
GITHUB_EVENT_NAME=push GITHUB_REF=refs/heads/main GITHUB_ACTOR=K1taru \
TARGET_SHA=<known-good-sha> \
bash /home/k1taru/srv/source/<GitHubRepo>/.deploy/tools/deploy.sh --dry-run
```

Dry run checks the account, baseline, disk, effective Docker config and localhost health. It does not fetch or restart anything, and only updates the lock if needed. Exercise a staging push, a failed test, an unhealthy release and a failed rollback on disposable staging state. Confirm the health result, state file, previous release and ntfy fields (repo, SHA, stage, outcome). Watchdog and GitHub failure notices cover runner loss or other cases where rollback status is unknown. If ntfy is down, inspect the failing Actions run for delivery errors.

For incident recovery, inspect pending.json and last-good.json. An authorized operator can run installed rollback.sh with ntfy credentials supplied from a secure environment. Verify application health and preserve logs. Never edit state to claim a successful rollback that hasn't been verified.

Sources: [runner service setup](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-application), [runner hooks](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/run-scripts), [runner API permissions](https://docs.github.com/en/rest/actions/self-hosted-runners), [rootless Docker](https://docs.docker.com/engine/security/rootless/tips/), [ntfy auth](https://docs.ntfy.sh/publish/).
