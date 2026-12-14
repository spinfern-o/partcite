"""summarize() output and the demo fixture must match docs/results-schema.md (encoded here)."""
import json
from pathlib import Path

from backend.audit.run import grade
from backend.audit.summary import summarize

ROOT = Path(__file__).resolve().parents[1]
METRIC = {"num", "den"}
SIDE = {"correct_cited", "correct_clarify_or_nomatch", "unsupported", "errors", "not_checked_runs"}
RESULTS = {"synthetic", "site", "date", "models", "prompt_version", "start_pages", "summary", "paired", "questions"}
QUESTION = {"id", "text", "expected_response", "acceptable_skus", "acceptable_sku_pages", "constraints", "runs"}
RUN = {"synthetic", "question_id", "start", "repeat", "status", "error", "response_type", "sku", "visited", "claims", "answer_text"}
CLAIM = {"field", "value", "unit", "status", "checked_by", "reason", "passage"}
RESPONSE = {"recommend", "clarify", "no_match"}
RUN_STATUS = {"ok", "parse_error", "api_error"}
CLAIM_STATUS = {"supported", "contradicted", "insufficient", "not_checked"}  # graded: never needs_judge
CHECKED_BY = {"code", "judge", None}


def check(res):
    assert set(res) >= RESULTS and set(res["models"]) == {"answer", "judge"}
    assert set(res["paired"]) == {"wins", "ties", "losses"}
    assert set(res["summary"]) == {"A", "B"}
    for s, side in res["summary"].items():
        assert side is None and s == "B" and res["start_pages"]["B"] is None or set(side) == SIDE
        for k in SIDE - {"not_checked_runs"}:
            if side:
                assert set(side[k]) == METRIC
        if side:
            assert isinstance(side["not_checked_runs"], int)
    for q in res["questions"]:
        assert set(q) == QUESTION and q["expected_response"] in RESPONSE
        assert [p["sku"] for p in q["acceptable_sku_pages"]] == q["acceptable_skus"]
        assert all(set(p) == {"sku", "url"} and (p["url"] is None or isinstance(p["url"], str)) for p in q["acceptable_sku_pages"])
        for c in q["constraints"]:
            assert set(c) - {"op"} == {"field", "value", "unit"} and c.get("op", "eq") in {"eq", "gte", "lte"}
        allowed = {"part_number", "product_type", *(c["field"] for c in q["constraints"])}
        for s, runs in q["runs"].items():
            for r in runs:
                assert set(r) == RUN and r["start"] == s and r["status"] in RUN_STATUS and r["repeat"] >= 1
                assert (r["response_type"] in RESPONSE) == (r["status"] == "ok") and (r["error"] is None) == (r["status"] == "ok")
                assert r["answer_text"] is None or isinstance(r["answer_text"], str) and len(r["answer_text"]) <= 500
                for c in r["claims"]:
                    assert set(c) == CLAIM and c["status"] in CLAIM_STATUS and c["checked_by"] in CHECKED_BY
                    assert c["field"] in allowed
                    assert c["passage"] is None or set(c["passage"]) == {"id", "text", "url"}


def test_fixture_matches_schema():
    for name in ("colson", "seeded-failure"):
        check(json.loads((ROOT / f"frontend/demo/{name}.json").read_text()))


def test_summarize_matches_schema():
    from tests.test_run import CAT, GOOD, PAGES, Q, fake
    from backend.audit.run import answer_question
    runs = [answer_question(Q, "p1", PAGES, ask=fake(GOOD), start=s) for s in "AB"]
    runs.append(answer_question({**Q, "id": "q2"}, "p1", PAGES, ask=fake(None, "api_error", "x"), start="A"))
    graded = grade([Q, {**Q, "id": "q2"}], runs, CAT, PAGES, judge=lambda c, t: "supported")
    meta = {"models": {"answer": "m", "judge": "j"}, "prompt_version": "answer_v1",
            "start_pages": {"A": {"url": "u", "label": "l"}, "B": {"url": "v", "label": "l"}}}
    check(summarize("x.test", "2026-12-11", graded, meta))
