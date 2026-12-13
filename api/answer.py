import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.llm import ask
from backend.audit.run import answer_question
from backend.audit.store import BUSY, RETRY_AFTER_S, counted, install, RATE_LIMIT, answer_key, safe_id, get_store, ident, key, provider_busy, \
    rate_limited

STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
CORS(app)
install(app, "answer")


@app.route('/api/answer', methods=['POST'])
def answer():
    data = request.get_json(silent=True) or {}
    ids, qid, start = ident(data), data.get("question_id"), data.get("start")
    if not ids or not safe_id(qid) or start not in ("A", "B"):
        return jsonify({"error": "site, date, question_id and start (A or B) required"}), 400
    store = STORE or get_store()
    run = store.get(answer_key(*ids, qid, start))  # raw, ungraded (D24)
    if run is None:
        qs, pages, snap = (store.get(key(*ids, s)) for s in ("questions", "pages", "snapshot"))
        if not pages or not snap:
            return jsonify({"error": "run snapshot first"}), 400
        q = next((q for q in qs or [] if q["id"] == qid), None)
        sp = ((snap or {}).get("start_pages") or {}).get(start)
        if q is None or not sp:
            return jsonify({"error": "unknown question or start page"}), 400
        page = next((p for p in pages if p["url"] == sp["url"]), None)
        run = answer_question(q, page["id"] if page else None, pages, ask=counted(ask, store), start=start)
        if run["status"] == "api_error" and run["visited"]:  # the provider call failed (no call: a saved errored run)
            body, code = rate_limited("answer") if RATE_LIMIT.search(run["error"] or "") else \
                provider_busy("answer") if BUSY.search(run["error"] or "") else \
                ({"error": "provider failed", "step": "answer", "retry_after": RETRY_AFTER_S}, 502)
            return jsonify(body), code  # not cached: retry resumes here; a parse_error is a saved run the audit scores
        store.put(answer_key(*ids, qid, start), run)
    return jsonify({"run": run})
