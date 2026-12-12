"""Shared state for the Vercel functions: functions don't share disk, so every step reads and writes a Store."""
import hashlib
import json
import logging
import os
import re
import threading
import time
from datetime import date as _date, datetime
from zoneinfo import ZoneInfo

import requests

from backend.audit.units import normalize_sku

TTL_S = 7 * 86400  # audit data lives a week
DAY_S = 2 * 86400  # quota counters outlive the UTC day a visitor might pick
RATE_LIMIT = re.compile(r"\b429\b|RESOURCE_EXHAUSTED|rate.?limit", re.I)
RETRY_AFTER_S = 60  # shortcut: assumes a per-minute limit; a daily limit needs a longer wait
log = logging.getLogger(__name__)


class MemoryStore:
    def __init__(self):
        self.d, self.lock = {}, threading.Lock()

    def get(self, key):
        v = self.d.get(key)
        return json.loads(v) if isinstance(v, str) else v  # counters are plain ints

    def put(self, key, value, ttl_s=TTL_S):  # memory never expires; ttl_s is for the KVStore
        self.d[key] = json.dumps(value)

    def zadd(self, key, score, member):
        self.d.setdefault(key, {})[member] = score

    def zrange(self, key, start=0, stop=-1, withscores=False):
        items = sorted(self.d.get(key, {}).items(), key=lambda kv: (kv[1], kv[0]))
        items = items[start:] if stop == -1 else items[start:stop + 1]
        return [list(kv) for kv in items] if withscores else [m for m, _ in items]

    def incr(self, key, ttl_s, by=1):  # memory never expires; tests only
        with self.lock:
            self.d[key] = n = self.d.get(key, 0) + by
            return n


class KVStore:
    """Upstash Redis over its REST API."""

    def __init__(self, url, token):
        self.url, self.h = url.rstrip("/"), {"Authorization": f"Bearer {token}"}

    def _cmd(self, *cmds):
        r = requests.post(self.url + "/pipeline", headers=self.h, json=list(cmds), timeout=10)
        r.raise_for_status()
        out = r.json()
        for o in out:
            if "error" in o:
                raise RuntimeError(f"store error: {o['error']}")
        return [o["result"] for o in out]

    def get(self, key):
        v = self._cmd(["GET", key])[0]
        return json.loads(v) if v is not None else None

    def put(self, key, value, ttl_s=TTL_S):  # ttl_s=None: no expiry
        self._cmd(["SET", key, json.dumps(value)] + (["EX", ttl_s] if ttl_s else []))

    def zadd(self, key, score, member):
        self._cmd(["ZADD", key, score, member])

    def zrange(self, key, start=0, stop=-1, withscores=False):
        out = self._cmd(["ZRANGE", key, start, stop] + (["WITHSCORES"] if withscores else []))[0]
        return [[out[i], float(out[i + 1])] for i in range(0, len(out), 2)] if withscores else out

    def incr(self, key, ttl_s, by=1):
        return self._cmd(["INCRBY", key, by], ["EXPIRE", key, ttl_s, "NX"])[0]


_MEM = MemoryStore()


def _env(*names):
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


def get_store():
    # PARTCITE_ prefix: the owner's Upstash integration on Vercel was connected with that custom prefix
    url = _env("UPSTASH_REDIS_REST_URL", "KV_REST_API_URL", "PARTCITE_KV_REST_API_URL")
    token = _env("UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_TOKEN", "PARTCITE_KV_REST_API_TOKEN")
    if url and token:
        return KVStore(url, token)
    if os.environ.get("VERCEL"):
        raise RuntimeError("no KV store configured on Vercel (set KV_REST_API_URL/TOKEN, PARTCITE_KV_REST_API_URL/TOKEN or UPSTASH_REDIS_REST_URL/TOKEN)")
    log.warning("no KV env vars: using in-process MemoryStore (local only, lost on restart)")
    return _MEM


def check_quota(store, ip, today, global_cap):
    """Call once per new audit. Visitor is checked first so a blocked visitor doesn't burn the global count."""
    if store.incr(f"quota:ip:{ip}:{today}", DAY_S) > 1:
        return "visitor_limit"
    if store.incr(f"quota:global:{today}", DAY_S) > global_cap:
        return "global_limit"
    return "ok"


def refund_quota(store, ip, today):
    """Give back one audit (an unreadable site, 422). Counters can't go below the value they had before the reserve."""
    store.incr(f"quota:ip:{ip}:{today}", DAY_S, -1)
    store.incr(f"quota:global:{today}", DAY_S, -1)


def catalog_hash(cat):
    """16 hex chars over each SKU's normalized id, product type and field values with units; citations (page, passage,
    quote, scope) are left out, so a re-crawl that finds the same facts keeps the question set and trend series."""
    skus = sorted(json.dumps([normalize_sku(s["sku"]), s.get("product_type"),
                              {f: [(x or {}).get("value"), (x or {}).get("unit")] for f, x in (s.get("fields") or {}).items()}],
                             sort_keys=True, separators=(",", ":")) for s in cat["skus"])
    return hashlib.sha256("\n".join(skus).encode()).hexdigest()[:16]


def key(site, date, step):
    return f"audit:{site}:{date}:{step}"


def answer_key(site, date, qid, start):
    return key(site, date, f"answer:{qid}:{start}")


def client_ip(req):
    return (req.headers.get("x-real-ip") or req.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or req.remote_addr or "unknown")


def watch(ask):
    """Wrap an ask function (the callers below swallow errors). hits: rate-limit errors; failed: any provider failure
    (api_error). A parse_error is not a failure here: the model replied, and the caller falls back to its own output."""
    hits, failed = [], []

    def wrapped(*a, **kw):
        out = ask(*a, **kw)
        if out.get("status") == "api_error":
            failed.append(out.get("error"))
            if RATE_LIMIT.search(out.get("error") or ""):
                hits.append(out["error"])
        return out
    wrapped.hits, wrapped.failed = hits, failed
    return wrapped, hits


def provider_failed(wrapped, step):
    """502 body for a step whose AI calls hit a provider failure, else None. Callers must not cache then."""
    if wrapped.hits:
        return rate_limited(step)
    if wrapped.failed:
        return {"error": "provider failed", "step": step, "retry_after": RETRY_AFTER_S}, 502
    return None


CALL_BUDGET_S = 20  # no new AI call after this; + a 30 s provider timeout keeps a request under 60 s (D31)


def replay(ask, store, prefix, clock=time.monotonic, retry_failures=False):
    """Wrap ask for a multi-call step: call n's output is saved at prefix:n and replayed by the next request,
    so a repeat resumes at the first unsaved call. After a rate limit or the time budget, calls return a stub.
    retry_failures (D32): a failed call is not saved and ends the request like a rate limit, so the next request redoes it."""
    t0, n, st = clock(), [0, 0], {"hit": False, "retry": False, "deferred": False, "failed": 0}

    def wrapped(*a, **kw):
        k = f"{prefix}:{n[0]}"
        n[0] += 1
        if (out := store.get(k)) is not None:
            if out.get("status") != "ok":
                st["failed"] += 1
            return out
        if st["hit"] or st["retry"] or (n[1] and clock() - t0 > CALL_BUDGET_S):  # at least one new call per request
            st["deferred"] = True
            return {"status": "api_error", "error": "deferred", "parsed": None}
        n[1] += 1
        out = ask(*a, **kw)
        if out.get("status") == "api_error" and RATE_LIMIT.search(out.get("error") or ""):
            st["hit"] = True
        elif retry_failures and out.get("status") != "ok":
            st["retry"] = True  # not saved
        else:  # other failures are final, like a saved error run (D26: judge -> not_checked)
            store.put(k, {k2: out.get(k2) for k2 in ("raw", "parsed", "status", "error", "model", "prompt_version")})
        if out.get("status") != "ok":
            st["failed"] += 1
        return out
    return wrapped, st


def rate_limited(step):
    return {"error": "provider rate limit, retry shortly", "step": step, "retry_after": RETRY_AFTER_S}, 502


def slim_pages(pages):
    """id, url, title, passages, links only; links kept only when they point at a page in the snapshot (retrieve walks them)."""
    from backend.audit.crawl import normalize

    urls = {normalize(p["url"]) for p in pages}
    return [{"id": p["id"], "url": p["url"], "title": p.get("title", ""), "passages": p["passages"],
             "links": [l for l in p.get("links", []) if normalize(l["to_url"]) in urls]} for p in pages]


QUOTA_TZ = ZoneInfo("America/Los_Angeles")  # Gemini RPD resets at midnight Pacific (D30)


def today():
    """Audit day. Only /api/snapshot calls this; later steps use the date it returned."""
    return datetime.now(QUOTA_TZ).date().isoformat()


def valid_date(d):
    try:
        return isinstance(d, str) and len(d) == 10 and _date.fromisoformat(d).isoformat() == d
    except ValueError:
        return False


MAX_LEN = 200
_SITE = re.compile(r"[a-z0-9.-]+")
_ID = re.compile(r"[A-Za-z0-9_-]+")


def site_of(url):
    """Server-side site key from a URL or host: lowercased host without www, or None. No ':' can reach a key."""
    from backend.audit.crawl import get_company_folder_name, normalize

    if not isinstance(url, str) or not url.strip() or len(url) > MAX_LEN:
        return None
    site = get_company_folder_name(normalize(url.lower()))
    return site if _SITE.fullmatch(site) and len(site) <= MAX_LEN else None


def safe_id(v):
    return v if isinstance(v, str) and len(v) <= MAX_LEN and _ID.fullmatch(v) else None


def ident(data):
    """(site, date) for a later step, from the body (the values /api/snapshot returned), or None."""
    site, d = site_of(data.get("site")), data.get("date")
    return (site, d) if site and valid_date(d) else None


BAD = ({"error": "site and date required"}, 400)


def install(app, step):
    """Per-app limits and JSON-only errors with no details."""
    from flask import jsonify
    from werkzeug.exceptions import HTTPException

    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    @app.errorhandler(Exception)
    def _err(e):
        if isinstance(e, HTTPException):
            return jsonify({"error": "server error", "step": step}), e.code
        app.logger.exception("unhandled error in %s", step)
        return jsonify({"error": "server error", "step": step}), 500
