# Local verification

The three prompts rendered isolated Node.js, Python and Docker outputs. Seven automated checks passed with Python 3.12 and local Git worktrees. The suite uses mocked runner identity, network, Docker, package managers, systemctl and ntfy. Run it again with `python3 scripts/verify.py`.

| Check | Evidence |
|---|---|
| Workflows and permissions | Parsed YAML, checked action pins and job permissions, validated hosted/deploy separation, dependencies, exact event guards, queue configuration and the watchdog-only schedule |
| Node | Dry run, forbidden event/ref/actor/attempt, stale commits before and after staging, fetch retry, healthy deploy and manual rollback |
| Python | Dependency failure with no restart, previous-commit rollback and dependency reinstall, failed rollback with journal retained, next-run recovery |
| Docker | Hosted build retry/exhaustion, loopback Compose config, low disk abort, rootless daemon restart success/failure, pull retry/exhaustion, previous-digest rollback |
| Watchdog and housekeeping | Simulated offline runner, excessive queue time, API failure, public repo hosted-only output, and checkout-directory cleanup that preserves adjacent workspaces |
| Syntax and skill format | `bash -n` on generated scripts and inline workflow shell, `visudo -cf` on generated snippets, and the skill-creator validator |

The local suite does not contact GitHub, GHCR, the production runner or ntfy. Actionlint and ShellCheck were unavailable. Live activation still requires the manual access checklist, network checks from an external host, and a staging deployment.
