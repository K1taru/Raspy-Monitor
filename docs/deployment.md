# Deployment

The public release path builds and tests on GitHub Actions. A user-level systemd timer on the Pi pulls a qualifying release. Follow the [server runbook](../setup/SERVER.md) for bootstrap, installation, and recovery commands.

## Release flow

1. [release.yml](../.github/workflows/release.yml) runs [pi-ci.sh](../scripts/pi-ci.sh) on an ARM64 runner. A successful push build can publish the frontend build, Python wheelhouse, and commit marker. Match the build's Python minor version to the Pi.
2. The installed [pull service](../scripts/pi-cicd/pull-service.py) selects an eligible first-attempt push build for the current public `main` commit and checks the artifact digest and commit marker. A passing PR run is useful verification and is ineligible for deployment.
3. The [deploy script](../scripts/pi-cicd/deploy.sh) rechecks the target, backs up data, activates the release, and checks service readiness. Follow the runbook to inspect the pull service and deployment event log and to recover with the [rollback tooling](../scripts/pi-cicd/rollback.sh).

The workflow also runs for Markdown-only changes. A qualifying push to `main` can trigger the normal Pi release process.

## Ownership and checks

- Keep repository deployment behavior in [scripts/pi-cicd](../scripts/pi-cicd/) and checked-in installation and service definitions in [setup/ci-cd](../setup/ci-cd/). The Pi runs an installed copy of the tools. Follow the runbook to reinstall it deliberately when those scripts change.
- Use the [bundled Pi CI/CD skill](../pi-cicd/SKILL.md) for reusable guidance and [public pull reference](../pi-cicd/references/public-pull.md). The optional private runner has its own [design reference](../pi-cicd/references/design.md).
- Check release selection, artifact handling, and failure outcomes with the [pull service tests](../tests/test_pull_service.py). Use the [testing guide](testing.md) for hosted checks and the [security runbook](../setup/SECURITY.md) for host preparation and backup rehearsal.
- For status reporting or the dashboard's manual check, use the [CI/CD dashboard module](modules/cicd-dashboard.md) and its [onboarding runbook](../setup/CICD-DASHBOARD.md).
