# Private repository runner design

This reference documents the existing private-repository self-hosted runner path. For K1taru’s public repositories, use [public-pull.md](public-pull.md) instead.


| Project | Hosted test/build | On the server | Rollback |
|---|---|---|---|
| Node.js | Locked install, real tests, build and archive configured outputs | Exact commit worktree, unpack tested build, install production dependencies without lifecycle scripts | Previous commit and build, reinstall dependencies, switch back, restart and probe |
| Python | Hash-locked dev dependencies, tests, build wheel | Exact commit, verified artifact, venv and hash-locked binary runtime dependencies | Previous commit and wheel, reinstall dependencies, switch back, restart and probe |
| Docker | ARM64 test stage, then ARM64 build and push to GHCR | Pull exact digest into rootless Docker, run its reviewed Compose configuration | Restore previous Compose file and locally retained digests, then probe |
| Existing cron app | Use the relevant Node/Python path | Keep the existing application schedule, switch release and run a safe local probe | Restore prior release and verify the probe |

Adjust examples to existing package managers, test/build commands and locks. Python expects a compatible, architecture-independent project wheel and an ARM64 runtime wheel set. If a dependency needs compilation or a lifecycle script, package it on hosted runners, for example using the Docker path. Set PI_BUILD_PATHS to actual Node build outputs (e.g. dist) where required. Missing tests or build outputs must fail. Never build on the Pi. Configure systemd units or cron commands to use the .deploy/current symlink. Run cron work with a lock and use a bounded smoke test or freshness check. Do not execute a destructive batch as a probe.

## Trust and permission boundaries

- Every self-hosted job requires a push to refs/heads/main by K1taru. Also require private visibility, K1taru ownership and run attempt 1. A GitHub rerun retains the original push event and actor, so it cannot deploy. The installed script independently checks event/ref/actor/attempt. No schedules or polling trigger deploys. The runner's outbound long-poll and bounded retry/probe loops are permitted.
- Only the deploy job uses self-hosted Linux/ARM64 with the raspy label. Tests/builds/alerts/watchdog use ubuntu-latest. No PR checkout runs on the Pi. An actor condition constrains that job. Labels and a private repo cannot constrain arbitrary workflow files. For a personal repository, K1taru must be the only trusted author of executable workflows. Do not approve execution of untrusted PR workflow changes. If untrusted contributors must be supported, use an org runner group limited to approved repositories and exact trusted reusable workflows at protected refs, where supported. Otherwise use hosted CI only. See [GitHub runner security](https://docs.github.com/en/actions/reference/security/secure-use) and [runner group access](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access).
- A repo-scoped runner registration covers one repository. For many personal repos and one runner, an organizational design and owner changes need an explicit decision. Separate repository registrations on one Pi also work but increase the runner count. Do not assume an organization or extra runners. Keep K1taru as the actor even if adapting the owner namespace.
- Workflow and normal job permissions start at contents: read. Docker deploy adds packages: read and only the hosted publishing call/job receives packages: write. A called workflow cannot elevate caller permissions, so Docker's caller is longer than the roughly ten-line Node/Python callers. See [reusable workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows). Pass named secrets only. Never set secrets in the application test/build environment. Keep the monitor token in ci-templates alone.
- Use HTTPS outbound only for Actions, commit/artifact fetch, GHCR, package retrieval, and ntfy. No SSH from Actions, inbound deployment listener, webhook or forwarding. Bind app ports to 127.0.0.1. Expose public services via Cloudflare Tunnel only.
- Rootless Docker runs as k1taru and can be restarted with systemctl --user. Do not grant Docker sudo or add k1taru to the rootful docker group. Run the application as a non-root user. Restart native apps with systemctl --user and omit sudo rules. Ensure the unit cannot use mutable files as root; review existing ExecStartPre/ExecStop, hooks, and privileged systemd features. Any general administrator sudo privileges held by k1taru change the runner's effective trust boundary.

## State, failure and recovery

The clone stays under /home/k1taru/srv/source/<GitHubRepo>. Detached worktrees live under <repo>/.deploy/releases. Install deployment scripts separately under <repo>/.deploy/tools. The repository's application commit cannot swap out the installed script during deploy. Keep app data and configuration outside release directories. Back up before schema changes to /home/k1taru/srv/backups/<project>. Binary rollback cannot undo an incompatible schema migration.

Use needs to deploy as soon as required hosted jobs pass. A per-repository GitHub concurrency group keeps one deploy running, with cancel-in-progress disabled and queue: max. Up to 100 deploys can wait, so an older build finishing late cannot replace a newer pending deploy. The queue follows readiness rather than push order. Excess jobs can still be canceled. A local lock guards the release state. Compare the tested SHA to remote main before staging and immediately before activation; skip stale jobs. A push arriving after the last check can still let the older job finish. Its successful newer run can follow. If the newest push fails tests, keep the last healthy deployment. See [GitHub concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).

After preparation, atomically journal the previous known-good version. Switch release, restart, then require localhost health to succeed before recording last-good.json. Health or activation failure restores the journaled SHA/digest and verifies again. Keep previous.json and retain its release and Docker images. A failed dependency reinstall can use retained valid dependencies, and a failed rollback preserves the journal. A hard kill/power loss can interrupt the final notification or rollback. The next eligible push recovers the journal. The watchdog reports runner outages, long queues and uncertain results while the Pi is unreachable. A fresh deploy requires a real healthy baseline or an explicitly reviewed initial install.

| Situation | Expected effect |
|---|---|
| Tests fail | Jobs downstream skip; nothing touches the Pi |
| Build or fetch/pull fails | Retry with backoff; retain deployed release; notify |
| App fails health check | Restore previous release and recheck; alert with rollback outcome |
| Disk space too low | Where applicable prune only unused aged Docker image/cache data, then abort if still low |
| Rootless Docker daemon down | Restart the user service, retry and alert on failure |
| Runner offline or crashed | GitHub queues, systemd restarts when possible, hosted watchdog alerts |
| Two eligible pushes | Serialize, skip stale queued SHAs and activate the latest passing main head |
| Runner dies mid-deploy | Hosted alert shows unknown result; next eligible job recovers the journal |
| ntfy down | Bounded retries, error in GitHub, no claim of delivery |

The watchdog reads GitHub APIs from a hosted runner. It never dispatches, reruns or initiates deploys. Fork PRs ordinarily have no access to repository secrets, so the hosted watchdog covers their failures on its next schedule. GitHub can delay schedules and can expire self-hosted jobs after 24 hours. Reconnect within the queue lifetime, or use a fresh authorized push. See [self-hosted runner routing](https://docs.github.com/en/actions/reference/runners/self-hosted-runners).

## Opt-in redundancy

Ask before adding a second runner. Give it a unique runner name, directory, service and _work, with the same label and scope where appropriate. GitHub can assign the job to either runner and preserves the same per-project concurrency group. Two processes on one Pi share the project lock and state, and improve process availability only. A second host also needs the same deploy layout and credentials, its own healthy state, explicit data replication and traffic failover decisions. A same-label runner runs on whichever machine takes the job. It does not deploy to both hosts or update raspy remotely. For an unrelated other server use a distinct runner label, set PI_RUNNER_ARCH and PI_PLATFORM together, and verify the layout.
