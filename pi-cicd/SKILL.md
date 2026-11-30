---
name: pi-cicd
description: Generate, review, and maintain secure CI/CD and GitHub Actions deploy pipelines for K1taru's Raspberry Pi 5 (raspy) or other Linux servers. Use for a deploy-only self-hosted runner, GHCR, Node.js, Python, systemd, Docker Compose, ntfy monitoring, health checks, or automatic rollback.
---

# Pi CI/CD

Inspect the project's remote, manifests, lockfiles, runtime configuration, tests and existing workflows. Infer Node.js, Python or Docker (prefer Docker if it is the production packaging). Ask only for unresolved project type, exact service, safe localhost health endpoint/port, server repo path, or private status. Infer test/build commands and runtime from the project. Never invent a test or a health check. Confirm before assuming an additional runner or host.

Default to K1taru, raspy, ARM64 Linux, non-root k1taru, rootless Docker, clones under /home/k1taru/srv/source preserving GitHub capitalization, app config/data/releases/tools/logs under the clone’s private .deploy directory, and backups under /home/k1taru/srv/backups. Use the existing app schedule for cron apps and a safe local command or freshness check. Keep deployment event driven.

Read [design.md](references/design.md) for authorization, permissions, runtime and redundancy decisions. Run `python3 scripts/render.py --help` to generate project files, the private shared ci-templates repository, host scripts and user systemd setup, and the hosted watchdog. PyYAML is required for rendering and the test suite only. Supply the actual published, reviewed shared workflow commit. The default UNPUBLISHED marker disables the caller until replaced. Never guess a pin. Review generated scripts against the repository's conventions. The Node and Python examples assume a locked dependency install. Native Node dependencies or Python dependencies that require compilation on ARM64 need hosted packaging, typically Docker.

Run `python3 scripts/bootstrap.py --help` for standalone native-app bootstrap from a verified artifact. It runs without Codex or Raspy Monitor.

For a verified public Pi pull pipeline, use the [Raspy Monitor enrollment contract](https://github.com/K1taru/Raspy-Monitor/blob/main/setup/CICD-DASHBOARD.md#enrollment-contract-v1) when preparing its project-specific units and monitoring descriptor. Install the descriptor on the Pi only after verifying the deployment layout and readiness probe.

Apply [operations.md](references/operations.md) for the manual settings checklist, bootstrap, rollback, and network/runner checks. Block activation unless the runner is isolated from untrusted workflows. Never register a runner, deploy, publish, change a firewall, or modify GitHub settings when the request is only to generate files. For maintenance, preserve host settings, review the diff, verify changes locally and update the shared commit pin after publication.

Run `python3 scripts/verify.py` for the three [forward-test prompts](tests/prompts.md). Also run actionlint and shellcheck when available. Use local simulation and a dry run first. Say which live checks still need an authorized staging deployment. Package with `python3 scripts/package.py <output.zip>`. Keep responses concise and use tables for comparisons.
