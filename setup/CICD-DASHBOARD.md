# CI/CD dashboard and project onboarding

Open **CI/CD** in Raspy Monitor. The dashboard shows three distinct views of production:

| View | Source | What to look for |
| --- | --- | --- |
| GitHub Actions | Current `main` SHA and `release.yml` push runs | A failed hosted test appears here even though the Pi never attempted a deployment. The first owner run is shown separately from recent runs. A passing run still needs a valid artifact. |
| Reported to GitHub | Recent production deployment records created by the Raspy Monitor puller | A successful report describes the result observed at deployment time. Reporting can lag the Pi or fail independently. |
| Live on the Pi | Running release, `.deploy/current`, last known good SHA, readiness, user units, and recent local events | Compare the three SHAs during a rollout. Check recent attempts and the pull service result when a rollout fails. |

The browser reads Raspy Monitor every 15 seconds while the tab is open. The backend retrieves public GitHub results in the background about every 10 minutes to stay within the unauthenticated API budget. It timestamps the most recent successful fetch and marks previously fetched data stale after a failed fetch. Restarting Raspy Monitor clears this in-memory cache. The dashboard does not use the puller's GitHub token or expose journal contents.

Administrators can select **Check for release** and confirm with their current password and a fresh authenticator code. This queues the existing `raspy-monitor-pull.service` on the Pi. The pull service still decides whether the current commit and artifact qualify. If it installs a release, Raspy Monitor may briefly disconnect while it restarts. Watch the Pi panel and event history for the result. The timer still runs on its own schedule.

Once this release is installed, verify all three views against the [GitHub Actions workflow](https://github.com/K1taru/Raspy-Monitor/actions/workflows/release.yml), [GitHub Deployments](https://github.com/K1taru/Raspy-Monitor/deployments), and the Pi's `systemctl --user` status and `/ready` probe. For the manual check, first test on staging or on an authorized healthy baseline with no pending release. Confirm a viewer can read the dashboard and only an administrator who completes step-up can queue the check. See [server operations](SERVER.md) for logs, artifact verification, and recovery.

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
4. Add the second project through a server-side registry after verifying its layout. Give each project a fixed repository, workflow, local state adapter, and optional pull action. Add a project picker once both adapters are working. Keep paths, probes, and unit names in trusted configuration and reject browser-supplied commands or paths. Review the GitHub request budget when adding projects.
5. Add external health checks and deduplicated alerts if you need notifications when Raspy Monitor or the Pi goes offline. Keep alerts and each project's deploy schedule independent of the dashboard. Consider additional admin actions only after their authorization, audit, and recovery behavior are tested.

Raspy Monitor is the first connected project. The registry, picker, and alerting are follow-up work once a second repository and its deployment details are available. See GitHub's [workflow runs](https://docs.github.com/en/rest/actions/workflow-runs), [deployment statuses](https://docs.github.com/en/rest/deployments/statuses), and [API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api).
