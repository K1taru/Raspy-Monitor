# Raspy Monitor contributor guidance

Raspy Monitor is a Raspberry Pi dashboard for current system health, historical trends, and active processes. Administrators can manage cooling and CPU settings, request a reboot, preview the server camera, and queue a release check where enabled.

## Repository map

| Area | What it contains |
| --- | --- |
| [Frontend](Frontend/) | React and Vite app with Recharts, Lucide icons, and Jest and Playwright tests |
| [Backend](Backend/) | Flask API served by Waitress, psutil collectors, SQLite storage, Redis-backed rate limits, and the optional hardware broker |
| [Tests](tests/) | Python regression tests for authentication, camera, hardware authorization, dashboard status, and release selection |
| [Setup](setup/) and [scripts](scripts/) | Local setup, operator runbooks, test fixtures, and release tooling |
| [Pi CI/CD skill](pi-cicd/SKILL.md) | Reusable Pi CI/CD guidance and assets |

## Choose context by task

Read the relevant module before editing its implementation. Follow related guides when a change crosses a boundary. Read the design guide before substantial UI or interaction changes. Create or update the design guide at `docs/DESIGN.md`.

| Task | Read |
| --- | --- |
| Login, OTP, sessions, or permission checks | [Authentication](docs/modules/authentication.md) |
| Metrics, charts, or the process list | [Monitoring](docs/modules/monitoring.md) |
| Fan, curve, governor, or reboot | [Hardware controls](docs/modules/hardware-controls.md) |
| Camera streaming or preview cleanup | [Camera](docs/modules/camera.md) |
| Camera authorization | [Camera](docs/modules/camera.md) and [Authentication](docs/modules/authentication.md) |
| CI/CD dashboard, projects, or release status | [CI/CD dashboard](docs/modules/cicd-dashboard.md) |
| UI, accessibility, animation, or transitions | [Design](docs/DESIGN.md) and the affected module |
| Shared infrastructure or data flow | [Architecture](docs/architecture.md) and affected modules |
| Release or rollback behavior | [Deployment](docs/deployment.md) and [Testing](docs/testing.md) |
| Setup or verification commands | [Local setup](setup/SETUP.md) and [Testing](docs/testing.md) |

## Work and verify

- Search within the relevant directories first. Use the guides to find the route, component, service, or test that owns the behavior.
- Follow existing session, authorization, and CSRF boundaries when changing API calls. Keep local secrets, private environment values, and machine-specific agent preferences out of shared files.
- Use the [testing guide](docs/testing.md) to select checks for the affected code. Follow the [setup runbooks](setup/) for operator procedures.
- Update the affected guides alongside changes to behavior, architecture, interfaces, design conventions, or verification. For a distinct new feature, add a module under `docs/modules/` and link it in the table above.
- Keep each responsibility in one primary guide and link to it elsewhere. Check claims and commands against source and tests, review relative links for spelling and case, and run `git diff --check`.
