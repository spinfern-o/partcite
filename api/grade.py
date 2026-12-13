import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.judge import judge_claim
from backend.audit.llm import GEMINI_MODEL, GROQ_MODEL, ask
from backend.audit.run import PROMPT_VERSION, grade
from backend.audit.store import BAD, answer_key, catalog_hash, counted, get_store, ident, install, key, rate_limited, replay
from backend.audit.summary import _correct, summarize

STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
CORS(app)
install(app, "grade")


def record_run(store, site, date, results, cat):
    """Permanent ~1-2 KB summary + indexes; same key and member on a repeat, so it never double-counts."""
    qs = [{"id": q["id"], "expected_response": q["expected_response"],
           **{s: (all(_correct(q, r) for r in q["runs"][s]) if results["start_pages"].get(s) else None) for s in "AB"}}
          for q in results["questions"]]
    summary = {"date": date, "prompt_version": results["prompt_version"], "models": results["models"],
               "catalog_hash": catalog_hash(cat), "start_pages": {s: p and p["url"] for s, p in results["start_pages"].items()},
               "summary": results["summary"], "paired": results["paired"], "questions": qs}
    n = int(date.replace("-", ""))
    store.put(f"run:{site}:{date}", summary, ttl_s=None)
    store.zadd(f"runs:{site}", n, date)
    store.zadd("sites", n, site)


@app.route('/api/grade', methods=['POST'])
def grade_all():
    ids = ident(request.get_json(silent=True) or {})
    if not ids:
        return jsonify(BAD[0]), 400
    store = STORE or get_store()
    done = store.get(key(*ids, "grade"))
    if done:
        return jsonify({"results": done})  # graded runs are never graded again (D24)
    qs, cat, pages, snap = (store.get(key(*ids, s)) for s in ("questions", "catalog", "pages", "snapshot"))
    if not (qs and cat and pages and snap):
        return jsonify({"error": "run snapshot, catalog and questions first"}), 400
    starts = [s for s in "AB" if snap["start_pages"].get(s)]
    runs = {(q["id"], s): store.get(answer_key(*ids, q["id"], s)) for q in qs for s in starts}
    missing = [f"{q}:{s}" for (q, s), r in runs.items() if r is None]
    if missing:
        return jsonify({"error": "run answer first", "missing": missing}), 400
    wrapped, st = replay(counted(ask, store), store, key(*ids, "grade:call"))  # counted only: a judge 503 stays not_checked (D26)
    graded = grade(qs, list(runs.values()), cat, pages, judge=lambda c, t: judge_claim(c, t, ask=wrapped))
    if st["hit"]:  # D26: a judge rate limit is a 502, never a cached not_checked
        body, code = rate_limited("grade")
        return jsonify(body), code
    if st["deferred"]:
        return jsonify({"pending": True, "step": "grade"})
    meta = {"models": {"answer": GEMINI_MODEL, "judge": GROQ_MODEL}, "prompt_version": PROMPT_VERSION,
            "start_pages": snap["start_pages"]}
    results = summarize(*ids, graded, meta)
    store.put(key(*ids, "grade"), results)
    record_run(store, *ids, results, cat)
    return jsonify({"results": results})
