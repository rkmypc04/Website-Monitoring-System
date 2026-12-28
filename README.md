# Website Uptime Monitor — MVP v1.0

A small Flask app that checks configured websites every 10 minutes and displays UP/DOWN status and status-change alerts in a dashboard.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:8080

## Deploy 24/7

1. Create a GitHub repository and upload this project.
2. Create a Render account and connect the repository as a new Blueprint.
3. Render reads `render.yaml`. The included Starter instance and persistent disk are intended for an always-on deployment.
4. After deployment, open the service URL and add websites.

The scheduler runs inside the web process. Keep one Gunicorn worker; do not increase `--workers`, or multiple schedulers may run. Use a paid always-on instance; free web services may sleep and are not suitable for reliable 24/7 checks.

## Configuration

- `CHECK_INTERVAL_SECONDS`: default `600` (10 minutes)
- `REQUEST_TIMEOUT_SECONDS`: default `15`
- `DATABASE_PATH`: default `./monitor.db`

## Important behavior

- HTTP 200–399 is considered UP; HTTP 400+ and request failures are DOWN.
- The first check establishes the initial status and does not create a transition alert.
- Dashboard refreshes every 60 seconds. A status change is recorded in the alert history.
- The MVP does not yet include user login, HTTPS enforcement, multi-user roles, external notifications, or backup/restore.
- Add only websites you own or are authorized to monitor. Some sites may block automated requests.
