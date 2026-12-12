import hmac
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, jsonify, request
from backend.audit.store import DAY_S, get_store, install

STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
install(app, "keepalive")


@app.route('/api/keepalive')
def keepalive():
    secret = os.environ.get("CRON_SECRET")  # Vercel cron sends "Authorization: Bearer <CRON_SECRET>" when it is set
    if secret and not hmac.compare_digest(request.headers.get("Authorization", "").encode(), f"Bearer {secret}".encode()):
        return jsonify({"error": "unauthorized"}), 401
    # daily cron: Upstash deletes a free database after ~30 idle days, so touch it
    (STORE or get_store()).incr("keepalive", DAY_S)
    return jsonify({"ok": True})
