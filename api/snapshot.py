import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.crawl import CRAWL_SECONDS, allowed_by_robots, normalize, pick_start_pages, sitemap_urls, snapshot
from backend.audit.store import BAD, MAX_LEN, check_quota, client_ip, get_store, install, key, refund_quota, site_of, slim_pages, today

GLOBAL_CAP = 10  # audits per day (docs/limits.md)
UNREADABLE = ({"error": "couldn't read this site"}, 422)
STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
CORS(app)
install(app, "snapshot")


@app.route('/api/snapshot', methods=['POST'])
def receive_website():
    data = request.get_json(silent=True) or {}
    website, site, date = data.get('website'), site_of(data.get('website')), today()  # body site/date are ignored
    given = [u for u in (data.get('start_urls') or [])[:2] if isinstance(u, str)]
    if not site:
        return jsonify(BAD[0]), 400
    if any(len(u) > MAX_LEN or site_of(u) != site for u in given):  # start pages stay on the entered site
        return jsonify({"error": "start_urls must be on the same site as website"}), 400
    store = STORE or get_store()
    cached = store.get(key(site, date, "snapshot"))
    if cached:
        return jsonify({**cached, "cached": True})  # cache before quota
    if (q := check_quota(store, client_ip(request), date, GLOBAL_CAP)) != "ok":
        return jsonify({"error": "daily free limit reached, try tomorrow", "scope": q.split("_")[0]}), 429
    given = [normalize(u) for u in given]
    try:
        result = snapshot([website] + given, max_seconds=CRAWL_SECONDS, robots=allowed_by_robots, backup=bool(given) and normalize(website) not in given, sitemap=sitemap_urls)  # D36: home crawls only if the given pages run dry (keeps D28); no page starts with less than PAGE_S left, so the crawl ends within CRAWL_SECONDS
    except Exception:
        refund_quota(store, client_ip(request), date)  # the reservation must not outlive a crash; the JSON 500 handler answers
        raise
    if result["error"]:
        refund_quota(store, client_ip(request), date)  # D29: an unreadable site doesn't use up the day
        return jsonify(UNREADABLE[0]), UNREADABLE[1]
    pages = result["pages"]
    by_url = {p["url"]: p for p in pages}
    read = [u for u in given if u in by_url]  # unreadable given start pages are dropped (D28)
    pick = lambda home: [u for u in pick_start_pages(home, pages) if u in by_url]
    urls = read or pick(website) or pick(pages[0]["url"])  # home unreadable: the first page read stands in for it
    pt = lambda u: {"url": u, "label": by_url[u]["title"] or u}
    resp = {"date": date, "site": site, "pages_count": len(pages),
            "start_pages": {"A": pt(urls[0]), "B": pt(urls[1]) if len(urls) > 1 else None},
            "unreachable": [{"url": u["url"], "reason": str(u["reason"])} for u in result["unreachable"]],
            "error": None}
    store.put(key(site, date, "pages"), slim_pages(pages))
    store.put(key(site, date, "snapshot"), resp)
    return jsonify({**resp, "cached": False})
