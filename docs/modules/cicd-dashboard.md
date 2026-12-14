# CI/CD dashboard

## Purpose and Scope

This module displays hosted build status, Pi deployment state, GitHub deployment reports, and recent Pi attempts for registered projects. Administrators can queue a release check where enabled.

## Key Files and Entry Points

- [CicdDashboard](../../Frontend/src/components/CicdDashboard.jsx) owns project selection, status panels, and the manual check action.
- [CI/CD routes](../../Backend/routes/cicd.py) expose `GET /cicd/status` and `POST /cicd/check`. Both accept the `project` query parameter.
- [Project discovery](../../Backend/services/cicd_projects.py) defines Raspy Monitor and validates project descriptors. The [monitor service](../../Backend/services/cicd.py) gathers GitHub and local Pi observations.

## Data and Control Flow

Status combines the selected project's cached GitHub observations with local release pointers, unit state, readiness, and deployment events. Keep hosted build results, the Pi's live release, and GitHub deployment reports distinct.

The check endpoint requires an administrator session and valid CSRF token. In production, with pull enabled for the registered project, it requests that systemd start the project's configured pull unit. A 202 confirms the check was queued. The pull service owns eligibility, verification, activation, and rollback.

## Rules and Constraints

Use the trusted project descriptor and server-side project registry for workflow and service selection. Preserve viewer access to status and the administrator boundary for the check. Handle stale and unavailable status explicitly and keep private credentials out of dashboard responses.

## Common Change Scenarios

- For a new status field, trace the source snapshot, route response, and relevant dashboard panel. Test stale and unavailable observations.
- For onboarding another project or changing which pull unit is queued, start with the [onboarding runbook](../../setup/CICD-DASHBOARD.md) and the registry tests.

## Testing and Verification

Use [dashboard tests](../../tests/test_cicd.py) for project discovery, status, and snapshots and [security tests](../../tests/test_security.py) for route authorization. Follow the [testing guide](../testing.md) and use the runbook for authorized host verification.

## Related Documentation

[Deployment](../deployment.md) covers the release pipeline and Pi activation. [Design](../../DESIGN.md) covers tab navigation and status feedback.
