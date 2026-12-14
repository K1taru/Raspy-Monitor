# Raspy Monitor

**See how your Raspberry Pi is doing and manage its cooling from one dashboard.**

Raspy Monitor is a web app for Raspberry Pi owners who run websites, home servers, or personal projects. It shows current system health, recent trends, and active processes so you can investigate heat or slowdowns. Signed-in administrators can adjust fan and CPU settings. Rebooting the Pi requires the current password and a fresh authenticator code.

[Deploy on a Raspberry Pi](setup/SERVER.md) · [Set up locally](setup/SETUP.md) · [Security operations](setup/SECURITY.md)

## What you can do

- **Check system health.** View temperature, CPU activity, memory, storage, network totals, and uptime.
- **Review recent trends.** Compare temperature and resource usage over the last 1, 6, or 24 hours.
- **Find busy processes.** Search and sort running programs by CPU or memory use.
- **Control cooling and performance.** Administrators can set fan speed, edit the temperature curve, choose a CPU governor, or reboot the Pi when the optional hardware service is enabled.
- **Manage access.** An operator creates accounts. Every user enrolls an authenticator app. Changing a password or removing an authenticator requires the current password.

## Tech stack

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![React](https://img.shields.io/badge/React-149ECA?logo=react&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?logo=redis&logoColor=white)
![Cloudflare](https://img.shields.io/badge/Cloudflare-F38020?logo=cloudflare&logoColor=white)

| Part | Role | Technology |
| --- | --- | --- |
| Dashboard | Charts, process list, and controls | React, Vite, Recharts, Lucide |
| API | Authentication, metrics, and hardware requests | Python, Flask, Waitress, psutil |
| Data | Accounts, sessions, history, fan curves, and login limits | SQLite, Redis |
| Release | ARM64 build and Pi deployment | GitHub Actions, systemd, Cloudflare Tunnel |

## Getting started

The supported Pi installation uses a verified ARM64 build and a user-level systemd service. Start with the [server deployment guide](setup/SERVER.md). Before the first security release, follow the [security operations guide](setup/SECURITY.md) to prepare Redis, independent secrets, Cloudflare Tunnel, and account enrollment. For a development instance, use the [local setup guide](setup/SETUP.md). Hardware controls have their own [installation guide](setup/HARDWARE.md).

The old `setup/setup.sh` installer is retired. An existing Pi checks successful builds for the current `main` commit and deploys them through its pull timer. A passing pull request check alone does not deploy. Prepare the Pi's security configuration before merging a security release into `main`.

## Security and operation

Users sign in with a password and a time-based code from an authenticator app. The browser receives a short-lived, HttpOnly access cookie backed by a revocable server-side session. Redis limits login attempts by account and client IP. Fan and CPU governor changes require an active administrator session. Reboot also requires the current password and a fresh authenticator code. Password changes and authenticator removal require the current password and revoke existing sessions. The API checks request origin and CSRF tokens for writes, while production traffic enters through Cloudflare Tunnel and a local-only Waitress listener.

The [security guide](setup/SECURITY.md) covers first-time enrollment, recovery, key rotation, encrypted backups, and deployment cutover. The [OWASP ASVS 5.0.0 matrix](setup/ASVS-5.0.0.csv) records implemented controls, local evidence, open reviews, and host checks. It is a working verification record rather than a claim of Level 2 certification.

## How it works

Flask serves the built React dashboard and collects system metrics through `psutil` and Linux interfaces. The dashboard polls current readings, and a background collector saves history in SQLite. The optional [hardware service](setup/HARDWARE.md) handles fan, CPU governor, and reboot requests through a restricted local socket. Fan control needs compatible Raspberry Pi hardware and a PWM fan.

GitHub Actions builds and tests an ARM64 release. On the Pi, a user timer selects a successful first-attempt build for the current `main` commit, verifies the artifact, backs up data, activates the release, and checks readiness. A failed deployment triggers the documented rollback path. See the [server guide](setup/SERVER.md) for the exact conditions and recovery steps.

## Tests and project files

Contributors can start with the [repository guidance](AGENTS.md) to find the relevant feature guide and checks.

The release workflow runs Jest session tests, builds the frontend, installs hash-locked Python dependencies, runs backend and hardware tests, exercises OTP entry and session behavior in Chromium, checks an encrypted backup restore, and audits dependencies. Its entry point is [`scripts/pi-ci.sh`](scripts/pi-ci.sh). Local execution needs the tools listed in the [setup guide](setup/SETUP.md), plus Redis, age, and Playwright Chromium for the full workflow.

From the repository root, run `npm ci --prefix Frontend` and `npm test --prefix Frontend` for the Jest suite. To run the browser suite, build with `npm run build --prefix Frontend`, install Chromium with `Frontend/node_modules/.bin/playwright install chromium`, then run `bash setup/verify-browser.sh`. The script starts a disposable Redis instance and HTTPS app and expects the backend requirements in `.venv`. Set `RASPY_TEST_PYTHON` to use another prepared interpreter.

The main code is in [`Frontend/src`](Frontend/src), [`Backend/routes`](Backend/routes), and [`Backend/services`](Backend/services). Production settings are illustrated in [`.env.example`](.env.example). Keep actual secrets in the private environment file described in the [security guide](setup/SECURITY.md).

## License

[MIT](LICENSE)
