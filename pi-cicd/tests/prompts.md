# Forward tests

1. Use pi-cicd to generate CI/CD for private K1taru/notes-api. Node 22, npm lockfile, npm test and npm run build to dist, systemd notes-api.service, http://127.0.0.1:3000/health, default server clone path. Generate without publishing and test deployment gating, stale commits and rollback.
2. Use pi-cicd for private K1taru/sensor-api on raspy. Python 3.12, hash-locked dev/runtime requirements, pytest and pure Python wheel, sensor-api.service, http://127.0.0.1:8000/health. Generate without live changes. Test failed dependency install and unhealthy deploy with successful and failed rollback.
3. Use pi-cicd for private K1taru/status-web. Dockerfile has a runnable ARM64 test stage. App serves port 8080 and /health. Rootless Compose on raspy and GHCR. Generate without live changes. Test build gating, loopback network, low disk, daemon restart, pull retries and digest rollback.

Use separate local fixture directories. Capture YAML, host scripts and results. Never use real credentials, dispatch workflows, or touch the real runner for these tests.
