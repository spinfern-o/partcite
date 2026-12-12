import json
from pathlib import Path

import pytest

from backend.audit.run import PROMPT, answer_question, grade

ROOT = Path(__file__).resolve().parents[1]
PAGES = [{"id": "p1", "url": "https://x.test/", "title": "T", "links": [],
          "passages": [{"id": "p1_a", "text": "ABC-100 swivel caster, 8 in wheel."},
                       {"id": "p1_b", "text": "ABC-100 operating range -20 to 180 F."},
                       {"id": "p1_c", "text": "Wheel 8 in also available."}]}]
CAT = {"skus": [{"sku": "ABC-100", "product_type": "caster", "fields": {
    "part_number": {"value": "ABC-100", "unit": None, "page_id": "p1", "passage_id": "p1_a"},
    "product_type": {"value": "caster", "unit": None, "page_id": "p1", "passage_id": "p1_a"},
    "wheel_diameter": {"value": 8, "unit": "in", "page_id": "p1", "passage_id": "p1_a"}}}]}
Q = {"id": "q1", "text": "8 in swivel caster?", "expected_response": "recommend", "acceptable_skus": ["ABC-100"],
     "constraints": [{"field": "wheel_diameter", "value": 8, "unit": "in", "op": "eq"}]}
GOOD = {"response_type": "recommend", "sku": "ABC-100", "claims": [
    {"field": "wheel_diameter", "value": 8, "unit": "in", "page_id": "p1", "passage_id": "p1_a", "quote": None},
    {"field": "product_type", "value": "caster", "unit": None, "page_id": "p1", "passage_id": "p1_a", "quote": None},
    {"field": "color", "value": "red", "unit": None, "page_id": "p1", "passage_id": "p1_a", "quote": None}]}


def fake(parsed, status="ok", error=None):
    def ask(provider, model, prompt, version):
        ask.prompt = prompt
        return {"parsed": parsed, "status": status, "error": error}
    return ask


def test_answer_run_shape_and_field_filter():
    r = answer_question(Q, "p1", PAGES, ask=fake(GOOD))
    assert (r["status"], r["response_type"], r["sku"], r["visited"]) == ("ok", "recommend", "ABC-100", ["https://x.test/"])
    assert [c["field"] for c in r["claims"]] == ["wheel_diameter", "product_type"]  # color dropped


def test_errors():
    r = answer_question(Q, "p1", PAGES, ask=fake(None, "api_error", "429"))
    assert (r["status"], r["error"], r["response_type"], r["claims"]) == ("api_error", "429", None, [])
    r = answer_question(Q, "p1", PAGES, ask=fake({"response_type": "maybe"}))
    assert r["status"] == "parse_error" and r["response_type"] is None


def test_answer_prompt_does_not_leak():
    cat = json.loads((ROOT / "data/colson/catalog.json").read_text())
    qs = json.loads((ROOT / "data/colson/questions.json").read_text())["questions"]
    values = {str(f["value"]) for s in cat["skus"] for f in s["fields"].values()
              if isinstance(f.get("value"), str) and len(f["value"]) > 4}
    for q in qs:
        a = fake(GOOD)
        answer_question(q, "e", [{"id": "e", "url": "u", "passages": []}], ask=a)  # empty page: anything left is the template + question
        for hidden in [*q["acceptable_skus"], "acceptable_skus", "expected_response"]:
            assert hidden not in a.prompt
        body = a.prompt
        for c in q["constraints"]:
            body = body.replace(c["field"], "")  # field names are in the prompt by design (D4)
        for v in values:
            assert v in q["text"] or v not in body, v


def graded(answer, judge):
    run = answer_question(Q, "p1", PAGES, ask=fake(answer), start="A")
    return grade([Q], [run], CAT, PAGES, judge=judge)[0]["runs"]["A"][0]


def test_grade_code_only_never_calls_judge():
    def boom(*a):
        raise AssertionError("judge called")
    r = graded(GOOD, boom)
    assert {c["status"] for c in r["claims"] if c["field"] != "product_type"} == {"supported"}


def test_grade_judge_only_for_needs_judge():
    ans = {**GOOD, "claims": [{"field": "wheel_diameter", "value": 8, "unit": "in", "page_id": "p1",
                               "passage_id": "p1_c", "quote": None}]}  # right value, not its evidence passage
    seen = []
    r = graded(ans, lambda c, t: seen.append(t) or "supported")
    assert len(seen) <= 1
    for c in r["claims"]:
        assert c["status"] != "needs_judge"
        assert c["checked_by"] == ("judge" if c["reason"].startswith("judge") else "code")


def test_grade_judge_unavailable_and_cap():
    ans = {**GOOD, "claims": [{"field": "wheel_diameter", "value": 8, "unit": "in", "page_id": "p1",
                               "passage_id": "p1_c", "quote": None}]}
    r = graded(ans, lambda c, t: "not_checked")
    nc = [c for c in r["claims"] if c["status"] == "not_checked"]
    assert all(c["checked_by"] is None for c in nc) and nc
    run = answer_question(Q, "p1", PAGES, ask=fake(ans))
    r = grade([Q], [run], CAT, PAGES, judge=lambda c, t: "supported", max_judge=0)[0]["runs"]["A"][0]
    assert any(c["reason"] == "judge call cap reached" for c in r["claims"])


def test_errored_run_bypasses_score():
    run = answer_question(Q, "p1", PAGES, ask=fake(None, "api_error", "boom"))
    out = grade([Q], [run], CAT, PAGES)[0]["runs"]["A"][0]
    assert out["status"] == "api_error" and out["claims"] == []


def test_unhashable_model_output():
    for bad in ([], {}, ["recommend"]):
        r = answer_question(Q, "p1", PAGES, ask=fake({"response_type": bad}))
        assert r["status"] == "parse_error"
    r = answer_question(Q, "p1", PAGES, ask=fake({**GOOD, "claims": [{"field": ["x"]}, {"field": {}}, {"field": "wheel_diameter"}]}))
    assert [c["field"] for c in r["claims"]] == ["wheel_diameter"]


def test_constraint_without_field():
    q = {**Q, "constraints": [{"value": 1}, *Q["constraints"]]}
    assert answer_question(q, "p1", PAGES, ask=fake(GOOD))["status"] == "ok"


def test_unknown_start_page_makes_no_call():
    def boom(*a):
        raise AssertionError("ask called")
    r = answer_question(Q, "nope", PAGES, ask=boom)
    assert (r["status"], r["error"], r["claims"], r["visited"]) == ("api_error", "start page not in snapshot", [], [])


def test_token_in_question_not_expanded():
    a = fake(GOOD)
    answer_question({**Q, "text": "{passages} {fields}"}, "p1", PAGES, ask=a)
    assert a.prompt.count("ABC-100 swivel caster") == 1


def test_template_has_no_catalog_value():
    cat = json.loads((ROOT / "data/colson/catalog.json").read_text())
    for s in cat["skus"]:
        for v in [s["sku"], *(f.get("value") for f in s["fields"].values())]:
            if isinstance(v, str):
                assert v not in PROMPT, v


def test_grade_shape_problems():
    ok = answer_question(Q, "p1", PAGES, ask=fake(GOOD))
    g = grade([Q], [ok, {**ok, "start": "Z"}], CAT, PAGES, judge=lambda c, t: "supported")
    assert len(g[0]["runs"]["A"]) == 1 and g[0]["runs"]["B"] == []
    with pytest.raises(ValueError):
        grade([Q], [{**ok, "question_id": "ghost"}], CAT, PAGES)
