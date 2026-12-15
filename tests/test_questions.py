import json
import subprocess
from pathlib import Path

import pytest

from backend.audit.llm import GEMINI_MODEL
from backend.audit.questions import _consistent, _complete, _only_minor_differences, _specs, _template, _verify, acceptable_skus, draft_questions
from backend.audit.score import RATING_FIELDS

DATA = Path(__file__).resolve().parent.parent / "data" / "colson"
CATALOG = json.loads((DATA / "catalog.json").read_text())
QUESTIONS = json.loads((DATA / "questions.json").read_text())["questions"]
# data/colson/README.md, decider D11: the 12 baseline SKUs state diameter and tread unitless, in inches
COLSON_UNITS = {"wheel_diameter": "in", "tread_width": "in"}


@pytest.mark.parametrize("q", [q for q in QUESTIONS if q["split"] == "heldout"], ids=lambda q: q["id"])
def test_acceptable_skus_reproduces_owner_heldout(q):
    got = acceptable_skus(q["constraints"], CATALOG, COLSON_UNITS)
    if q["expected_response"] == "clarify":
        assert len(got) >= 2
    else:
        assert sorted(got) == sorted(q["acceptable_skus"])


def test_no_unit_assumed_without_assume_units():
    cons = [{"field": "wheel_diameter", "value": 12, "unit": "in"}]
    assert acceptable_skus(cons, CATALOG) == []
    assert acceptable_skus(cons, CATALOG, COLSON_UNITS) == ["7.00012.459.2"]


def test_ops_and_unit_conversion():
    cat = {"skus": [
        {"sku": "A", "product_type": "wheel", "fields": {"wheel_diameter": {"value": 8, "unit": None}}},
        {"sku": "B", "product_type": "wheel", "fields": {"wheel_diameter": {"value": 203.2, "unit": "mm"}}},
        {"sku": "C", "product_type": "wheel", "fields": {"wheel_diameter": {"value": "1-1/4", "unit": None}}},
        {"sku": "D", "product_type": "caster", "fields": {"wheel_diameter": {"value": None, "unit": None}}},
    ]}
    d = {"field": "wheel_diameter", "value": 6, "unit": "in"}
    assert acceptable_skus([d], cat) == []
    assert acceptable_skus([{**d, "op": "gte"}], cat) == ["B"]
    assert acceptable_skus([{**d, "op": "gte"}], cat, {"wheel_diameter": "in"}) == ["A", "B"]
    assert acceptable_skus([{**d, "op": "lte"}], cat, {"wheel_diameter": "in"}) == []
    assert acceptable_skus([{**d, "op": "near"}], cat, {"wheel_diameter": "in"}) == []  # uncomparable
    assert acceptable_skus([{"field": "product_type", "value": "Wheel", "unit": None}], cat) == ["A", "B", "C"]
    assert acceptable_skus([{"field": "colour", "value": "red", "unit": None}], cat) == []


def fake_ask(parsed, status="ok", calls=None):
    def ask(provider, model, prompt, prompt_version, client=None):
        if calls is not None:
            calls.append((provider, model, prompt, prompt_version))
        return {"raw": "x", "parsed": parsed, "status": status, "error": None, "model": model, "prompt_version": prompt_version}
    return ask


FAIL = fake_ask(None, status="api_error")


def _wheel(sku, pt="wheel", **f):
    return {"sku": sku, "product_type": pt, "fields": {"part_number": {"value": sku, "unit": None},
                                                       **{k: {"value": v, "unit": None} for k, v in f.items()}}}


# small synthetic site: every question type is possible
SYN = {"skus": [
    _wheel("W-1004", series="Blue", wheel_diameter=4, tread_width=2, hardness="85A", capacity=500),
    _wheel("W-1005", series="Blue", wheel_diameter=5, tread_width=2, capacity=600),
    _wheel("W-2004", series="Red", wheel_diameter=4, tread_width=2, hardness="90A"),
    _wheel("W-2008", series="Red", wheel_diameter=8, tread_width=2),
    _wheel("W-2083", series="Red", wheel_diameter=8, tread_width=3),
    _wheel("C-0801", "caster", series="Grey", wheel_diameter=8, tread_width=2, fastening_type="Top Plate Swivel", swivel_lock="L"),
    _wheel("C-0802", "caster", series="Grey", wheel_diameter=8, tread_width=2, fastening_type="Top Plate Rigid"),
]}
T9C = json.loads((Path(__file__).resolve().parent / "fixtures" / "colson_t9c_catalog.json").read_text())  # copy of live audit #3's catalog
SIZE_WAIVER, SWIVEL_WAIVER = {"wheel_diameter", "tread_width"}, {"fastening_type", "caster_type"}


def _waived(text):
    t = text.lower()
    return (SIZE_WAIVER if "any size" in t else set()) | (SWIVEL_WAIVER if "swivel or rigid" in t else set())


def _check_keys(out, cat):
    for x in out:
        cons, m = x["constraints"], acceptable_skus(x["constraints"], cat)
        assert not {c["field"] for c in cons} & (RATING_FIELDS | {"part_number"})
        assert _consistent(x["expected_response"], m, cons, cat)
        if x["expected_response"] == "recommend":
            assert x["acceptable_skus"] == m
            if len(m) > 1:  # several: differences are minor or waived in the text
                assert _only_minor_differences(m, cat, _waived(x["text"]))
        else:
            assert x["acceptable_skus"] == []
        if x["expected_response"] == "clarify":
            assert not _only_minor_differences(m, cat, _waived(x["text"]))


def _kind(x):
    return "several" if x["expected_response"] == "recommend" and len(x["acceptable_skus"]) > 1 else x["expected_response"]


def test_builder_answer_keys_exact_on_synthetic_catalog():
    out = draft_questions(SYN, ask=FAIL)
    _check_keys(out, SYN)
    assert {_kind(x) for x in out} == {"recommend", "several", "clarify", "no_match"}
    assert len({x["id"] for x in out}) == len(out)
    assert any(_waived(x["text"]) for x in out if _kind(x) == "several")  # a waived several group exists here


def test_builder_is_deterministic():
    shuffled = {"skus": list(reversed(SYN["skus"]))}
    assert draft_questions(SYN, ask=FAIL) == draft_questions(SYN, ask=FAIL) == draft_questions(shuffled, ask=FAIL)


def test_one_gemini_call_without_part_numbers():
    calls = []
    draft_questions(SYN, ask=fake_ask({"questions": []}, calls=calls))
    assert len(calls) == 1 and calls[0][:2] == ("gemini", GEMINI_MODEL) and calls[0][3] == "questions_v2"
    assert not any(s["sku"] in calls[0][2] for s in SYN["skus"])


def test_rewrite_used_only_when_it_passes_verification():
    base = draft_questions(SYN, ask=FAIL)
    by = {x["id"]: x for x in base}
    good, drop, pn, extra = base[0]["id"], base[1]["id"], base[2]["id"], base[3]["id"]
    clar = next(x["id"] for x in base if x["expected_response"] == "clarify")
    rewrites = {good: "Hi! " + by[good]["text"],
                drop: "Can you suggest something?",
                pn: by[pn]["text"] + " Something like W-2008?",
                extra: by[extra]["text"] + " It must be 11 wide.",
                clar: by[clar]["text"].replace("What would you recommend?", "Can you list all the options?")}
    out = draft_questions(SYN, ask=fake_ask({"questions": [{"id": k, "text": v} for k, v in rewrites.items()] + ["junk"]}))
    texts = {x["id"]: x["text"] for x in out}
    assert texts[good] == rewrites[good]
    for i in (drop, pn, extra, clar):
        assert texts[i] == by[i]["text"]  # template fallback
    assert [{k: v for k, v in x.items() if k != "text"} for x in out] == [{k: v for k, v in x.items() if k != "text"} for x in base]


def test_rewrite_cannot_add_or_drop_a_waiver():
    base = draft_questions(SYN, ask=FAIL)
    sev = next(x for x in base if _waived(x["text"]))
    clar = next(x for x in base if x["expected_response"] == "clarify")
    bad = [{"id": sev["id"], "text": sev["text"].replace("Any size is fine.", "").replace("Swivel or rigid is fine.", "")},
           {"id": clar["id"], "text": clar["text"] + " Any size is fine."}]
    out = {x["id"]: x["text"] for x in draft_questions(SYN, ask=fake_ask({"questions": bad}))}
    assert out[sev["id"]] == sev["text"] and out[clar["id"]] == clar["text"]


def test_templates_pass_verification():
    for spec in _specs(T9C, 12) + _specs(SYN, 12):
        assert _verify(_template(spec), spec, T9C if spec in _specs(T9C, 12) else SYN)


@pytest.mark.parametrize("ask", [FAIL, fake_ask(None, status="parse_error"), fake_ask({"qs": []}), fake_ask({"questions": {"a": 1}})])
def test_ai_failure_gives_twelve_template_questions(ask):
    out = draft_questions(T9C, ask=ask)
    assert len(out) == 12
    _check_keys(out, T9C)


def test_real_t9c_catalog_mix_and_keys():
    templates = draft_questions(T9C, ask=FAIL)
    echoed = draft_questions(T9C, ask=fake_ask({"questions": [{"id": x["id"], "text": x["text"]} for x in templates]}))
    assert echoed == templates and len(echoed) == 12
    _check_keys(echoed, T9C)
    kinds = [_kind(x) for x in echoed]
    assert {k: kinds.count(k) for k in set(kinds)} == {"recommend": 3, "several": 3, "clarify": 3, "no_match": 3}


def test_empty_catalog_gives_no_questions_and_no_call():
    calls = []
    assert draft_questions({"skus": []}, ask=fake_ask({"questions": []}, calls=calls)) == [] and calls == []


def test_owner_signed_questions_untouched():
    if subprocess.run(["git", "rev-parse"], cwd=DATA, capture_output=True).returncode != 0:
        pytest.skip("not a git checkout")
    r = subprocess.run(["git", "status", "--porcelain", "--", "data/colson/questions.json"], cwd=DATA.parent.parent,
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == ""


# each held-out no_match next to a near variant whose size the catalog has: breaks if numeric compare breaks
NEAR = {"q_ho_10": ("wheel_diameter", 12), "q_ho_11": ("wheel_diameter", 8), "q_ho_12": ("tread_width", 2)}


@pytest.mark.parametrize("qid", sorted(NEAR))
def test_heldout_no_match_has_a_matching_near_variant(qid):
    q = next(x for x in QUESTIONS if x["id"] == qid)
    field, value = NEAR[qid]
    near = [{**c, "value": value} if c["field"] == field else c for c in q["constraints"]]
    assert near != q["constraints"]
    assert acceptable_skus(q["constraints"], CATALOG, COLSON_UNITS) == []
    assert len(acceptable_skus(near, CATALOG, COLSON_UNITS)) >= 1


def _wheels(*recs):
    return {"skus": [_wheel(sku, **f) for sku, f in recs]}


def test_minor_only_group_is_several_not_clarify():  # D34
    cat = _wheels(("A-001", dict(series="S1", hardness=70, wheel_diameter=8)), ("B-001", dict(series="S2", hardness=80, wheel_diameter=8)))
    assert _only_minor_differences(["A-001", "B-001"], cat)
    assert not any(x["expected_response"] == "clarify" for x in draft_questions(cat, ask=FAIL))


def test_basic_difference_is_clarify_or_waived():
    cat = _wheels(("A-001", dict(series="S1", wheel_diameter=8)), ("B-001", dict(series="S1", wheel_diameter=6)))
    assert not _only_minor_differences(["A-001", "B-001"], cat)
    assert _only_minor_differences(["A-001", "B-001"], cat, {"wheel_diameter"})


def _c(field, value, unit=None):
    return {"field": field, "value": value, "unit": unit, "op": "eq"}


Q6 = {"kind": "several", "constraints": [_c("product_type", "wheel"), _c("wheel_diameter", 10)], "waivers": []}
Q2 = {"kind": "several", "constraints": [_c("product_type", "caster"), _c("wheel_diameter", 8)], "waivers": []}
SWIVEL = {"kind": "several", "constraints": [_c("product_type", "caster")], "waivers": ["swivel or rigid"]}
Q6_OK = "I need a wheel with wheel diameter 10. What would you recommend?"


@pytest.mark.parametrize("spec,text", [
    (Q6, "I need a wheel with wheel diameter 10 mm. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 cm. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 foot. What would you recommend?"),
    (Q6, "I need a 10 inch wheel. What would you recommend?"),  # unit null: no unit word (owner, item 5)
    (Q6, 'I need a wheel with wheel diameter 10". What would you recommend?'),
    (Q6, "I need a heavy duty wheel with wheel diameter 10. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 for robots. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 rated for high temperatures. What would you recommend?"),
    (Q6, "I need a polyurethane wheel with wheel diameter 10. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 and a roller bearing. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 that holds a ton. What would you recommend?"),
    (Q6, "I need a Maroon wheel with wheel diameter 10. What would you recommend?"),
    (Q6, "I need an orange wheel with wheel diameter 10. What would you recommend?"),
    (Q6, "I need a wheel, not wheel diameter 10. What would you recommend?"),
    (Q2, "I need a rigid caster with wheel diameter 8. What would you recommend?"),
    (Q2, "I need a caster with wheel diameter 8 with a lock. What would you recommend?"),
    (Q2, "I need a caster with wheel diameter 8 and a brake. What would you recommend?"),
    (Q2, "I need a caster with wheel diameter 8 and a toe guard. What would you recommend?"),
    (Q2, "I need a caster with wheel diameter 8 and a stem. What would you recommend?"),
    (SWIVEL, "I need a caster. Swivel or rigid is not fine, swivel only."),
    (Q6, "Which wheel diameter 10 wheels are available?"),
    (Q6, "What are my options for a wheel with wheel diameter 10?"),
    (Q6, "Show me your wheel with wheel diameter 10."),
    (Q6, "Show me your 8 inch wheels"),
])
def test_verify_rejects_reviewer_probes(spec, text):
    assert not _verify(text, spec, T9C)


def test_verify_accepts_plain_rewrites_and_inch_only_for_unit_in():
    assert _verify(Q6_OK, Q6, T9C)
    assert _verify("I need a caster, swivel or rigid is fine. What would you recommend?", SWIVEL, T9C)
    q_in = {**Q6, "constraints": [_c("product_type", "wheel"), _c("wheel_diameter", 10, "in")]}
    assert _verify("I need a 10 inch wheel. What would you recommend?", q_in, T9C)
    assert _verify('I need a 10" wheel. What would you recommend?', q_in, T9C)


def test_templates_have_no_unit_word_when_unit_is_null():
    for x in draft_questions(T9C, ask=FAIL):
        assert not {"inch", "inches", "in"} & set(x["text"].lower().replace(".", " ").replace("?", " ").split())


# reviewer I1: unitless 8 and 10 next to a 9 "in": code can't compare C with the others
REV = {"skus": [{"sku": sku, "product_type": "wheel", "fields": {"wheel_diameter": {"value": v, "unit": u}}}
                for sku, v, u in [("A-001", 8, None), ("B-001", 10, None), ("C-001", 9, "in")]]}


def test_no_key_leaves_out_a_sku_code_cannot_compare():
    out = draft_questions(REV, ask=FAIL)
    assert not [x for x in out if x["expected_response"] == "no_match"]
    assert not [x for x in out if x["expected_response"] == "recommend" and "C-001" not in x["acceptable_skus"]]


def test_null_field_does_not_shrink_a_key():
    cons = [_c("product_type", "caster"), _c("wheel_diameter", 8), _c("caster_type", "swivel")]
    m = acceptable_skus(cons, T9C)
    assert 1 <= len(m) < 22 and not _complete(cons, m, T9C)  # the casters with null caster_type might be swivel too
    assert all(_complete(x["constraints"], x["matches"], T9C) for x in _specs(T9C, 200) if x["kind"] != "clarify")


Q1 = {"kind": "one", "constraints": [_c("product_type", "wheel"), _c("series", "CG-MAX Maroon"), _c("wheel_diameter", 10)], "waivers": []}
PLATE = {"kind": "several", "constraints": [_c("product_type", "caster"), _c("fastening_type", "Top Plate Swivel"),
                                          _c("wheel_type", "PM - Round Polyurethane (Aluminum Core)")], "waivers": []}
SIZES = {"kind": "one", "constraints": [_c("product_type", "wheel"), _c("wheel_diameter", 8), _c("tread_width", 2)], "waivers": []}


@pytest.mark.parametrize("spec,text", [
    (Q1, "I need a CG-MAX Maroon wheel with max wheel diameter 10. What would you recommend?"),
    (SWIVEL, "I need a rigid caster, swivel or rigid is fine. What would you recommend?"),
    (SWIVEL, "I need a caster, swivel or rigid is fine, rigid is best. What would you recommend?"),
    (SWIVEL, "I need a swivel caster, swivel or rigid is fine. What would you recommend?"),
    (PLATE, "I need a round caster, Top Plate Swivel, PM - Round Polyurethane (Aluminum Core), with an aluminum plate."),
    (SIZES, "I need a wheel with wheel diameter 2 and tread width 8. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10'. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10+. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter >10. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter ~10. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10%. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 m. What would you recommend?"),
    (Q6, "I need a wheel with wheel diameter 10 d. What would you recommend?"),
])
def test_verify_rejects_reused_words_and_symbols(spec, text):
    assert not _verify(text, spec, T9C)


def test_verify_accepts_contractions_and_value_words():
    assert _verify("I'm looking for a CG-MAX Maroon wheel with wheel diameter 10. What's best?", Q1, T9C)
    assert _verify("I need a wheel with wheel diameter 8 and tread width 2. What would you recommend?", SIZES, T9C)


def test_rejected_rewrite_is_logged(caplog):
    base = draft_questions(SYN, ask=FAIL)
    with caplog.at_level("DEBUG", logger="backend.audit.questions"):
        draft_questions(SYN, ask=fake_ask({"questions": [{"id": base[0]["id"], "text": "Something heavy duty?"}]}))
    assert any(base[0]["id"] in r.getMessage() and "rejected" in r.getMessage() for r in caplog.records)


def test_size_field_with_only_text_values_in_one_unit_does_not_crash():  # review B2
    cat = {"skus": [{"sku": "A-1", "product_type": "wheel", "fields": {"hardness": {"value": 95, "unit": "Shore A"}}},
                    {"sku": "B-2", "product_type": "wheel", "fields": {"hardness": {"value": "Soft", "unit": None}}}]}
    out = draft_questions(cat, ask=FAIL)
    _check_keys(out, cat)


def test_large_catalog_builds_in_time():
    import time
    skus = [{"sku": f"P-{i:04d}", "product_type": f"type{i % 4}", "fields": {
        **{f"f{j:02d}": {"value": (i * 7 + j) % 23, "unit": "mm"} for j in range(8)},
        **{f"t{j:02d}": {"value": f"v{(i + j) % 5}", "unit": None} for j in range(7)}}} for i in range(200)]
    t0 = time.monotonic()
    out = draft_questions({"skus": skus}, ask=FAIL)
    assert time.monotonic() - t0 < 20 and len(out) == 12


def test_product_type_alone_is_never_a_question():  # Hamilton: 1 SKU whose only other field is a rating
    cat = {"skus": [{"sku": "C-1", "product_type": "caster", "fields": {
        "part_number": {"value": "C-1", "unit": None}, "load_capacity": {"value": 500, "unit": "lb"}}}]}
    calls = []
    assert draft_questions(cat, ask=fake_ask({"questions": []}, calls=calls)) == [] and calls == []
    for c in (SYN, T9C):
        assert all({x["field"] for x in q["constraints"]} - {"product_type"} for q in draft_questions(c, n=48, ask=FAIL))


# D87: part numbers written on the crawled pages that the catalog left out (seen on a live caster site: the catalog held far fewer than the pages listed)
from backend.audit.questions import unlisted_parts  # noqa: E402

D87_CAT = {"skus": [
    {"sku": "QX-CIR-0525", "product_type": "caster", "fields": {"wheel_diameter": {"value": 5, "unit": None}, "wheel_type": {"value": "Cast Iron", "unit": None}}},
    {"sku": "QX-CIR-0625", "product_type": "caster", "fields": {"wheel_diameter": {"value": 6, "unit": None}, "wheel_type": {"value": "Cast Iron", "unit": None}}}]}
D87_PAGES = [{"id": "page_001", "url": "https://x.test/qx", "title": "QX Series Casters", "passages": [
    {"id": "page_001_p0", "text": "QX Series Casters"},
    {"id": "page_001_p1", "text": "WHEEL DIAMETER | WHEEL TYPE | ROLLER BEARING | TAPERED BEARING"},
    {"id": "page_001_p2", "text": "5\" | Cast Iron | QX-CIR-0525 | QX-CIT-0525"},
    {"id": "page_001_p3", "text": "6\" | Cast Iron | QX-CIR-0625"},
    {"id": "page_001_p4", "text": "8\" | Rubber | QX-RBT-0820"}]}]


def test_unlisted_parts_are_codes_shaped_like_catalog_skus():
    assert set(unlisted_parts(D87_CAT, D87_PAGES)) == {"QX-CIT-0525", "QX-RBT-0820"}
    cat = {"skus": [{"sku": "AX0622808", "product_type": "wheel", "fields": {}}]}
    page = [{"id": "p", "url": "u", "passages": [{"id": "p_p0", "text": "Threaded stem (TS22) fits AX0622808 and AX0822808, 2026-12-14"}]}]
    assert set(unlisted_parts(cat, page)) == {"AX0822808"}  # TS22 is shorter than any catalog SKU of its shape


def test_unlisted_part_in_a_matching_row_blocks_the_key():
    def keys(qs):
        return {(tuple((c["field"], c["value"]) for c in q["constraints"]), q["expected_response"], tuple(q["acceptable_skus"])) for q in qs}
    before = keys(draft_questions(D87_CAT, ask=FAIL))
    after = keys(draft_questions(D87_CAT, ask=FAIL, pages=D87_PAGES))
    five = lambda ks: [k for k in ks if ("wheel_diameter", 5) in k[0] and k[1] != "clarify"]
    assert five(before) and not five(after)  # QX-CIT-0525 shares the 5" Cast Iron row: a one-part key would leave it out
    assert (( ("product_type", "caster"), ("wheel_diameter", 6)), "recommend", ("QX-CIR-0625",)) in after  # no left-out part's passages state 6
    _check_keys(draft_questions(D87_CAT, ask=FAIL, pages=D87_PAGES), D87_CAT)


def test_owner_baseline_has_no_unlisted_parts():
    pages = json.loads((DATA / "pages.json").read_text())
    assert unlisted_parts(CATALOG, pages) == {}
    assert draft_questions(CATALOG, ask=FAIL, pages=pages) == draft_questions(CATALOG, ask=FAIL)


def test_unlisted_part_under_a_heading_that_states_the_value_blocks_the_key():
    pages = [{"id": "page_002", "url": "https://x.test/h", "title": "QX", "passages": [
        {"id": "page_002_p0", "text": "QX 5\" Casters"}, {"id": "page_002_p1", "text": "Cast Iron | QX-CIH-0000"}]}]
    assert not [q for q in draft_questions(D87_CAT, ask=FAIL, pages=pages) if q["expected_response"] != "clarify"
                and ("wheel_diameter", 5) in [(c["field"], c["value"]) for c in q["constraints"]]]


# D87b: values next to a unit are not part numbers, and site-wide text (on most pages) lends a code no page evidence
def _d87b_site(sections, footer):
    pages = []
    for i, (title, rows) in enumerate(sections, 1):
        texts = [title, "Diameter | Capacity | Wheel | Part", *rows, footer]
        pages.append({"id": f"page_{i:03d}", "url": f"https://x.test/{i}", "title": title,
                      "passages": [{"id": f"page_{i:03d}_p{j}", "text": t} for j, t in enumerate(texts)]})
    return pages


def _d87b_cat(*skus):
    return {"skus": [{"sku": s, "product_type": "caster", "fields": {"wheel_diameter": {"value": d, "unit": None},
                                                                    "wheel_type": {"value": w, "unit": None}}} for s, d, w in skus]}


def test_all_digit_catalog_ignores_values_with_units_and_a_footer_zip():
    cat = _d87b_cat(("40120", 4, "Rubber"), ("40121", 4, "Poly"), ("50120", 5, "Rubber"), ("50121", 5, "Poly"))
    pages = _d87b_site([("4 inch Casters", ['4" | 10000 lbs | Rubber | 40120', '4" | 10000 lbs | Poly | 40121']),
                        ("5 inch Casters", ['5" | 10000 lbs | Rubber | 50120', '5" | 10000 lbs | Poly | 50121']),
                        ("Contact", [])], "Casters made in Grand Rapids, MI 49503")
    assert set(unlisted_parts(cat, pages)) == {"49503"}  # 10000 is followed by lbs
    assert draft_questions(cat, ask=FAIL, pages=pages) == draft_questions(cat, ask=FAIL)


def test_sitewide_code_is_judged_by_its_own_passage_only():
    cat = _d87b_cat(("RW4250", 4, "Rubber"), ("RW4260", 4, "Poly"), ("RW5250", 5, "Rubber"), ("RW5260", 5, "Poly"))
    sections = [('Rubber Casters, 4" and 5"', ['4" | 900 | Rubber | RW4250', '5" | 900 | Rubber | RW5250']),
                ('Poly Casters, 4" and 5"', ['4" | 900 | Poly | RW4260', '5" | 900 | Poly | RW5260']), ("About", [])]
    iso = _d87b_site(sections, "ISO9001 certified since 1998")
    assert set(unlisted_parts(cat, iso)) == {"ISO9001"}
    assert draft_questions(cat, ask=FAIL, pages=iso) == draft_questions(cat, ask=FAIL)  # the page headings don't describe a footer code
    featured = _d87b_site(sections, 'Featured: RW4270 4" Rubber caster')  # site-wide, but its own passage states the values
    assert not [q for q in draft_questions(cat, ask=FAIL, pages=featured) if q["expected_response"] != "clarify"
                and {("wheel_diameter", 4), ("wheel_type", "Rubber")} <= {(c["field"], c["value"]) for c in q["constraints"]}]

# D87c: a quoted code is still a code, and a site-wide code is read with the other site-wide text (a featured box split in two)
def test_quoted_code_and_split_sitewide_box_still_block_the_key():
    cat = _d87b_cat(("RW4250", 4, "Rubber"), ("RW4260", 4, "Poly"), ("RW5250", 5, "Rubber"), ("RW5260", 5, "Poly"))
    sections = [('Rubber Casters, 4" and 5"', ['4" | 900 | Rubber | RW4250', '5" | 900 | Rubber | RW5250']),
                ('Poly Casters, 4" and 5"', ['4" | 900 | Poly | RW4260', '5" | 900 | Poly | RW5260']), ("About", [])]
    keyed = lambda qs: [q for q in qs if q["expected_response"] != "clarify"
                        and {("wheel_diameter", 4), ("wheel_type", "Rubber")} <= {(c["field"], c["value"]) for c in q["constraints"]}]
    assert keyed(draft_questions(cat, ask=FAIL))  # without pages, "caster, 4, Rubber" has a one-part key
    quoted = _d87b_site(sections, 'Featured: "RW4270" 4" Rubber caster')
    assert "RW4270" in unlisted_parts(cat, quoted) and not keyed(draft_questions(cat, ask=FAIL, pages=quoted))
    split = _d87b_site(sections, "Featured: RW4270")
    for p in split:
        p["passages"].append({"id": p["id"] + "_p99", "text": '4" Rubber caster, our best seller'})
    assert not keyed(draft_questions(cat, ask=FAIL, pages=split))
    iso = _d87b_site(sections, "ISO9001 certified since 1998")  # D87b's footer code still costs no key
    assert draft_questions(cat, ask=FAIL, pages=iso) == draft_questions(cat, ask=FAIL)
