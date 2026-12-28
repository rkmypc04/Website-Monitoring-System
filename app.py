import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from flask import Flask, jsonify, redirect, render_template, request, url_for

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DATABASE_PATH", os.path.join(APP_DIR, "monitor.db"))
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL_SECONDS", "600"))
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT_SECONDS", "15"))

app = Flask(__name__)
check_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS websites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'UNKNOWN',
                response_ms INTEGER,
                http_code INTEGER,
                checked_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                website_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                response_ms INTEGER,
                http_code INTEGER,
                error TEXT,
                checked_at TEXT NOT NULL,
                FOREIGN KEY (website_id) REFERENCES websites(id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                website_id INTEGER NOT NULL,
                old_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (website_id) REFERENCES websites(id)
            )
        """)


def normalize_url(raw):
    raw = (raw or "").strip()
    if not raw:
        raise ValueError("वेबसाइट URL आवश्यक आहे.")
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("योग्य HTTP किंवा HTTPS URL द्या.")
    return raw


def check_website(website_id):
    with db() as conn:
        site = conn.execute("SELECT * FROM websites WHERE id=?", (website_id,)).fetchone()
    if not site:
        return

    started = time.perf_counter()
    status, code, error = "DOWN", None, None
    try:
        response = requests.get(
            site["url"],
            timeout=REQUEST_TIMEOUT,
            allow_redirects=True,
            headers={"User-Agent": "UptimeMonitor/1.0"}
        )
        code = response.status_code
        # HTTP 4xx/5xx indicates the server responded, but the site is not healthy.
        status = "UP" if 200 <= code < 400 else "DOWN"
        if status == "DOWN":
            error = f"HTTP {code}"
    except requests.RequestException as exc:
        error = str(exc)[:500]

    elapsed = int((time.perf_counter() - started) * 1000)
    checked_at = now()

    with db() as conn:
        current = conn.execute("SELECT status FROM websites WHERE id=?", (website_id,)).fetchone()
        if not current:
            return
        old_status = current["status"]
        conn.execute("""
            UPDATE websites SET status=?, response_ms=?, http_code=?, checked_at=?
            WHERE id=?
        """, (status, elapsed, code, checked_at, website_id))
        conn.execute("""
            INSERT INTO checks (website_id, status, response_ms, http_code, error, checked_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (website_id, status, elapsed, code, error, checked_at))

        # First check establishes baseline; alert only on subsequent status transitions.
        if old_status in ("UP", "DOWN") and old_status != status:
            name = site["name"]
            message = f"{name}: {old_status} → {status}"
            conn.execute("""
                INSERT INTO alerts (website_id, old_status, new_status, message, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (website_id, old_status, status, message, checked_at))


def check_all():
    if not check_lock.acquire(blocking=False):
        return
    try:
        with db() as conn:
            ids = [row["id"] for row in conn.execute("SELECT id FROM websites").fetchall()]
        for website_id in ids:
            check_website(website_id)
    finally:
        check_lock.release()


def scheduler_loop():
    # Check once at startup, then every configured interval.
    while True:
        check_all()
        time.sleep(CHECK_INTERVAL)


@app.get("/")
def dashboard():
    with db() as conn:
        websites = conn.execute("""
            SELECT w.*,
              (SELECT COUNT(*) FROM checks c WHERE c.website_id=w.id) AS total_checks,
              (SELECT COUNT(*) FROM checks c WHERE c.website_id=w.id AND c.status='UP') AS up_checks
            FROM websites w ORDER BY w.id DESC
        """).fetchall()
        alerts = conn.execute("""
            SELECT a.*, w.name, w.url FROM alerts a
            JOIN websites w ON w.id=a.website_id
            ORDER BY a.id DESC LIMIT 20
        """).fetchall()
    return render_template("index.html", websites=websites, alerts=alerts,
                           interval=CHECK_INTERVAL // 60)


@app.post("/websites")
def add_website():
    name = (request.form.get("name") or "").strip()
    try:
        url = normalize_url(request.form.get("url"))
        if not name:
            name = urlparse(url).netloc
        with db() as conn:
            conn.execute("""
                INSERT INTO websites (name, url, status, created_at)
                VALUES (?, ?, 'UNKNOWN', ?)
            """, (name[:100], url, now()))
            website_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        check_website(website_id)
    except ValueError as exc:
        return render_template("error.html", message=str(exc)), 400
    except sqlite3.IntegrityError:
        return render_template("error.html", message="ही वेबसाइट आधीच जोडलेली आहे."), 400
    return redirect(url_for("dashboard"))


@app.post("/websites/<int:website_id>/check")
def manual_check(website_id):
    check_website(website_id)
    return redirect(url_for("dashboard"))


@app.post("/websites/<int:website_id>/delete")
def delete_website(website_id):
    with db() as conn:
        conn.execute("DELETE FROM alerts WHERE website_id=?", (website_id,))
        conn.execute("DELETE FROM checks WHERE website_id=?", (website_id,))
        conn.execute("DELETE FROM websites WHERE id=?", (website_id,))
    return redirect(url_for("dashboard"))


@app.get("/api/status")
def api_status():
    with db() as conn:
        rows = conn.execute("SELECT * FROM websites ORDER BY id DESC").fetchall()
    return jsonify([dict(row) for row in rows])


@app.get("/health")
def health():
    return jsonify({"ok": True, "time": now()})


init_db()
if os.environ.get("DISABLE_SCHEDULER", "0") != "1":
    threading.Thread(target=scheduler_loop, daemon=True).start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), debug=False)
