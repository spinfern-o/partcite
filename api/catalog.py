import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.extract import ZERO, draft_catalog, verify_catalog
from backend.audit.llm import ask
from backend.audit.store import BAD, RETRY_AFTER_S, counted, install, get_store, ident, key, provider_busy, rate_limited, replay

STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
CORS(app)
install(app, "catalog")


@app.route('/api/catalog', methods=['POST'])
def catalog():
    ids = ident(request.get_json(silent=True) or {})
    if not ids:
        return jsonify(BAD[0]), 400
    store = STORE or get_store()
    cat = store.get(key(*ids, "catalog"))
    if cat is None:
        pages = store.get(key(*ids, "pages"))
        if pages is None or store.get(key(*ids, "snapshot")) is None:
            return jsonify({"error": "run snapshot first"}), 400
        wrapped, st = replay(counted(ask, store), store, key(*ids, "catalog:call"), retry_failures=True)
        cat = verify_catalog(draft_catalog(pages, ask=wrapped), pages)
        if st["hit"]:
            body, code = rate_limited("catalog")
            return jsonify(body), code
        if st["busy"]:  # D44: a 503; the client waits longer than for other failures
            body, code = provider_busy("catalog")
            return jsonify(body), code
        if st["failed"]:  # D32: before pending, so a failing batch ends in the client's bounded 502 retries. shortcut: a batch that fails every time blocks the catalog; add a saved attempt counter (D32 option c) if one is seen
            return jsonify({"error": "provider failed", "step": "catalog", "retry_after": RETRY_AFTER_S}), 502
        if st["deferred"]:
            return jsonify({"pending": True, "step": "catalog"})
        store.put(key(*ids, "catalog"), cat)
    n = len(cat["skus"])
    return jsonify({"skus_count": n} if n else {"skus_count": 0, "message": ZERO["message"]})
