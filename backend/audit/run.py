"""One answer run, and grading of runs (code first, judge only for needs_judge)."""
import re
from pathlib import Path

from backend.audit.judge import judge_claim
from backend.audit.llm import GEMINI_MODEL, ask
from backend.audit.retrieve import retrieve
from backend.audit.score import score
from backend.audit.units import normalize_sku

PROMPT_VERSION = "answer_v3"
PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.txt").read_text()
TYPES = {"recommend", "clarify", "no_match"}
MAX_JUDGE = 10  # owner F5: judge calls per grade


def answer_question(question: dict, start_page_id: str, pages: list[dict], ask=ask, start="A", repeat=1) -> dict:
    got = retrieve(question["text"], start_page_id, pages)
    page_of = {q["id"]: p["id"] for p in pages for q in p.get("passages", [])}
    by_id = {p["id"]: p["url"] for p in pages}
    fields = list(dict.fromkeys(f for c in question.get("constraints", []) if isinstance(f := c.get("field"), str) and f != "product_type"))
    shown = "\n".join(f"[page_id={page_of.get(p['id'])} passage_id={p['id']}] {p['text']}" for p in got["passages"])
    vals = {"fields": ", ".join(fields) or "none", "question": question["text"], "passages": shown}
    prompt = re.sub(r"\{(fields|question|passages)\}", lambda m: vals[m[1]], PROMPT)  # one pass: no token in the question or a page is expanded
    run = {"synthetic": False, "question_id": question["id"], "start": start, "repeat": repeat, "status": "api_error",
           "error": "start page not in snapshot", "response_type": None, "sku": None, "visited": [], "claims": [], "answer_text": None}
    if not got["visited"]:
        return run  # no model call
    out = ask("gemini", GEMINI_MODEL, prompt, PROMPT_VERSION)
    run.update(status=out["status"], error=out.get("error"), visited=[by_id[i] for i in got["visited"]])
    parsed = out.get("parsed")
    if run["status"] == "ok" and (not isinstance(parsed.get("response_type"), str) or parsed["response_type"] not in TYPES):
        run.update(status="parse_error", error="answer has no valid response_type")
    if run["status"] != "ok":
        return run
    said = parsed.get("answer")
    said = said.strip() if isinstance(said, str) else ""
    run["answer_text"] = (said if len(said) <= 500 else said[:499] + "…") or None
    allowed = {"part_number", "product_type", *fields}
    claims = parsed.get("claims")
    run.update(response_type=parsed["response_type"], sku=parsed.get("sku") if isinstance(parsed.get("sku"), str) else None,
               claims=[c for c in claims if isinstance(c, dict) and isinstance(c.get("field"), str) and c["field"] in allowed] if isinstance(claims, list) else [])
    return run


def _grade_run(q, run, catalog, pages, judge, budget):
    run = {**run, "answer_text": run.get("answer_text")}  # runs stored before D72 lack the key
    if run["status"] != "ok":
        return run  # errored runs bypass score()
    claims = score(q, run, catalog, pages)["claims"]
    for c in claims:
        if c["status"] != "needs_judge":
            continue
        text = (c["passage"] or {}).get("text")
        if text is None:
            c.update(status="insufficient", checked_by="code", reason="no cited passage text")
        elif budget[0] <= 0:
            c.update(status="not_checked", checked_by=None, reason="judge call cap reached")
        else:
            budget[0] -= 1
            v = judge(c, text)
            c.update(status=v, checked_by=None if v == "not_checked" else "judge",
                     reason="judge unavailable" if v == "not_checked" else f"judge: {v}")
    return {**run, "claims": claims}


def sku_pages(skus, catalog, pages) -> list[dict]:
    """D72: where code verified each part number (its catalog part_number page); url None when SKU or page is unknown."""
    url = {p["id"]: p["url"] for p in pages}
    rec = {normalize_sku(s["sku"]): s for s in catalog.get("skus", [])}
    return [{"sku": k, "url": url.get(((rec.get(normalize_sku(k)) or {}).get("fields", {}).get("part_number") or {}).get("page_id"))} for k in skus]


def grade(questions, runs, catalog, pages, judge=judge_claim, max_judge=MAX_JUDGE) -> list[dict]:
    budget, graded = [max_judge], []
    unknown = {r["question_id"] for r in runs} - {q["id"] for q in questions}
    if unknown:  # surfaced, not dropped: errors would be undercounted
        raise ValueError(f"runs for unknown question ids: {sorted(map(str, unknown))}")
    for q in questions:
        by_start = {"A": [], "B": []}
        for r in runs:
            if r["question_id"] == q["id"] and r["start"] in by_start:  # unknown start: skipped
                by_start[r["start"]].append(_grade_run(q, r, catalog, pages, judge, budget))
        graded.append({"id": q["id"], "text": q["text"], "expected_response": q["expected_response"],
                       "acceptable_skus": q["acceptable_skus"], "acceptable_sku_pages": sku_pages(q["acceptable_skus"], catalog, pages), "constraints": q["constraints"], "runs": by_start})
    return graded
