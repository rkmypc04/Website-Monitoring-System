import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
SITES_FILE = os.path.join(ROOT, "websites.json")
STATUS_FILE = os.path.join(ROOT, "docs", "status.json")
TIMEOUT = 15
HISTORY_LIMIT = 100


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_json(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback


def probe(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WebsiteUptimeMonitor/1.0"}
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            code = response.status
            elapsed = round((time.perf_counter() - started) * 1000)
            state = "UP" if 200 <= code < 400 else "DOWN"
            return state, code, elapsed, None
    except urllib.error.HTTPError as exc:
        elapsed = round((time.perf_counter() - started) * 1000)
        code = exc.code
        state = "UP" if 200 <= code < 400 else "DOWN"
        return state, code, elapsed, None if state == "UP" else f"HTTP {code}"
    except Exception as exc:
        elapsed = round((time.perf_counter() - started) * 1000)
        return "DOWN", None, elapsed, str(exc)[:300]


def main():
    os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
    sites = load_json(SITES_FILE, [])
    previous = load_json(STATUS_FILE, {"websites": [], "alerts": []})
    previous_by_url = {s.get("url"): s for s in previous.get("websites", [])}
    old_alerts = previous.get("alerts", [])
    results = []
    alerts = list(old_alerts)

    for site in sites:
        name = site["name"].strip()
        url = site["url"].strip()
        state, code, response_ms, error = probe(url)
        old = previous_by_url.get(url, {}).get("status", "UNKNOWN")
        checked_at = utc_now()
        results.append({
            "name": name,
            "url": url,
            "status": state,
            "http_code": code,
            "response_ms": response_ms,
            "error": error,
            "checked_at": checked_at
        })
        if old in ("UP", "DOWN") and old != state:
            alerts.insert(0, {
                "name": name,
                "url": url,
                "from": old,
                "to": state,
                "message": f"{name}: {old} → {state}",
                "created_at": checked_at
            })

    output = {
        "updated_at": utc_now(),
        "interval_minutes": 10,
        "websites": results,
        "alerts": alerts[:HISTORY_LIMIT]
    }
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
