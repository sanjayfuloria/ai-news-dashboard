"""
server.py — Flask server for the AI News Dashboard.
Serves the static UI and provides API endpoints for refresh and digest data.
"""

import json
import os
import threading
import logging
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

import fetcher
import summarizer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
DIGEST_CACHE = os.path.join(CACHE_DIR, "digest_latest.json")

app = Flask(__name__, static_folder=STATIC_DIR)

# ── Refresh state ──────────────────────────────────────────────────────────────

_refresh_lock = threading.Lock()
_refresh_state = {
    "running": False,
    "last_started": None,
    "last_finished": None,
    "last_error": None,
}


def _run_refresh():
    global _refresh_state
    try:
        log.info("Refresh started.")
        fetcher.fetch_all()
        summarizer.run()
        with _refresh_lock:
            _refresh_state["running"] = False
            _refresh_state["last_finished"] = datetime.now(timezone.utc).isoformat()
            _refresh_state["last_error"] = None
        log.info("Refresh complete.")
    except Exception as e:
        log.error(f"Refresh failed: {e}")
        with _refresh_lock:
            _refresh_state["running"] = False
            _refresh_state["last_error"] = str(e)


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    with _refresh_lock:
        if _refresh_state["running"]:
            return jsonify({"status": "already_running"}), 202
        _refresh_state["running"] = True
        _refresh_state["last_started"] = datetime.now(timezone.utc).isoformat()
        _refresh_state["last_error"] = None

    thread = threading.Thread(target=_run_refresh, daemon=True)
    thread.start()
    return jsonify({"status": "started"}), 202


@app.route("/api/status")
def api_status():
    with _refresh_lock:
        state = dict(_refresh_state)

    updated_at = None
    if os.path.exists(DIGEST_CACHE):
        try:
            with open(DIGEST_CACHE) as f:
                data = json.load(f)
            updated_at = data.get("updated_at")
        except Exception:
            pass

    return jsonify({**state, "digest_updated_at": updated_at})


@app.route("/api/digest")
def api_digest():
    if not os.path.exists(DIGEST_CACHE):
        return jsonify({"error": "No digest yet. Click Refresh to fetch articles."}), 404
    try:
        with open(DIGEST_CACHE) as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Main ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    log.info(f"Starting AI News Dashboard on http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, debug=False)
