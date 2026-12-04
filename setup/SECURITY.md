# Security operations

Raspy Monitor uses one public HTTPS hostname through Cloudflare Tunnel and a Waitress process on `127.0.0.1`. Viewers and administrators can read the same metrics and process names. An active administrator session grants access to hardware settings, including fan and CPU controls. Reboot requires the current password and a fresh TOTP code. Changing a password or removing an authenticator requires the current password and revokes existing sessions. Sign-in requires a password and TOTP.

## Prepare the Pi and Cloudflare

1. Review [SERVER.md](SERVER.md) for artifact verification and the user unit. Pause the deployment timer and close public access before the first security cutover. Verify that the root hardware service and socket are installed only if needed. Keep the app under its regular service account with `NoNewPrivileges=yes` and `UMask=0077`.
2. Install Redis, age and unattended-upgrades using the Pi's signed distribution repositories. Set up a dedicated Redis instance with `bind 127.0.0.1`, `protected-mode yes`, a unique password, `appendonly yes`, and `maxmemory-policy noeviction`. Restrict the config and persistence directory to the Redis service account. Verify that it survives restart and is absent from external listeners. Enable your distribution's security origins for unattended updates. Set `Unattended-Upgrade::Automatic-Reboot "false";` and schedule necessary reboots in an operator maintenance window. Verify package versions and update activity. Check NTP synchronization with `timedatectl`.
3. Prepare a service-owned `0600` environment using [the example](../.env.example). Generate each key independently and give `REDIS_URL` the URL-encoded Redis password. Remove `DEFAULT_USERS`, `CORS_ORIGINS`, and obsolete debug settings. Restrict old environment files, snapshots and logs that may contain bootstrap plaintext. Rotate affected passwords and treat copies of those logs as sensitive.
4. Set the Tunnel ingress for the public hostname to `http://127.0.0.1:8001` or the configured port. Keep a final catch-all reject ingress. Use the public hostname as the forwarded Host. Redirect HTTP to HTTPS at the edge. Under Request Header Transform Rules, match this hostname **and HTTPS**, set the static `X-Raspy-Origin` header to `TUNNEL_ORIGIN_SECRET`, and set `X-Raspy-Transport` to `https`. Cloudflare supplies `CF-Connecting-IP`. Keep rules that can alter client-identification headers and same-zone Worker routes off this origin. Keep the Cloudflare credentials and transform values private. Exclude this hostname's private API and document responses from edge caching. [Cloudflare request transforms](https://developers.cloudflare.com/rules/transform/request-header-modification/) · [Cloudflare client IP semantics](https://developers.cloudflare.com/fundamentals/reference/http-headers/)
5. Rehearse the release on an isolated restored copy. Verify the loopback listener and readiness, valid HTTPS access, rejection of direct-origin application traffic, and distinct audit IPs for two Cloudflare clients. Restrict access to the operator during cutover. On staging, confirm admin enrollment, fan curve saving, and that reboot requests require a password and a fresh authenticator code. Install the updated deployment tools and create a private empty `.deploy/config/security-required` marker after these checks, before restoring public access and resuming the pull timer. The marker blocks activation and rollback of pre-MFA releases. Close public access before any rollback to a password-only release. Keep an offline copy of the pre-cutover data and config as a matched pair.

Redis errors during authentication produce `503`, and `/ready` fails on storage outage. Login allows 20 submissions per source IP per minute. Five consecutive account failures trigger a one-minute cooldown, doubling after each additional five failures to a 15-minute ceiling. Thirty quiet minutes or a complete successful login clears the failure state. MFA, activation and step-up attempts have their own IP budgets. The SQLite session lifetime is capped at 3 hours from sign-in and the access cookie JWT expires after 10 minutes. An expired access token can rotate through a valid refresh session. Browser tabs coordinate refresh using Web Locks. Browsers without Web Locks must sign in again when their access JWT expires.

## Provision and recover accounts

Run the following command from the production clone as the service user in a private terminal. Substitute the action and username for your operation.

```bash
RASPY_ENV_FILE="$PWD/.deploy/config/.env" \
DB_PATH="$PWD/.deploy/data/monitor.db" LOG_DIR="$PWD/.deploy/logs" \
.deploy/current/.venv/bin/python .deploy/current/Backend/manage_accounts.py create USER --admin
```

Use `create USER --admin` for the first administrator and `create USER` for a viewer. Use `activate USER` for an existing account awaiting first enrollment, `recover USER` after loss of a factor, and `reset-password USER` for an operator-assisted reset. Verify the user's identity through the same trusted channel used at provisioning before issuing credentials. Deliver the 10-minute activation code privately. Existing users must replace their old password during enrollment. Require the next authenticator code if the current step was already accepted. A password reset preserves an enrolled factor. Recovery revokes sessions and requires the password plus an activation code to enroll again. `revoke-sessions USER` invalidates sessions and outstanding challenges for one user. Omit USER to revoke all sessions.

Password checks use a local list of eligible entries from the [NCSC compromised-password corpus mirrored by SecLists](https://github.com/danielmiessler/SecLists/blob/1a7bb9127eca9e6ff2fc0301c597fe6e16a0cb56/Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt). The context blocklist covers Raspy Monitor and Raspberry Pi Monitor variants, including administrator, viewer, and password variants listed in `CONTEXT_PASSWORDS`. The release stores sorted SHA-256 digests of the case-folded 15–128 character entries. Review the corpus periodically and regenerate when updating it.

Rotate signing keys with the tunnel closed and the service stopped. Revoke sessions before reopening. For TOTP key rotation, keep a verified backup of SQLite and its original environment together. While the service is stopped, use `recover` for each enrolled user, replace the Fernet key, restart, and issue fresh activation codes as users enroll. Document and review user re-enrollment before resuming external access. Keep older keys only with their encrypted retained snapshots. Rotate the tunnel secret on both the edge and Pi before reopening the hostname.

## Back up and rehearse restore

Generate an age identity on a recovery workstation. Store the private identity offline and put only its public recipient in `.deploy/config/backup-recipient`. Create a private backup directory and install the user timer from `setup/ci-cd`. These units use the default production paths.

```bash
install -d -m 700 ~/srv/backups/raspy-monitor/encrypted ~/.config/systemd/user
install -m 600 setup/ci-cd/raspy-monitor-backup.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user start raspy-monitor-backup.service
systemctl --user enable --now raspy-monitor-backup.timer
```

The daily job uses the SQLite online backup API and expires encrypted archives after 30 days. Keep an encrypted copy off the Pi. Retain restricted pre-release database snapshots for rollback in the existing deployment path. During an isolated restore drill, use `umask 077`, decrypt the archive in a new private directory, inspect that it contains only regular `monitor.db` and `.env` files, and extract them there. Run `setup/verify-restore.py RESTORE_DIRECTORY` using the release environment. It verifies SQLite integrity and seed decryption and clears restored sessions. Start an isolated instance with the restored pair, verify operator recovery and reauthentication, then stop it. A real restore requires the tunnel closed, the service stopped, and removal of unrelated SQLite sidecars before replacing the database and environment together. Recheck Redis, readiness, and enrollment before reopening access.

## Evidence and release gates

The hosted job scans the hash-locked Python runtime, built wheelhouse inventory, and npm lockfile on PRs, pushes, and weekly. Its gate currently blocks every reported advisory. Record any proposed exception with advisory ID, affected component, applicability rationale, owner and expiry for review before changing the gate. Record the release artifact digest from GitHub Actions and date the signed-off staging checks. Release logs include UTC scan time and the commit. Review failed auth, throttling, step-up, hardware and refresh reuse events in the user journal. Restrict access to the operations and deployment logs.

The [ASVS 5.0.0 matrix](ASVS-5.0.0.csv) tracks applicable Level 1 and 2 requirements. The baseline still needs security review and production evidence. Retain the requirement-level evidence, tested commit, artifact digest, and host verification date before claiming Level 2 conformance. [OWASP ASVS 5.0.0](https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/docs_en)
