"""Contract results object from graded questions."""
from backend.audit.units import normalize_sku


def _not_checked(r):
    return any(c["status"] == "not_checked" for c in r["claims"])


def _correct(q, r):
    if r["status"] != "ok":
        return False
    if q["expected_response"] != "recommend":
        return r["response_type"] == q["expected_response"]
    return (r["response_type"] == "recommend" and r["sku"] is not None
            and normalize_sku(r["sku"]) in {normalize_sku(s) for s in q["acceptable_skus"]}
            and bool(r["claims"]) and all(c["status"] == "supported" for c in r["claims"]))


def _side(graded, s):
    rs = [(q, r) for q in graded for r in q["runs"][s]]
    ans = [(q, r) for q, r in rs if q["expected_response"] == "recommend" and not _not_checked(r)]
    other = [(q, r) for q, r in rs if q["expected_response"] != "recommend"]
    rec = [(q, r) for q, r in rs if r["status"] == "ok" and r["response_type"] == "recommend" and not _not_checked(r)]
    bad = lambda q, r: q["expected_response"] != "recommend" or not r["claims"] or any(c["status"] != "supported" for c in r["claims"])
    return {"correct_cited": {"num": sum(_correct(q, r) for q, r in ans), "den": len(ans)},
            "correct_clarify_or_nomatch": {"num": sum(_correct(q, r) for q, r in other), "den": len(other)},
            "unsupported": {"num": sum(bad(q, r) for q, r in rec), "den": len(rec)},
            "errors": {"num": sum(r["status"] != "ok" for _, r in rs), "den": len(rs)},
            "not_checked_runs": sum(_not_checked(r) for _, r in rs)}


def summarize(site, date, graded, meta) -> dict:
    has_b = meta["start_pages"].get("B") is not None
    paired = {"wins": 0, "ties": 0, "losses": 0}
    if has_b:
        for q in graded:
            if any(_not_checked(r) for s in "AB" for r in q["runs"][s]):
                continue
            a, b = (sum(_correct(q, r) for r in q["runs"][s]) for s in "AB")
            paired["wins" if a > b else "losses" if a < b else "ties"] += 1
    return {"synthetic": False, "site": site, "date": date, "models": meta["models"],
            "prompt_version": meta["prompt_version"], "start_pages": meta["start_pages"],
            "summary": {"A": _side(graded, "A"), "B": _side(graded, "B") if has_b else None},
            "paired": paired, "questions": graded}
