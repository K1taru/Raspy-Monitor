# Architecture

Raspy Monitor collects metrics on the Raspberry Pi and exposes them through a signed-in web dashboard. Production serves the application and its API from the same origin.

## Request and data flow

| Boundary | Implementation |
| --- | --- |
| Web interface | [App.jsx](../Frontend/src/App.jsx) routes between login and the dashboard. [api.js](../Frontend/src/api.js) coordinates session refresh and protected writes. |
| HTTP | Cloudflare Tunnel forwards production requests to loopback Waitress. [app.py](../Backend/app.py) configures Flask and registers blueprints. [dist.py](../Backend/routes/dist.py) serves the built SPA and exposes health, readiness, and authenticated capabilities. Local Vite uses the [dev proxy](../Frontend/vite.config.js). |
| Security | [HTTP security](../Backend/core/security.py) enforces request protections. The [authentication module](modules/authentication.md) describes session, role, and confirmation rules. |
| Persistence | [SQLite](../Backend/database/db.py) stores accounts, session records, metrics history, and fan curves. [Security migrations](../Backend/database/security_schema.py) manage authentication tables. Redis supports production request limits and login throttling. |
| Host access | Metrics use psutil and Linux interfaces. Optional privileged hardware requests go to a local Unix socket. Camera capture uses a subprocess under the application service. |

## Background work and readiness

The app factory starts the metrics collector and GitHub monitor when background work is enabled. It starts the fan controller only when hardware controls are enabled. The collectors write historical metrics or maintain status snapshots independently of dashboard polling. The [deployment tools](deployment.md) run separately under systemd.

Use `/health` for liveness and `/ready` for readiness. Readiness checks the frontend build and required stores. Keep configuration changes aligned with [.env.example](../.env.example), the [local setup guide](../setup/SETUP.md), and the [security runbook](../setup/SECURITY.md).
