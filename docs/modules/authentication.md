# Authentication

## Purpose and Scope

Authentication covers account provisioning, enrollment, password and TOTP sign-in, sessions, and authorization for protected actions.

## Key Files and Entry Points

- [Login](../../Frontend/src/pages/Login.jsx) handles the sign-in and enrollment UI. [StepUp](../../Frontend/src/components/StepUp.jsx) handles confirmation prompts.
- [Auth routes](../../Backend/routes/auth/auth.py) handle login, MFA, enrollment, verification, refresh, logout, and account changes. [Authentication helpers](../../Backend/core/authentication.py), [HTTP security](../../Backend/core/security.py), and the [admin decorator](../../Backend/utils/decorators.py) implement shared rules.
- [manage_accounts.py](../../Backend/manage_accounts.py) is the operator CLI. [Security migrations](../../Backend/database/security_schema.py) define persisted challenge, activation, and session records.

## Data and Control Flow

The operator provisions an account and the user enrolls a TOTP factor. Login verifies the password, then verifies a TOTP challenge before issuing cookies. The HttpOnly access cookie maps to a revocable SQLite session. Redis supports login throttling in production. The [browser API client](../../Frontend/src/api.js) coordinates refresh across supported same-origin tabs and uses the current CSRF token for protected writes. It refreshes before a write and submits the write once.

The pre-authentication cookie identifies the password-verified challenge for five minutes. A reload checks that challenge through `GET /auth/login/pending` and restores the authenticator screen or the activation form. The browser clears rejected codes so users can enter a fresh one, and a reload leaves both the challenge expiry and throttling in place. Back to sign in cancels the pending challenge. Dashboard access starts after the authenticator succeeds.

In the account menu’s Change password dialog, users enter the new password twice. The browser checks that the entries match before submitting the current and new passwords. The confirmation stays in the form.

## Rules and Constraints

| Action | Required confirmation |
| --- | --- |
| Read signed-in dashboard data | Active session |
| Change fan or governor settings, or queue an enabled release check | Active administrator session and CSRF token |
| Authorize camera preview | Active administrator session, CSRF token, and current password |
| Reboot | Active administrator session, CSRF token, current password, and fresh TOTP |
| Change password or remove authenticator | Active session, CSRF token, and current password. Both actions revoke existing sessions. |

Preserve origin checks, role checks, CSRF validation, login throttling, and session revocation when changing the flow. Keep operational credentials out of source and docs.

## Common Change Scenarios

- For an OTP input change, start at Login and trace its request through the auth blueprint. Check paste, edit, verification failure, and expired challenges.
- For a new protected action, define the confirmation level at the route, then align the UI and tests with it.

## Testing and Verification

Check [auth regressions](../../tests/test_security.py), [session client tests](../../Frontend/tests/api.test.js), [OTP browser tests](../../Frontend/tests/login-otp.spec.js), and the [HTTPS session browser test](../../Frontend/tests/security.spec.js). The [responsive browser suite](../../Frontend/tests/responsive.spec.js) checks password visibility and confirmation at 320px. Use the [testing guide](../testing.md) for fixture commands.

## Related Documentation

[Security operations](../../setup/SECURITY.md) covers account provisioning and recovery. See [Design](../DESIGN.md) for forms and confirmation dialogs.
