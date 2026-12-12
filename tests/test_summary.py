from backend.audit.summary import summarize

META = {"models": {"answer": "a", "judge": "j"}, "prompt_version": "answer_v1",
        "start_pages": {"A": {"url": "u", "label": "A"}, "B": {"url": "v", "label": "B"}}}


def claim(status="supported"):
    return {"field": "f", "value": 1, "unit": None, "status": status, "checked_by": "code", "reason": "r", "passage": None}


def run(status="ok", rt="recommend", sku="S-1", claims=None):
    return {"status": status, "response_type": rt if status == "ok" else None, "sku": sku,
            "claims": [claim()] if claims is None else claims}


def q(id, expected, a, b, skus=("S-1",)):
    return {"id": id, "text": "t", "expected_response": expected, "acceptable_skus": list(skus) if expected == "recommend" else [],
            "constraints": [], "runs": {"A": a, "B": b}}


def test_metrics_and_paired():
    g = [q("q1", "recommend", [run()], [run(sku="X")]),                       # A win
         q("q2", "recommend", [run(claims=[claim("insufficient")])], [run(claims=[claim("insufficient")])]),  # tie
         q("q3", "clarify", [run(rt="clarify", sku=None, claims=[])], [run()]),  # A win; B recommends on clarify
         q("q4", "recommend", [run("api_error")], [run()]),                      # loss
         q("q5", "recommend", [run(claims=[claim("not_checked")])], [run()])]    # skipped
    r = summarize("s", "2026-12-11", g, META)
    A, B = r["summary"]["A"], r["summary"]["B"]
    assert A["correct_cited"] == {"num": 1, "den": 3}  # q5 not-checked excluded; q4 error stays in den
    assert A["correct_clarify_or_nomatch"] == {"num": 1, "den": 1}
    assert A["unsupported"] == {"num": 1, "den": 2}  # q1 ok, q2 unsupported; clarify/error/not-checked out
    assert A["errors"] == {"num": 1, "den": 5} and A["not_checked_runs"] == 1
    assert B["correct_cited"] == {"num": 2, "den": 4}
    assert B["unsupported"] == {"num": 2, "den": 5}  # q1 wrong SKU still supported; q2 and q3 count
    assert B["correct_clarify_or_nomatch"] == {"num": 0, "den": 1}
    assert r["paired"] == {"wins": 2, "ties": 1, "losses": 1}
    assert "combined" not in r["summary"]


def test_no_b():
    meta = {**META, "start_pages": {"A": META["start_pages"]["A"], "B": None}}
    r = summarize("s", "d", [q("q1", "recommend", [run()], [])], meta)
    assert r["summary"]["B"] is None and r["paired"] == {"wins": 0, "ties": 0, "losses": 0}
