# Raspy Monitor — Setup Guide

Everything you need to get Raspy Monitor running on a Raspberry Pi (or any Linux system).

---

## Before You Begin

Make sure these are installed on your Pi:

| Tool | Check | Install if missing |
|---|---|---|
| Python 3.9+ | `python3 --version` | pre-installed on Raspberry Pi OS |
| Node.js + npm | `node --version && npm --version` | `curl -fsSL https://deb.nodesource.com/setup_lts.x \| sudo -E bash - && sudo apt-get install -y nodejs` |
| Git | `git --version` | `sudo apt-get install -y git` |

---

## Setup (3 steps)

### Step 1 — Clone and configure

```bash
# Clone the repo into your home directory
git clone <your-repo-url> ~/raspy-monitor
cd ~/raspy-monitor

# Create your .env from the template
cp .env.example .env
nano .env
```

At minimum, set these in `.env`:

```dotenv
SECRET_KEY=<run: python3 -c "import secrets; print(secrets.token_hex(32))">
JWT_SECRET_KEY=<run: python3 -c "import secrets; print(secrets.token_hex(32))">
PORT=8001
DEFAULT_USERS="yourusername:yourpassword:1"
```

### Step 2 — Run setup

```bash
cd ~/raspy-monitor
git pull
sed -i 's/\r$//' setup/setup.sh && chmod +x setup/setup.sh
sudo ./setup/setup.sh k1taru
```

> Replace `k1taru` with your Linux username.

The script automatically:
1. Builds the frontend (`npm install && npm run build`)
2. Creates a Python venv and installs backend dependencies
3. Installs system binaries for fan and governor control
4. Writes a sudoers entry so the service can run privileged commands
5. Creates, enables, and starts a systemd service
6. Initializes the database with users from `.env`

### Step 3 — Verify

```bash
# Check service is running
sudo systemctl status raspy-monitor

# Watch live logs
sudo journalctl -u raspy-monitor -f

# Verbose ops log (separate from journalctl — tracks every DB/API action)
tail -f ~/raspy-monitor/Backend/logs/raspy-monitor-ops.log

# Open in browser
http://<pi-ip>:8001
```

---

## Fan Control

The service uses a software fan controller with three modes:

| Mode | Description |
|---|---|
| **Auto** | Follows the temperature→speed curve you set in the Controls panel |
| **Manual** | You set the speed directly with the slider |
| **Turbo** | 100 % fan speed regardless of temperature |

At startup the fan runs at full speed for 60 seconds (startup boost), then switches to Auto.

```bash
# Verify fan hardware is in software-manual mode (should print 1)
cat /sys/class/hwmon/hwmon*/pwm1_enable

# Verify thermal zone governor loop is disabled (should print: disabled)
cat /sys/class/thermal/thermal_zone0/mode

# Current PWM value (0-255)
cat /sys/class/hwmon/hwmon*/pwm1

# Fan RPM
cat /sys/class/hwmon/hwmon*/fan1_input

# Re-enable kernel thermal fan management (if you want to remove Raspy Monitor)
sudo /usr/local/bin/raspy-monitor-fan-control enable-thermal-fan
```

Login with the credentials you set in `DEFAULT_USERS`.

---

## Useful Commands

```bash
# Service control
sudo systemctl start raspy-monitor
sudo systemctl stop raspy-monitor
sudo systemctl restart raspy-monitor
sudo systemctl status raspy-monitor

# Live logs
sudo journalctl -u raspy-monitor -f

# Verbose ops log (DB calls, logins, fan/governor changes, metrics)
tail -f ~/raspy-monitor/Backend/logs/raspy-monitor-ops.log

# Check what users are in the database
sqlite3 ~/raspy-monitor/Backend/database/data/monitor.db 'SELECT username, is_admin FROM users;'

# SSH into the Pi
ssh k1taru@raspy.local
```

---

## User Management

**Reinitialize users from `.env`** (safe, won't delete existing users):
```bash
sed -i 's/\r$//' ~/raspy-monitor/setup/init-users.sh && chmod +x ~/raspy-monitor/setup/init-users.sh
cd ~/raspy-monitor && setup/init-users.sh
```

**Wipe and recreate all users from `.env`**:
```bash
sed -i 's/\r$//' ~/raspy-monitor/setup/init-users.sh && chmod +x ~/raspy-monitor/setup/init-users.sh
cd ~/raspy-monitor && setup/init-users.sh --reset
```

**Change password via API:**
```bash
curl -X POST http://localhost:8001/api/auth/change-password \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"old_password":"current","new_password":"newpassword"}'
```

---

## Multi-User Setup

Each user shares the same service (`raspy-monitor`). Run setup with the Linux user
that should own the process; that user's `.env` will be used.

```bash
sudo ./setup/setup.sh alice
```

If you want genuinely separate instances (different ports, isolated DB), deploy
the repo to separate directories and give each its own `.env` with a different
`PORT`. Then re-run setup for each user.

> Make sure each instance's `.env` has a different `PORT`.

---

## Cloudflared Tunnel (Optional)

If you want to expose the dashboard publicly via a domain:

```bash
# Install (ARM64 for Pi 5)
wget https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb
sudo dpkg -i cloudflared-linux-arm64.deb

# Authenticate and create a tunnel
cloudflared tunnel login
cloudflared tunnel create raspy-monitor

# Create ~/.cloudflared/config.yml
tunnel: <tunnel-id>
credentials-file: /home/<username>/.cloudflared/<tunnel-id>.json
ingress:
  - hostname: your.domain.com
    service: http://localhost:8001
  - service: http_status:404

# Add DNS record and start as a service
cloudflared tunnel route dns raspy-monitor your.domain.com
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

---

## Post-Install Checklist

- [ ] Service is running: `sudo systemctl status raspy-monitor`
- [ ] Dashboard loads at `http://<pi-ip>:8001`
- [ ] Login works with credentials from `DEFAULT_USERS`
- [ ] Change your password via the Control panel
- [ ] Charts, Terminal, and Controls all work
- [ ] Fan control is available in the Controls panel (Auto / Manual / Turbo)
- [ ] Thermal zone governor is disabled: `cat /sys/class/thermal/thermal_zone0/mode` → `disabled`
- [ ] `pwm1_enable` is 1 (software manual): `cat /sys/class/hwmon/hwmon*/pwm1_enable`

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `command not found` on setup.sh | Run `sed -i 's/\r$//' setup/setup.sh && chmod +x setup/setup.sh` first (Windows line endings) |
| `npm: command not found` during setup | Install Node.js: `curl -fsSL https://deb.nodesource.com/setup_lts.x \| sudo -E bash - && sudo apt-get install -y nodejs` |
| Service won't start | `sudo journalctl -u raspy-monitor -n 50 --no-pager` |
| Port already in use | `sudo lsof -i :8001`; change `PORT` in `.env` and rerun setup |
| Login fails | Check DB: `sqlite3 Backend/database/data/monitor.db 'SELECT username, is_admin FROM users;'` |
| Users not created | Re-run: `sed -i 's/\r$//' ~/raspy-monitor/setup/init-users.sh && chmod +x ~/raspy-monitor/setup/init-users.sh && cd ~/raspy-monitor && setup/init-users.sh` |
| Governor/fan control fails | Check: `sudo -l \| grep raspy-monitor`; verify `/etc/sudoers.d/raspy-monitor` exists |
| Fan not detected | Check: `ls /sys/class/hwmon/hwmon*/pwm1` — Pi 5 fan must be in the fan header |
| Fan reverts to kernel control | Check thermal mode: `cat /sys/class/thermal/thermal_zone0/mode` should be `disabled`; restart the service if not |
| `pwm1_enable` shows 2 after restart | Startup boost hasn't finished yet (normal for ~60s after boot); check mode via Controls panel |
| Fan curve not saving | Check DB: `sqlite3 ~/raspy-monitor/Backend/database/data/monitor.db 'SELECT * FROM fan_curve;'` |
| Frontend shows 404 | Rebuild: `cd ~/raspy-monitor/Frontend && npm install && npm run build` |
| Python import errors | Recreate venv: `rm -rf Backend/venv && python3 -m venv Backend/venv && Backend/venv/bin/pip install -r Backend/requirements.txt` |
| WebSocket disconnects | Verify `CORS_ORIGINS` in `.env` includes your domain |

---

## Updating

### First update from lowercase directories

The old `.env` and database are ignored by Git, so a pull cannot move them.
Stop the service and move the local data before running setup:

```bash
sudo systemctl stop raspy-monitor
cd ~/raspy-monitor
git pull --ff-only
mv backend/.env .env
mkdir -p Backend/database/data
if [ -d backend/database/data ]; then
  cp -a backend/database/data/. Backend/database/data/
fi
sudo bash setup/setup.sh "$(whoami)"
```

If `DB_PATH` or `FRONTEND_DIR` in `.env` points into a lowercase directory,
update that path before running setup. After verifying login and history, you
can remove any leftover lowercase directories.

### Later updates

```bash
cd ~/raspy-monitor
git pull

# Reinstall backend deps if requirements changed
Backend/venv/bin/pip install -r Backend/requirements.txt

# Rebuild frontend if UI changed
cd Frontend && npm install && npm run build && cd ..

# Restart the service
sudo systemctl restart raspy-monitor

# To reset database users from .env (non-destructive)
sed -i 's/\r$//' setup/init-users.sh && chmod +x setup/init-users.sh
setup/init-users.sh

# To wipe and recreate the user database from .env
setup/init-users.sh --reset
```

---

## Sharing With Others

1. Share your repo (push to GitHub, etc.)
2. `.env` is gitignored — share `.env.example` as the template (it has no secrets)
3. Others clone and follow these 3 steps above

```bash
# What someone else runs after cloning:
cp .env.example .env
nano .env   # fill in secrets and users
sed -i 's/\r$//' setup/setup.sh && chmod +x setup/setup.sh
sudo ./setup/setup.sh <their-username>
```


