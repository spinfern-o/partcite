import os
import re
import secrets
import sys
from contextlib import suppress
from datetime import datetime, timezone
from urllib.parse import urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import requests
from flask import Flask, jsonify, request
from backend.audit.store import DAY_S, client_ip, get_store, install, site_of, today

QUOTE_TO = "larrywzh@umich.edu"  # the owner's readable inbox; the site shows only inquiries@partcite.dev (D83, pinned in test_quote)
QUOTE_FROM = "Partcite <quotes@partcite.dev>"  # partcite.dev is verified in the owner's Resend team (D82)
PER_IP_DAILY = 3  # quote requests per visitor per day
GLOBAL_DAILY = 20  # quote requests per day site-wide; Resend's free tier sends 100 a day
TTL_S = 90 * 86400  # a stored request is deleted after 90 days (the form says so)
LIMITS = {"name": 100, "company": 100, "website": 200, "email": 254, "note": 1000}  # index.html's maxlength values
# the HTML type="email" rule, with at least one dot in the domain
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+")
CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")  # control characters other than tab and newline
RESEND_TIMEOUT_S = 10
BAD = {"error": "name, company, website and email required", "step": "quote"}
UNAVAILABLE = {"error": "quote requests are unavailable, try later", "step": "quote"}
STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)  # no CORS: only the page's own origin posts here
install(app, "quote")


def clean(form):
    """The five fields, trimmed, or None when one is missing, too long or malformed. Only the note may hold newlines."""
    v = {k: (form.get(k) or "").strip() for k in LIMITS}
    v["note"] = v["note"].replace("\r\n", "\n")  # browsers send a textarea's line breaks as CRLF
    if not all(v[k] for k in ("name", "company", "website", "email")) or any(len(v[k]) > n for k, n in LIMITS.items()):
        return None
    if any(CTRL.search(s) or (k != "note" and "\n" in s) for k, s in v.items()):
        return None
    return v if site_of(v["website"]) and EMAIL.fullmatch(v["email"]) else None


def send(v, rid):
    """One plain-text email to the owner through Resend's API; raises on any failure."""
    text = (f"Name: {v['name']}\nCompany: {v['company']}\nWebsite: {v['website']}\nEmail: {v['email']}\n\n"
            f"Note:\n{v['note'] or '(none)'}\n\n"
            f"Sent from the quote form on www.partcite.dev. Reply to answer {v['email']}. Stored as {rid} for 90 days.")
    r = requests.post("https://api.resend.com/emails", timeout=RESEND_TIMEOUT_S,
                      headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}"},
                      json={"from": QUOTE_FROM, "to": [QUOTE_TO], "reply_to": v["email"],
                            "subject": f"Quote request: {v['company']} ({site_of(v['website'])})", "text": text})
    r.raise_for_status()


@app.route('/api/quote', methods=['POST'])
def quote():
    origin = request.headers.get("Origin") or ""
    if not origin or urlsplit(origin).netloc != request.host:  # a form on another site can't post here
        return jsonify({"error": "cross-site request", "step": "quote"}), 403
    if request.form.get("fax"):  # honeypot: people never see it; a bot gets a 200 and nothing is sent or kept
        return jsonify({"ok": True})
    v = clean(request.form)
    if v is None:
        return jsonify(BAD), 400
    if not os.environ.get("RESEND_API_KEY"):  # before the owner sets the key: closed, and no quota is spent
        return jsonify(UNAVAILABLE), 503
    ip, day, now = client_ip(request), today(), datetime.now(timezone.utc)
    try:  # Redis down: without the limits nothing is sent
        store = STORE or get_store()
        scope = "visitor" if store.incr(f"quote:ip:{ip}:{day}", DAY_S) > PER_IP_DAILY else \
            "global" if store.incr(f"quote:global:{day}", DAY_S) > GLOBAL_DAILY else None
    except (requests.RequestException, RuntimeError):
        return jsonify(UNAVAILABLE), 503
    if scope:
        return jsonify({"error": "quote request limit reached, try tomorrow", "scope": scope}), 429
    rid = f"quote:req:{now:%Y%m%dT%H%M%SZ}:{secrets.token_hex(4)}"
    try:
        send(v, rid)
    except requests.RequestException as e:  # no domain yet, a bad key, Resend's quota or an outage: nothing was sent
        app.logger.warning("quote email not sent: %s", getattr(e.response, "status_code", None) or type(e).__name__)
        with suppress(requests.RequestException, RuntimeError):  # give the day's counts back
            store.incr(f"quote:ip:{ip}:{day}", DAY_S, -1)
            store.incr(f"quote:global:{day}", DAY_S, -1)
        return jsonify(UNAVAILABLE), 503
    try:
        store.put(rid, {"at": now.isoformat(timespec="seconds"), **v, "site": site_of(v["website"])}, ttl_s=TTL_S)
    except (requests.RequestException, RuntimeError):  # the email reached the owner, so it is still a 200
        app.logger.warning("quote request not stored")
    return jsonify({"ok": True})
