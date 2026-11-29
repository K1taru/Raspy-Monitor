# Raspy Monitor setup

Use the [server guide](SERVER.md) for the verified Raspberry Pi release and user service. Prepare Redis, Cloudflare Tunnel, secrets, and the account migration using the [security operations guide](SECURITY.md). Review the [hardware guide](HARDWARE.md) before enabling fan, governor, or reboot controls.

## Local development

Use Python 3.12 or newer, Node.js 22, and npm. Copy `.env.example` to `.env`, restrict it to mode `0600`, and follow its development settings. Set independent Flask, JWT, and Fernet keys. Install dependencies and create a local account.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r Backend/requirements.txt
.venv/bin/python Backend/manage_accounts.py create local-admin --admin
npm ci --prefix Frontend
```

Run `.venv/bin/python Backend/app.py` and `npm run dev --prefix Frontend` in separate terminals. Open `http://localhost:3000` and enroll using the printed activation code.
