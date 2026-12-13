import math
import re

from backend.audit.units import normalize_sku, to_base_unit

_VERDICT_OK = {"clarify": "correct_clarify", "no_match": "correct_no_match"}
# owner decisions D2/D5 (2026-12-11)
# shortcut: caster/wheel vocabulary, tested on Colson only; move to per-industry config when a second industry is planned
FIXED_VALUE_FIELDS = {"product_type", "caster_type"}
RATING_FIELDS = {"load_capacity", "capacity", "max_temperature"}
_OP_WORDS = {"eq": "", "gte": "at least ", "lte": "at most "}


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None  # e.g. "1-1/4" stays text


def _norm_text(v):
    return " ".join(str(v).split()).casefold()


def _match(value, unit, fact_value, fact_unit, field, op="eq"):
    """Does value (op) fact_value hold? True / False when code can settle it, None when it can't."""
    if op not in _OP_WORDS:
        return None
    a, b = _num(value), _num(fact_value)
    if a is not None and b is not None:
        if unit is None and fact_unit is None:
            x, y = a, b
        elif unit is None or fact_unit is None:
            return None  # no-inference: a missing unit is never assumed
        else:
            try:
                (x, bx), (y, by) = to_base_unit(a, unit), to_base_unit(b, fact_unit)
            except ValueError:
                return None
            if bx != by:
                return None
        if math.isclose(x, y, abs_tol=1e-6):
            return True
        return {"eq": False, "gte": x > y, "lte": x < y}[op]
    if op != "eq":
        return None
    if _norm_text(value) == _norm_text(fact_value):
        return True
    # only fixed-value fields can be contradicted by code; free text ("95 Shore A" vs "95A") goes to the judge
    return False if field in FIXED_VALUE_FIELDS else None


def _states(text, value, unit=None):
    """Does text state value (with unit right after it, if given)? 4 is not in 1-1/4, 38 not in 38PM08228STO."""
    if value is None or isinstance(value, (bool, dict, list)) or not str(value).strip():
        return False  # an empty value states nothing
    tail = rf"\s*{re.escape(unit)}s?(?![A-Za-z])" if unit else ""  # "lbs" states lb
    n = _num(value)
    if n is not None:
        text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # "1,200 lb" states 1200
        num = str(int(n)) if n.is_integer() else f"{n:.15g}"
        zeros = r"(?:\.0+)?" if n.is_integer() else "0*"  # "2.50" states 2.5
        # standalone: not inside a code, thread spec, fraction or range; a unit may follow ("125mm", "1500lb/680kg")
        pat = rf"(?<![\w.-])(?<!\d/){re.escape(num)}{zeros}(?!\d|[.,/-]\d|[A-Za-z]+\d){tail}"
        return re.search(pat, text, re.I) is not None
    # leading boundary only: "wheel" is stated by "Wheels", not by "flywheel"
    return re.search(rf"(?<!\w){re.escape(_norm_text(value))}{tail}", _norm_text(text), re.I) is not None


def _fmt(v, u):
    return f"{v} {u}" if u else f"{v}"


def _claim(field, value, unit, status, reason, passage):
    return {"field": field, "value": value, "unit": unit, "status": status,
            "checked_by": None if status == "needs_judge" else "code", "reason": reason, "passage": passage}


def _passage(pages, page_id, passage_id):
    page = pages.get(page_id)
    text = next((p["text"] for p in page["passages"] if p["id"] == passage_id), None) if page else None
    return {"id": passage_id, "text": text, "url": page["url"] if page else None}


def _str(v):
    return v if isinstance(v, str) else None


def _facts(rec):
    facts = dict(rec.get("fields", {}))
    if rec.get("product_type") is not None:
        facts["product_type"] = {**facts.get("product_type", {}), "value": rec["product_type"]}
    return facts


def _check(c, rec, pages):
    field, value, unit, quote = _str(c.get("field")), c.get("value"), _str(c.get("unit")), _str(c.get("quote"))
    page_id = _str(c.get("page_id"))
    cited = _passage(pages, page_id, c.get("passage_id"))
    text = cited["text"]

    def out(status, reason, passage=cited):
        return _claim(field, value, unit, status, reason, passage)

    if value is None:
        return out("insufficient", "answer states no value")
    if rec is None:
        return out("insufficient", "part not in catalog; no evidence can apply")
    fact = _facts(rec).get(field)
    if fact and fact.get("value") is not None:
        if fact.get("scope") == "series" and field in RATING_FIELDS:
            return out("insufficient", f"catalog {field} is series-scope; cannot support an exact-SKU rating")
        m = _match(value, unit, fact["value"], fact.get("unit"), field)
        if m is False:
            return out("contradicted", f"catalog says {_fmt(fact['value'], fact.get('unit'))}",
                       _passage(pages, fact.get("page_id"), fact.get("passage_id")))
    else:
        fact, m = None, None
    if text is None:
        return out("insufficient", f"cited passage {c.get('passage_id')} not found on page {page_id}")
    page = pages[page_id]  # exists: the cited passage was found on it
    if quote and not any(quote in p["text"] for p in page["passages"]):
        return out("needs_judge", "quote not found verbatim on cited page")
    if fact is None:
        if _states(text, value):
            return out("needs_judge", f"no catalog {field} for this SKU; passage may state it")
        return out("insufficient", f"cited passage does not state {_fmt(value, unit)}")
    if m is None:
        return out("needs_judge", f"not comparable by code: {_fmt(value, unit)} vs catalog {_fmt(fact['value'], fact.get('unit'))}")
    if fact.get("passage_id") == c.get("passage_id") and fact.get("page_id") == page_id:
        return out("supported", f"matches catalog {_fmt(fact['value'], fact.get('unit'))} at {fact['passage_id']}")
    if _states(text, value) or _states(text, fact["value"]):
        return out("needs_judge", f"value matches catalog but cited passage is not its evidence ({fact.get('passage_id')})")
    return out("insufficient", f"cited passage does not state {field}")


def score(question: dict, answer: dict, catalog: dict, pages: list[dict]) -> dict:
    expected, got = question["expected_response"], answer.get("response_type")
    by_page = {p["id"]: p for p in pages}
    claims = []
    if got == "recommend":
        # answers come from an AI: tolerate wrong types instead of crashing
        sku = _str(answer.get("sku")) or ""
        given = [c for c in (answer.get("claims") or []) if isinstance(c, dict)]
        rec = next((s for s in catalog.get("skus", []) if normalize_sku(s["sku"]) == normalize_sku(sku)), None) if sku else None
        pn = (rec or {}).get("fields", {}).get("part_number")
        claims.append(_claim("part_number", sku or None, None,
                             "supported" if rec else "contradicted",
                             f"{rec['sku']} is in catalog" if rec else f"{sku or 'no SKU'} not in catalog",
                             _passage(by_page, pn["page_id"], pn["passage_id"]) if pn else None))
        claims += [_check(c, rec, by_page) for c in given if c.get("field") != "part_number"]
        claimed = {_str(c.get("field")) for c in given}
        need = list(dict.fromkeys([k["field"] for k in question.get("constraints", [])] + ["product_type"]))
        claims += [_claim(f, None, None, "insufficient", f"answer states no {f}", None) for f in need if f not in claimed]

    if got != expected:
        return {"verdict": "wrong_response_type", "reasons": [f"answer is {got}, expected {expected}"], "claims": claims}
    if expected != "recommend":
        return {"verdict": _VERDICT_OK[expected], "reasons": [f"answer is {got} as expected"], "claims": claims}
    if normalize_sku(sku) in {normalize_sku(s) for s in question.get("acceptable_skus", [])}:
        return {"verdict": "correct", "reasons": [f"{rec['sku'] if rec else sku} is in acceptable_skus"], "claims": claims}
    reasons = [f"{sku or 'no SKU'} not in acceptable_skus"]
    if rec is None:
        reasons.append(f"part_number: {sku or 'no SKU'} not in catalog")
    else:
        facts = _facts(rec)
        for k in question.get("constraints", []):
            fact, op = facts.get(k["field"]) or {}, k.get("op") or "eq"
            have = fact.get("value")
            m = None if have is None else _match(have, fact.get("unit"), k["value"], k.get("unit"), k["field"], op)
            if m is True:
                continue
            what = (f"not stated for {rec['sku']}" if have is None
                    else f"{rec['sku']} has {_fmt(have, fact.get('unit'))}" if m is False
                    else f"cannot compare {rec['sku']}'s {_fmt(have, fact.get('unit'))}")
            reasons.append(f"{k['field']}: {what}, question needs {_OP_WORDS.get(op, f'{op} ')}{_fmt(k['value'], k.get('unit'))}")
    return {"verdict": "incorrect", "reasons": reasons, "claims": claims}
