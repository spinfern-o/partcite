import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify
from flask_cors import CORS
from backend.audit.llm import ask
from backend.audit.questions import NO_QUESTIONS, draft_questions, unlisted_parts
from backend.audit.store import BAD, catalog_hash, counted, install, get_store, ident, key, provider_failed, watch

STORE = None  # tests inject; otherwise get_store()

app = Flask(__name__)
CORS(app)
install(app, "questions")


@app.route('/api/questions', methods=['POST'])
def questions():
    ids = ident(request.get_json(silent=True) or {})
    if not ids:
        return jsonify(BAD[0]), 400
    store = STORE or get_store()
    qs = store.get(key(*ids, "questions"))
    if qs is None:
        cat = store.get(key(*ids, "catalog"))
        if store.get(key(*ids, "snapshot")) is None:
            return jsonify({"error": "run snapshot first"}), 400
        if not cat or not cat["skus"]:
            return jsonify({"error": "run catalog first"}), 400
        h, saved = catalog_hash(cat), store.get(f"questions:{ids[0]}")
        pages = store.get(key(*ids, "pages")) or []
        unlisted = sorted(unlisted_parts(cat, pages))  # D87: part numbers on the pages that the catalog left out
        if saved and saved["catalog_hash"] == h and saved.get("unlisted", []) == unlisted:  # same catalog and pages' parts: same questions
            qs = saved["questions"]
        else:
            wrapped, _ = watch(counted(ask, store))
            qs = draft_questions(cat, ask=wrapped, pages=pages)
            fail = provider_failed(wrapped, "questions")
            if fail:  # never cache an error
                return jsonify(fail[0]), fail[1]
            if not qs:  # D40: deterministic (no question targets, no AI call); not cached, not retried
                return jsonify(NO_QUESTIONS)
            store.put(f"questions:{ids[0]}", {"catalog_hash": h, "unlisted": unlisted, "questions": qs, "created": ids[1]}, ttl_s=None)
        store.put(key(*ids, "questions"), qs)
    return jsonify({"questions": [{"id": q["id"], "text": q["text"]} for q in qs]})
