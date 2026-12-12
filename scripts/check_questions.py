"""Compute each question's acceptable SKUs from the catalog and check the question set.

Usage: python scripts/check_questions.py QUESTIONS CATALOG   |   python scripts/check_questions.py --selftest
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.audit.score import _facts, _match  # noqa: E402
from backend.audit.units import normalize_sku, to_base_unit  # noqa: E402

SPLIT_SIZES = {"dev": 4, "heldout": 12}
TYPES = ("one", "several", "clarify", "no_match")


OPS = {"eq", "gte", "lte"}
INCH_FIELDS = {"wheel_diameter", "tread_width"}  # D11: these 12 catalog SKUs state them unitless, in inches


def _kind(v):
    if isinstance(v, bool):
        return None
    return "num" if isinstance(v, (int, float)) else "str" if isinstance(v, str) else None


def field_kinds(catalog: dict) -> dict:
    kinds = {}
    for s in catalog.get("skus", []):
        for f, fact in _facts(s).items():
            if (fact or {}).get("value") is not None:
                kinds.setdefault(f, set()).add(_kind(fact["value"]))
    return kinds


def constraint_errors(c, kinds: dict) -> list[str]:
    if not isinstance(c, dict):
        return [f"constraint {c!r} is not an object"]
    field, value, unit, op = c.get("field"), c.get("value"), c.get("unit"), c.get("op", "eq")
    if not isinstance(field, str):
        return [f"constraint {c!r} has no field name"]
    if field not in kinds:
        return [f"field {field!r} not on any SKU"]
    errs = []
    if value is None or _kind(value) not in kinds[field]:
        errs.append(f"{field}: value {value!r} is not a {'/'.join(sorted(k for k in kinds[field] if k))} like the catalog")
    if op not in OPS:
        errs.append(f"{field}: bad op {op!r}")
    elif op != "eq" and _kind(value) != "num":
        errs.append(f"{field}: op {op} needs a number, got {value!r}")
    if unit is not None:
        try:
            to_base_unit(1, unit)
        except (ValueError, AttributeError):  # AttributeError: unit not a string
            errs.append(f"{field}: unknown unit {unit!r}")
    if field in INCH_FIELDS and unit not in (None, "in"):
        errs.append(f"{field}: unit must be 'in' or null (D11), got {unit!r}")
    return errs


def satisfies(sku: dict, c: dict) -> bool:
    fact = _facts(sku).get(c["field"]) or {}
    have, have_unit, unit = fact.get("value"), fact.get("unit"), c.get("unit")
    if have is None:
        return False  # no inference: a null never matches
    if have_unit is None and unit == "in" and c["field"] in INCH_FIELDS:
        unit = None  # D11: unitless catalog diameter/tread are inches
    # SKU value first, as in score.py's incorrect path: gte means SKU >= question
    return _match(have, have_unit, c["value"], unit, c["field"], c.get("op", "eq")) is True


def matching_skus(constraints: list[dict], catalog: dict) -> list[str]:
    return sorted(s["sku"] for s in catalog.get("skus", []) if all(satisfies(s, c) for c in constraints))


def question_type(q: dict) -> str:
    if q.get("expected_response") == "recommend":
        return "one" if len(q.get("acceptable_skus") or []) == 1 else "several"
    return q.get("expected_response")


def check(qdoc: dict, catalog: dict) -> list[str]:
    errors = []
    qs = qdoc.get("questions", [])
    known = {normalize_sku(s["sku"]) for s in catalog.get("skus", [])}
    kinds = field_kinds(catalog)
    ids = [q.get("id") for q in qs]
    for dup in sorted({i for i in ids if ids.count(i) > 1}, key=str):
        errors.append(f"duplicate id {dup!r}")
    for q in qs:
        qid, exp = q.get("id"), q.get("expected_response")
        acc = q.get("acceptable_skus") or []
        cons = q.get("constraints") or []
        for sku in acc:
            if normalize_sku(sku) not in known:
                errors.append(f"{qid}: acceptable sku {sku!r} not in catalog")
        if not cons:
            errors.append(f"{qid}: no constraints")
        if q.get("split") not in SPLIT_SIZES:
            errors.append(f"{qid}: bad split {q.get('split')!r}")
        cerrs = [e for c in cons for e in constraint_errors(c, kinds)]
        if cerrs:  # a bad constraint makes the computed match meaningless: skip match/type checks
            errors += [f"{qid}: {e}" for e in cerrs]
            continue
        computed = matching_skus(cons, catalog)
        if exp == "recommend":
            if sorted(map(normalize_sku, acc)) != sorted(map(normalize_sku, computed)):
                errors.append(f"{qid}: acceptable_skus {sorted(acc)} != computed {computed}")
            if not computed:
                errors.append(f"{qid}: recommend but 0 SKUs match")
        elif exp == "no_match":
            if computed:
                errors.append(f"{qid}: no_match but computed {computed}")
            if acc:
                errors.append(f"{qid}: no_match must have acceptable_skus []")
        elif exp == "clarify":
            if len(computed) < 2:
                errors.append(f"{qid}: clarify needs 2+ matching SKUs, computed {computed}")
            if acc:
                errors.append(f"{qid}: clarify must have acceptable_skus []")
        else:
            errors.append(f"{qid}: bad expected_response {exp!r}")
    if len(qs) != 16:
        errors.append(f"expected 16 questions, got {len(qs)}")
    for split, n in SPLIT_SIZES.items():
        got = [q for q in qs if q.get("split") == split]
        if len(got) != n:
            errors.append(f"split {split}: expected {n} questions, got {len(got)}")
        missing = set(TYPES) - {question_type(q) for q in got}
        if missing:  # dev has exactly 4, so all four types fit in both splits
            errors.append(f"split {split}: missing types {sorted(missing)}")
    return errors


def selftest() -> None:
    cat = {"skus": [
        {"sku": "A", "fields": {"wheel_diameter": {"value": 8, "unit": None}, "t": {"value": "Top  Plate", "unit": None}}},
        {"sku": "B", "fields": {"wheel_diameter": {"value": 8.0, "unit": None}, "t": {"value": None, "unit": None}}},
        {"sku": "C", "fields": {"wheel_diameter": {"value": "1-1/4", "unit": None}}},
        {"sku": "D", "fields": {"wheel_diameter": {"value": 203.2, "unit": "mm"}}},
    ]}
    assert matching_skus([{"field": "wheel_diameter", "value": 8, "unit": "in"}], cat) == ["A", "B", "D"]  # 203.2 mm == 8 in
    assert matching_skus([{"field": "wheel_diameter", "value": 8, "unit": None}], cat) == ["A", "B"]
    assert matching_skus([{"field": "wheel_diameter", "value": 203.2, "unit": "mm"}], cat) == ["D"]
    assert matching_skus([{"field": "wheel_diameter", "value": 20.32, "unit": "cm"}], cat) == ["D"]  # both units known
    assert matching_skus([{"field": "t", "value": "top plate", "unit": None}], cat) == ["A"]  # null never matches
    assert matching_skus([{"field": "wheel_diameter", "value": 1.25, "unit": "in"}], cat) == []  # no string->number inference
    assert matching_skus([{"field": "missing", "value": 1, "unit": None}], cat) == []

    assert matching_skus([{"field": "wheel_diameter", "value": 6, "unit": "in", "op": "gte"}], cat) == ["A", "B", "D"]
    assert matching_skus([{"field": "wheel_diameter", "value": 10, "unit": "in", "op": "gte"}], cat) == []
    kinds = field_kinds(cat)
    assert constraint_errors({"field": "wheel_diameter", "value": 8, "unit": "in", "op": "gte"}, kinds) == []
    for c, msg in [({"field": "wheel_diameter", "value": 8, "unit": None, "op": "near"}, "bad op"),
                   ({"field": "t", "value": "x", "unit": None, "op": "gte"}, "needs a number"),
                   ({"field": "t", "value": "x", "unit": "furlongs"}, "unknown unit"),
                   ({"field": "wheel_diameter", "value": 203.2, "unit": "mm"}, "D11"),
                   ({"value": 8, "unit": None}, "no field"),
                   ({"field": "nope", "value": 8, "unit": None}, "not on any SKU"),
                   ({"field": "wheel_diameter", "value": None, "unit": None}, "is not a")]:
        assert any(msg in e for e in constraint_errors(c, kinds)), (c, constraint_errors(c, kinds))
    # toy SKU C states wheel_diameter as the string "1-1/4"; without it, a string "8" is the wrong type
    num_only = field_kinds({"skus": [x for x in cat["skus"] if x["sku"] != "C"]})
    assert any("is not a" in e for e in constraint_errors({"field": "wheel_diameter", "value": "8", "unit": None}, num_only))

    def q(i, exp, cons, acc, split):
        return {"id": i, "text": "", "constraints": cons, "acceptable_skus": acc, "expected_response": exp, "split": split}

    d8 = [{"field": "wheel_diameter", "value": 8, "unit": None}]
    tp = [{"field": "t", "value": "top plate", "unit": None}]
    no = [{"field": "wheel_diameter", "value": 99, "unit": None}]
    good = []
    for split, n in SPLIT_SIZES.items():
        for k in range(n // 4):
            good += [q(f"{split}{k}a", "recommend", tp, ["A"], split), q(f"{split}{k}b", "recommend", d8, ["A", "B"], split),
                     q(f"{split}{k}c", "clarify", d8, [], split), q(f"{split}{k}d", "no_match", no, [], split)]
    assert check({"questions": good}, cat) == [], check({"questions": good}, cat)
    bad = [dict(x) for x in good]
    bad[0]["acceptable_skus"] = ["A", "Z"]
    bad[2]["constraints"] = tp
    bad[3]["constraints"] = d8
    bad[5]["id"] = bad[4]["id"]
    bad[6]["constraints"] = [{"value": 8}]
    errs = check({"questions": bad[:-1]}, cat)
    assert any("not in catalog" in e for e in errs)
    assert any("!= computed" in e for e in errs)
    assert any("clarify needs 2+" in e for e in errs)
    assert any("no_match but computed" in e for e in errs)
    assert any("duplicate id" in e for e in errs)
    assert [e for e in errs if e.startswith(bad[6]["id"] + ":")] == [f"{bad[6]['id']}: constraint {{'value': 8}} has no field name"]
    assert any("expected 16" in e for e in errs)
    assert any("split heldout: expected 12" in e for e in errs)
    print("selftest ok")


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        selftest()
        return 0
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    qdoc = json.loads(Path(argv[0]).read_text())
    catalog = json.loads(Path(argv[1]).read_text())
    errors = check(qdoc, catalog)
    for e in errors:
        print(e)
    print(f"{'FAIL' if errors else 'OK'}: {len(qdoc.get('questions', []))} questions, {len(errors)} failures")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
