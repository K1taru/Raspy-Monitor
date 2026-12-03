# Public repository: Pi pull deployment

Use this path when K1taru keeps the project repository public and wants tests/builds on GitHub-hosted runners, with no private control repository and no public-repository self-hosted runner. A per-project `systemd --user` timer on the Pi checks for a release every few minutes. The delay is the tradeoff for requiring outbound HTTPS only. Do not call this an event-driven deploy.

## Project-specific inputs

Identify the exact GitHub owner and case-sensitive repo name, protected main branch, workflow file and hosted status check, artifact or image name, runtime and architecture, lockfile and real test/build commands, production service or cron schedule, localhost probe, persistent data path, and backup location. Check the Pi's Python minor version for native Python wheels. Do not copy Raspy Monitor's values, `/ready`, port 8001, wheelhouse, or service name to another project without evidence. Native Node dependencies and Python packages needing ARM64 compilation must be packaged on hosted ARM64 or through an ARM64 container image, not built during deployment on the Pi.

## Hosted build and pull authorization

Run PR checks on hosted runners without deployment credentials. On an owner push to `main`, package only after all required checks pass; publish an immutable artifact whose name includes the commit SHA and run attempt. For Docker, publish an immutable digest after hosted ARM64 tests. Keep GitHub workflow permissions minimal and separate any publication permission from test execution.

The Pi holds a fine-grained token scoped to that public project with Actions **read** when GitHub's artifact API requires authentication. For GitHub Deployments reporting, add **Deployments: write**; no Contents write is needed. Keep the token in a private file owned by `k1taru`, mode `0600`, outside release worktrees; never pass it to the app, commit it, or print it. For GHCR, use only the package-read access actually required. The token is not a deploy command or code-write credential. Rotate it before expiry.

Each poll must obtain the current remote `main` SHA, then require a completed **successful** push run for that exact SHA, the expected workflow, repository, owner actor, and first run attempt. Ignore failed tests, PR runs, reruns, stale commits, missing or expired artifacts, and unexpected names. Match the artifact's run ID and SHA, verify GitHub's artifact digest after download, and verify the embedded SHA or image digest before use. Do not forward the Actions token to an artifact redirect host. Recheck remote `main` before activation. An API error, token expiry, hash mismatch, or network failure leaves the known-good release running and records a visible error.

## GitHub-visible deployment results

When the user wants to see production status on GitHub, create a deployment for the verified commit SHA in the production environment after the exact successful hosted run is selected. Set `auto_merge: false` and `required_contexts: []` only because the puller has already enforced its own hosted-run gate. Post `in_progress` before applying the release. Post `success` only after the Pi records the target as known-good and the localhost probe passes; post `failure` after a healthy rollback; use `error` for uncertain or unhealthy state. A failed hosted build has no Pi attempt and stays visible in Actions. Reconcile a missing final status on a later poll when the target is confirmed healthy; do not let a GitHub reporting error masquerade as a successful application deployment. Keep the token off artifact redirects and out of logs.

Use the [Deployments API](https://docs.github.com/en/rest/deployments/deployments) and [deployment status API](https://docs.github.com/en/rest/deployments/statuses). Link the repository's Deployments view in operator instructions.

## Cross-project dashboard and alerts

When building a central dashboard, use the GitHub Actions API for hosted build results and the Deployments API for reported production deployment history. For what is actually running now, read each Pi project's known-good SHA, current release pointer, service state, and local readiness probe. Use deployment event logs and the user journal for the timeline and error details. A deployment status is a reported observation, not proof that the service or Pi is still reachable; a local event file also misses hosted failures and may rotate. Cache GitHub results in a background collector rather than fetching them for every page view, and never send a Pi-held write token to the browser.

Alert on state changes with deduplication. Run health checks and alert delivery outside the monitored application so its crash can be reported; detecting an offline Pi needs a checker outside that Pi. For dashboard controls, expose only reviewed actions through authenticated, authorized server-side endpoints with an audit record. Do not turn log entries or arbitrary shell commands into control requests.

## Pi deployment and units

Install reviewed pull and deployment scripts under `<clone>/.deploy/tools`, separate from the fetched application release. Use an exact commit worktree or immutable image, a local lock, preflight disk checks, an atomic current pointer or equivalent, a project-appropriate snapshot of mutable state before activation, and a bounded localhost health check. Record success only after health passes. On activation failure, restore and verify the previous release; preserve pending state if rollback fails. Binary rollback cannot reverse an incompatible schema migration. Keep app config and data outside release directories. An on-Pi snapshot supports rollback but cannot recover from loss of the Pi; the user currently accepts that limit for these personal projects and has deferred off-Pi encrypted backup storage. Do not require an off-Pi recovery key for routine deployment. No sudo from the pull service, inbound deploy listener, or SSH from GitHub Actions.

With the current per-project layout, a native app normally has **two `.service` files** (the app and a one-shot pull service) plus **one `.timer`**. A cron app keeps its existing schedule and adds the pull service/timer. Docker Compose app units depend on its existing setup; add the pull service/timer without inventing an app service. Use unique unit names and paths for every project. Enable lingering once for `k1taru`, not once per project. A shared poller is optional future work, not part of this design.

## Verification and activation

First obtain a hosted artifact for the exact initial SHA and bootstrap a genuinely healthy baseline. Confirm the installed scripts, token file permissions, origin URL, user unit, persistent paths, disk space, and local readiness. Run the puller in inspection mode and a deployment dry run before enabling its timer. Exercise a deliberately failing PR check and confirm no Pi release changes. Exercise artifact mismatch, stale-main, unhealthy activation, successful rollback, and rollback failure with isolated fixtures. Then use an authorized staging push; verify the final SHA, health, previous release, journal, and timer logs. If the first hosted run expires or fails, require a new commit rather than treating a rerun as first-attempt authorization.

GitHub references: [self-hosted runner risk](https://docs.github.com/en/actions/reference/security/secure-use), [workflow run API](https://docs.github.com/en/rest/actions/workflow-runs), [artifact API](https://docs.github.com/en/rest/actions/artifacts).
