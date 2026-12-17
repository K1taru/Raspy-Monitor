# Testing

Run commands from the repository root. Start with the [local setup guide](../setup/SETUP.md) for Node.js 22, Python 3.12 or newer, and the hash-locked backend environment. The backend fixture scripts use `.venv/bin/python` by default and accept `RASPY_TEST_PYTHON` for an alternate prepared interpreter.

## Select checks by change

| Change | Checks and coverage |
| --- | --- |
| Frontend session or protected requests | `npm ci --prefix Frontend` then `npm test --prefix Frontend`. [Jest tests](../Frontend/tests/api.test.js) cover refresh coordination, sign-out, and CSRF on writes. |
| UI, login, or browser flows | `npm run build --prefix Frontend`, `Frontend/node_modules/.bin/playwright install chromium firefox webkit`, then `npm run test:e2e --prefix Frontend`. The [browser fixture](../setup/verify-browser.sh) serves the production build through disposable local HTTPS with Redis. |
| Backend authorization, camera, or hardware | `bash setup/verify-release.sh`. It starts the security fixture, runs the hardware verifier, and exercises backend security and CI/CD tests. Redis is required. |
| CI/CD dashboard or Pi pull service | `python3 -m unittest discover -s tests -p test_cicd.py` for status and discovery. Use `python3 -m unittest discover -s tests -p test_pull_service.py` for release eligibility, artifact checks, and deployment outcomes. |
| Backup and restore | `bash setup/verify-backup.sh` with the backend environment and `age` available. See the [security runbook](../setup/SECURITY.md) for rehearsal and evidence. |
| Documentation | Run `git diff --check`, resolve relative links from the file containing each link, and compare commands and behavior with source. |

## Browser coverage

[Playwright](../Frontend/playwright.config.js) runs each desktop flow on Chromium, Firefox, and WebKit. The HTTPS suite covers enrollment, polling, charts, hardware controls, camera confirmation, cross-tab refresh, and session revocation. Its loopback tunnel assigns each browser project a distinct test client IP so each exercises the production rate limits independently. The [responsive suite](../Frontend/tests/responsive.spec.js) checks touch at 320px, tablet and short landscape layouts, table scrolling, dialog focus and reduced motion, keyboard disclosure across both dashboard grid breakpoints, and the shared content and type scale on 1280px and 1920px displays.

To run focused checks locally, pass Playwright options after `--`, for example `npm run test:e2e --prefix Frontend -- --project webkit --grep @responsive`. Run discovery with `Frontend/node_modules/.bin/playwright test --config Frontend/playwright.config.js --list`. Failed cases leave screenshots and traces in `Frontend/test-results` by default. Use the locked Playwright CLI's `show-trace` command to open a trace.

On Linux, add `--with-deps` to the Playwright install command if the host needs the browsers' system libraries.

## Hosted release checks

[The release workflow](../.github/workflows/release.yml) runs [pi-ci.sh](../scripts/pi-ci.sh) on ARM64 with Node.js, Python, Redis, `age`, three Playwright engines, and `pip-audit`. On PRs and before release packaging, every engine needs a passing `@desktop` case and a passing `@responsive` case, and any failed test blocks packaging. The workflow retains failure screenshots and traces for seven days in a separate artifact. Use the [deployment guide](deployment.md) for artifact eligibility and the [ASVS matrix](../setup/ASVS-5.0.0.csv) to locate security evidence and host-only checks.

The npm gate includes development dependencies and fails on low-severity or higher advisories. Jest currently needs the patched `glob` and `test-exclude`'s `minimatch` versions pinned in [package.json](../Frontend/package.json). Remove an override when its parent dependency resolves to an audited version on its own. Check the workflow's security evidence artifact for `npm-audit.json` when the gate fails.
