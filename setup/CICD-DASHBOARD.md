# CI/CD dashboard and project onboarding

Open **CI/CD** and choose a project. Raspy Monitor is included by default. Installed projects under the same `~/srv/source` directory appear once their operator enrolls them. The dashboard shows three distinct views of production:

| View | Source | What to look for |
| --- | --- | --- |
| GitHub Actions | Current `main` SHA and the project's workflow push runs | A failed hosted test appears here even though the Pi never attempted a deployment. The first owner run is shown separately from recent runs. A passing run still needs a valid artifact. |
| Reported to GitHub | Recent production deployment records created by the selected project's puller | A successful report describes the result observed at deployment time. Reporting can lag the Pi or fail independently. |
| Live on the Pi | `.deploy/current`, last known good SHA, optional readiness probe, user units, and recent local events | The selected release is a pointer. Raspy Monitor can also show the revision of its own running process. |

The browser checks the selected project every 15 seconds while the tab is open. The background collector rotates through projects, spending one regular GitHub refresh slot per project about every 10 minutes. For example, each of three projects refreshes about every 30 minutes. Selecting a project with no cached GitHub result queues its first check after any fetch already in progress; up to two such extra checks are allowed per hour. Further first checks use the regular rotation. This keeps the request budget shared. The dashboard shows the last successful fetch time and marks cached data stale if the next fetch fails. Restarting Raspy Monitor clears the in-memory cache. The collector reads public GitHub data and requires no deployment credential.

Administrators can select **Check for release** without re-entering their password or authenticator code. The request still requires an active administrator session and a valid CSRF token. This queues the selected project's existing pull service when the operator has enabled that control. The pull service still decides whether the current commit and artifact qualify. Watch the Pi panel and event history for the result. Each timer runs on its own schedule.

Once this release is installed, verify all three views against the [GitHub Actions workflow](https://github.com/K1taru/Raspy-Monitor/actions/workflows/release.yml), [GitHub Deployments](https://github.com/K1taru/Raspy-Monitor/deployments), and the Pi's `systemctl --user` status and `/ready` probe. For the manual check, first test on staging or on an authorized healthy baseline with no pending release. Confirm a viewer can read the dashboard and only a signed-in administrator with a valid CSRF token can queue the check. See [server operations](SERVER.md) for logs, artifact verification, and recovery.

## Add another public project

Start with one project. Gather these details from its repository and actual runtime before wiring it into the dashboard.

| Record | What to verify |
| --- | --- |
| GitHub | Exact repository, protected deploy branch, workflow and required check, allowed publisher, artifact identity, and the production environment name. |
| Runtime | Production entry point, architecture, dependency locks, native runtime version, and actual tests. |
| Pi | Clone under `/home/k1taru/srv/source/<exact GitHub name>`, installed pull tool, unique user service and timer, and project-specific readiness check. |
| Recovery | Persistent data and backup locations, last known good release, compatibility rules, and a rehearsed rollback. |

1. Add GitHub-hosted checks and package verified ARM64 artifacts for the project. Use the project's real build and tests. For a container, publish an immutable image digest. For a cron app, keep its existing schedule and define a safe probe for its actual behavior.
2. Adapt and verify a project-specific puller. Keep its tools outside release worktrees, require an eligible run for the exact remote commit, verify artifact identity and digest, and recheck the branch before activation. Give the puller its own scoped credential and retain a verified rollback target. Public projects stay on hosted runners.
3. Rehearse a failed CI run, invalid artifact, stale head, failed readiness, and rollback with isolated fixtures. Confirm the installed units and baseline with a dry run, then use an authorized staging deployment before enabling the project's timer.
4. Enroll the installed project using the contract below. Verify its workflow link, selected and known-good SHAs, timer, and readiness on the CI/CD tab. Enable the manual check only after reviewing the unit and confirming the puller behaves correctly in staging.

### Enrollment contract v1

For a public `K1taru/<RepoName>` repository, place the verified clone directly under `~/srv/source/<RepoName>` with its exact GitHub capitalization. Supported names contain letters, digits, hyphens, and underscores and start with a letter or digit. Let `<slug>` be that name in lowercase.

- The deployment uses owner pushes to `main`, a GitHub-hosted workflow, and the normal verified pull process. The Pi uses `<slug>-pull.service` and `<slug>-pull.timer`. The app unit, if present and shown in the dashboard, is `<slug>.service`. Keep those names unique across projects.
- If the puller reports GitHub Deployments, use environment `production` and a payload with `"source": "<slug>-pull"`. Local deployers use the normal `.deploy/current`, `.deploy/releases/<sha>`, `.deploy/last-good.json`, `.deploy/pending.json`, and `.deploy/logs/deploy.jsonl` layout.
- After verifying the pipeline, create `~/srv/source/<RepoName>/.deploy/config/monitor.json` on the Pi as the deploy user (mode `0600`). Keep it outside fetched releases, along with the installed pull tools. The file and its parent directories must be owned by the deploy user and protected from group or world writes. Symlinks and ambiguous unit names are rejected. A regular clone without this file is ignored.

The minimal descriptor is:

```json
{"version": 1}
```

Optional fields:

| Field | Meaning |
| --- | --- |
| `workflow` | Verified workflow filename under `.github/workflows/`. Defaults to `release.yml`. |
| `app_service` | Set to `true` only when the installed app uses `<slug>.service`. Defaults to `false`. |
| `allow_pull` | Set to `true` to allow an administrator to queue the verified `<slug>-pull.service` using their active session and CSRF token. Defaults to `false`. |
| `readiness` | Optional `{"port": <verified port>, "path": "<verified path>"}` for a side-effect-free HTTP GET on `127.0.0.1`. A 2xx response passes. Omit it for projects whose health check is a local command or freshness check. |

The project appears on the next dashboard poll. Remove the descriptor to withdraw it from the dashboard. Its scheduled deployments are managed by its own timer. For alerts that work when Raspy Monitor or the Pi is offline, use an independent checker.
