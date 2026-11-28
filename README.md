# Raspy Monitor

**System health, performance history, and cooling controls in one web app.**

Raspy Monitor helps Raspberry Pi owners keep an eye on the small computers running their websites, home servers, and personal projects. It shows how hard the device is working, how hot it is getting, and how much memory and storage are in use. Recent history and a list of running programs help owners investigate slowdowns, while administrator controls let them adjust cooling and performance from the browser. Designed for the Raspberry Pi 5, it runs on the device being monitored.

[Get started](#getting-started) · [Read the setup guide](setup/SETUP.md)

## What Raspy Monitor does

- **Check device health:** See temperature, processor activity, memory and storage use, network totals, and how long the Pi has been running.
- **Look back at trends:** Compare temperature and resource use over the last 1, 6, or 24 hours to see how conditions have changed.
- **Investigate slowdowns:** Search and sort the programs using the most processing power or memory.
- **Adjust cooling:** Set a fan speed, run it at full speed, or choose how it responds as the device gets warmer.
- **Manage performance:** Administrators can select a processor performance profile or restart the Pi from the dashboard.
- **Control access:** Give users access to monitoring while reserving cooling, performance, and restart controls for administrators. Accounts are created during setup.

## Tech stack

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![React](https://img.shields.io/badge/React-149ECA?logo=react&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![Cloudflare](https://img.shields.io/badge/Cloudflare-F38020?logo=cloudflare&logoColor=white)

| Part | Role | Technology |
| --- | --- | --- |
| Frontend | Dashboard, charts, process list, and admin controls | JavaScript, React, Vite, Recharts, Lucide |
| Backend | Authenticated API, system metrics, and device controls | Python, Flask, Flask-JWT-Extended, psutil |
| Storage | User accounts, metric history, and fan curve | SQLite |
| Deployment | Builds the frontend and runs the backend as a service; Cloudflare Tunnel can optionally provide public access | `setup/setup.sh`, `systemd`, `cloudflared` |

## Getting started

The automated setup targets a Linux system with `systemd` and `sudo`. You need Git, Node.js and npm, and Python 3.10 or newer with virtual environment support. Raspberry Pi 5 hardware is needed for the intended fan-control setup.

```bash
git clone https://github.com/K1taru/Raspy-Monitor.git ~/raspy-monitor
cd ~/raspy-monitor
cp .env.example .env
```

Edit `.env` to set unique `SECRET_KEY` and `JWT_SECRET_KEY` values and at least one `DEFAULT_USERS` account. The template documents the format and optional paths. Then run:

```bash
sudo bash setup/setup.sh "$(whoami)"
```

The script builds the frontend, installs Python dependencies and control scripts, creates the database, configures a `systemd` service and its required `sudoers` rules, and starts the app. Open `http://<pi-ip>:8001` (or the port set in `.env`) and sign in with the account you configured.

For verification, updates, user management, fan setup, and an optional Cloudflare tunnel, see the **[full setup guide](setup/SETUP.md)**.

For the automated Raspberry Pi user service, see the [server deployment guide](setup/SERVER.md).

## How it works

The Flask app serves the built React frontend and reads live system data through `psutil` and Linux system files. The dashboard polls current metrics every two seconds, and a background collector stores samples in SQLite for the history charts. Monitoring endpoints require a JWT; device controls require an admin account and use installed scripts with configured `sudo` permissions.

Fan control depends on a connected fan with a PWM interface exposed through Linux `hwmon`. Temperature and governor controls also depend on the corresponding Linux system interfaces. Auto fan mode uses an editable temperature-to-speed curve; Manual sets a fixed speed, and Turbo runs the fan at full speed.

The main code lives in [`Frontend/src`](Frontend/src), [`Backend/routes`](Backend/routes), and [`Backend/services`](Backend/services). Configuration is documented in [`.env.example`](.env.example).

## License

[MIT](LICENSE)
