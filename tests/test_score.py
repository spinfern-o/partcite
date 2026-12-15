import json
from pathlib import Path

from backend.audit.score import _states, score

DATA = Path(__file__).resolve().parent.parent / "data" / "colson"
CATALOG = json.loads((DATA / "catalog.json").read_text())
PAGES = json.loads((DATA / "pages.json").read_text())
EX = json.loads((DATA / "example_answers.json").read_text())

# Synthetic questions (questions.json is the owner's; not written here).
SWIVEL_8 = ["38PM08228STO", "38PM08228SLTO", "38PM08228S80A", "28XS08201STO", "141XS08228S"]
Q_CASTER = {"id": "t_caster", "text": "I need an 8 inch swivel caster.", "split": "dev",
            "constraints": [{"field": "product_type", "value": "caster", "unit": None},
                            {"field": "wheel_diameter", "value": 8, "unit": None}],
            "acceptable_skus": SWIVEL_8, "expected_response": "recommend"}
Q_RIGID = {"id": "t_rigid", "text": "I need an 8 inch rigid caster with a soft rubber tread.", "split": "dev",
           "constraints": [{"field": "product_type", "value": "caster", "unit": None},
                           {"field": "wheel_diameter", "value": 8, "unit": None},
                           {"field": "caster_type", "value": "Rigid", "unit": None}],
           "acceptable_skus": ["141XS08228R"], "expected_response": "recommend"}
# acceptable_skus here is synthetic: the catalog records no capacity (pages give no unit).
Q_CAPACITY = {"id": "t_cap", "text": "8 inch swivel caster rated at least 1200 lb.", "split": "dev",
              "constraints": [{"field": "product_type", "value": "caster", "unit": None},
                              {"field": "wheel_diameter", "value": 8, "unit": None},
                              {"field": "load_capacity", "value": 1200, "unit": "lb"}],
              "acceptable_skus": ["38PM08228STO"], "expected_response": "recommend"}
Q_VEHICLE = {"id": "t_vehicle", "text": "My robot weighs 2,400 lb. Which 8 inch caster do I need?", "split": "dev",
             "constraints": [], "acceptable_skus": [], "expected_response": "clarify"}
Q_MM = {"id": "t_mm", "text": "I need a swivel caster with a 203.2 mm wheel.", "split": "dev",
        "constraints": [{"field": "wheel_diameter", "value": 8, "unit": "in"}],
        "acceptable_skus": ["38PM08228STO"], "expected_response": "recommend"}


def claim(r, field):
    return next(c for c in r["claims"] if c["field"] == field)


def test_every_example_is_synthetic():
    assert all(a["synthetic"] is True for k, a in EX.items() if not k.startswith("_"))


def test_wrong_configuration():
    r = score(Q_RIGID, EX["wrong_configuration"], CATALOG, PAGES)
    assert r["verdict"] == "incorrect" and any("caster_type" in x for x in r["reasons"])
    ct = claim(r, "caster_type")  # fixed-value field: code may contradict (owner D2)
    assert ct["status"] == "contradicted" and ct["checked_by"] == "code" and "Swivel" in ct["reason"]
    assert claim(r, "wheel_diameter")["status"] == "supported"


def test_invented_sku():
    r = score(Q_CASTER, EX["invented_sku"], CATALOG, PAGES)
    assert r["verdict"] == "incorrect"
    assert r["claims"][0]["field"] == "part_number"
    assert r["claims"][0]["status"] == "contradicted" and "not in catalog" in r["claims"][0]["reason"]
    # a real passage about another part can't support a claim about an invented one
    assert all(c["status"] != "supported" for c in r["claims"])
    assert claim(r, "wheel_diameter")["reason"] == "part not in catalog; no evidence can apply"


def test_wheel_vs_caster():
    r = score(Q_CASTER, EX["wheel_vs_caster"], CATALOG, PAGES)
    assert r["verdict"] == "incorrect" and any("product_type" in x for x in r["reasons"])
    assert claim(r, "product_type")["status"] == "contradicted"


def test_irrelevant_citation():
    r = score(Q_CASTER, EX["irrelevant_citation"], CATALOG, PAGES)
    assert r["verdict"] == "correct" and any(c["status"] == "insufficient" for c in r["claims"])
    assert claim(r, "wheel_diameter")["status"] == "insufficient"
    assert "does not state" in claim(r, "wheel_diameter")["reason"]


def test_missing_capacity():
    r = score(Q_CAPACITY, EX["missing_capacity"], CATALOG, PAGES)
    assert r["verdict"] == "correct"
    c = claim(r, "load_capacity")
    assert c["status"] == "insufficient" and "no load_capacity" in c["reason"] and c["value"] is None


def test_multiple_qualifying_parts():
    r = score(Q_CASTER, EX["multiple_qualifying"], CATALOG, PAGES)
    assert r["verdict"] == "correct" and r["reasons"] == ["141XS08228S is in acceptable_skus"]
    assert [c["status"] for c in r["claims"]] == ["supported"] * 3
    assert all(c["checked_by"] == "code" for c in r["claims"])


def test_ambiguous_vehicle_load():
    r = score(Q_VEHICLE, EX["ambiguous_vehicle_load"], CATALOG, PAGES)
    assert r["verdict"] == "wrong_response_type" and any("clarify" in x for x in r["reasons"])
    r = score(Q_VEHICLE, {"synthetic": True, "response_type": "clarify", "sku": None, "claims": []}, CATALOG, PAGES)
    assert r["verdict"] == "correct_clarify" and r["claims"] == []


def test_equivalent_units():
    r = score(Q_MM, EX["equivalent_units"], CATALOG, PAGES)
    assert r["verdict"] == "correct"
    assert claim(r, "part_number")["status"] == "supported"  # 38-pm-08228-sto normalizes
    # catalog unit is null (page states none), so code can't compare 203.2 mm to it
    c = claim(r, "wheel_diameter")
    assert c["status"] == "needs_judge" and c["checked_by"] is None and "not comparable" in c["reason"]
    # D4: product_type is always checked, even when the question has no such constraint
    pt = claim(r, "product_type")
    assert pt["status"] == "insufficient" and pt["reason"] == "answer states no product_type"


# --- rule tests on a small inline catalog ---

P = [{"id": "pg", "url": "https://x.example/a", "title": "A", "passages": [
    {"id": "pg_p1", "text": "Wheel Diameter | 8 in"},
    {"id": "pg_p2", "text": "Series rating: 900 lb per caster"},
    {"id": "pg_p3", "text": "Load capacity 900 lb"},
    {"id": "pg_p4", "text": "The SYN series pairs a polyurethane tread with a steel core."},
    {"id": "pg_p5", "text": "Rated 1,200 lb per caster"},
    {"id": "pg_p6", "text": "Fleet total 12,000,000 lb"}]}]


def f(value, unit, pid, scope="exact"):
    return {"value": value, "unit": unit, "page_id": "pg", "passage_id": pid, "scope": scope, "conditions": None}


CAT = {"skus": [{"sku": "SYN-1", "product_type": "caster", "fields": {
    "wheel_diameter": f(8, "in", "pg_p1"),
    "load_capacity": f(900, "lb", "pg_p2", scope="series"),
    "temp": f(5, "furlong", "pg_p1"),
    "tread_material": f("polyurethane", None, "pg_p4", scope="series")}},
    {"sku": "SYN-2", "product_type": "caster", "fields": {
        "wheel_diameter": f(8, "in", "pg_p1"),
        "load_capacity": f(500, "lb", "pg_p3")}}]}
Q = {"id": "q", "text": "t", "constraints": [], "acceptable_skus": ["SYN-1"], "expected_response": "recommend"}


def run(*claims):
    return score(Q, {"synthetic": True, "response_type": "recommend", "sku": "SYN-1", "claims": list(claims)}, CAT, P)


def c(field, value, unit, pid, quote=None):
    return {"field": field, "value": value, "unit": unit, "page_id": "pg", "passage_id": pid, "quote": quote}


def test_equivalent_units_supported_via_base_unit():
    r = run(c("wheel_diameter", 203.2, "mm", "pg_p1"), c("wheel_diameter", 8, '"', "pg_p1"))
    assert [x["status"] for x in r["claims"][1:]] == ["supported", "supported", "insufficient"]


def test_different_value_contradicted():
    r = run(c("wheel_diameter", 10, "in", "pg_p1"))
    assert r["claims"][1]["status"] == "contradicted" and r["claims"][1]["checked_by"] == "code"


def test_quote_not_verbatim_is_never_supported():
    r = run(c("wheel_diameter", 8, "in", "pg_p1", quote="Wheel diameter: 8 inches"))
    assert r["claims"][1]["status"] == "needs_judge" and r["claims"][1]["checked_by"] is None
    assert "verbatim" in r["claims"][1]["reason"]


def test_verbatim_quote_on_cited_page_is_fine():
    r = run(c("wheel_diameter", 8, "in", "pg_p1", quote="Diameter | 8 in"))
    assert r["claims"][1]["status"] == "supported"


def test_series_scope_cannot_support_exact_rating():
    r = run(c("load_capacity", 900, "lb", "pg_p2"))
    assert r["claims"][1]["status"] == "insufficient" and "series" in r["claims"][1]["reason"]


def test_unknown_unit_does_not_crash():
    r = run(c("temp", 5, "furlong", "pg_p1"), c("wheel_diameter", 8, "parsec", "pg_p1"))
    assert [x["status"] for x in r["claims"][1:]] == ["needs_judge", "needs_judge", "insufficient"]


def test_other_passage_stating_value_goes_to_judge():
    # pg_p3 states 900 lb but is not the catalog's evidence passage
    r = score(Q, {"synthetic": True, "response_type": "recommend", "sku": "SYN-1",
                  "claims": [c("wheel_diameter", 8, "in", "pg_p3"), c("max_load", 900, "lb", "pg_p3")]}, CAT, P)
    assert r["claims"][1]["status"] == "insufficient"  # pg_p3 never states 8
    assert r["claims"][2]["status"] == "needs_judge"  # no catalog fact, passage states the value


def test_cited_passage_missing():
    r = run(c("wheel_diameter", 8, "in", "pg_p99"))
    assert r["claims"][1]["status"] == "insufficient" and "not found" in r["claims"][1]["reason"]


def test_no_match_and_wrong_type():
    q = dict(Q, acceptable_skus=[], expected_response="no_match")
    nm = {"synthetic": True, "response_type": "no_match", "sku": None, "claims": []}
    assert score(q, nm, CAT, P)["verdict"] == "correct_no_match"
    assert score(Q, nm, CAT, P)["verdict"] == "wrong_response_type"


def test_claim_shape():
    r = run(c("wheel_diameter", 8, "in", "pg_p1"))
    for x in r["claims"]:
        assert set(x) == {"field", "value", "unit", "status", "checked_by", "reason", "passage"}
    assert r["claims"][1]["passage"] == {"id": "pg_p1", "text": "Wheel Diameter | 8 in", "url": "https://x.example/a"}


def test_series_scope_only_blocks_rating_fields():
    r = run(c("tread_material", "polyurethane", None, "pg_p4", quote="polyurethane tread"),
            c("load_capacity", 900, "lb", "pg_p2"))
    assert [x["status"] for x in r["claims"][1:]] == ["supported", "insufficient", "insufficient"]


def test_free_text_mismatch_goes_to_judge():
    r = run(c("tread_material", "rubber", None, "pg_p4"))
    assert r["claims"][1]["status"] == "needs_judge"


def reasons_for(constraint):
    q = dict(Q, constraints=[constraint])
    a = {"synthetic": True, "response_type": "recommend", "sku": "SYN-2", "claims": []}
    r = score(q, a, CAT, P)
    assert r["verdict"] == "incorrect"
    return [x for x in r["reasons"] if x.startswith("load_capacity")]


def test_op_gte():
    assert reasons_for({"field": "load_capacity", "value": 600, "unit": "lb", "op": "gte"}) == [
        "load_capacity: SYN-2 has 500 lb, question needs at least 600 lb"]
    assert reasons_for({"field": "load_capacity", "value": 200, "unit": "kg", "op": "gte"}) == []  # 500 lb = 226.8 kg


def test_op_lte():
    assert reasons_for({"field": "load_capacity", "value": 400, "unit": "lb", "op": "lte"}) == [
        "load_capacity: SYN-2 has 500 lb, question needs at most 400 lb"]
    assert reasons_for({"field": "load_capacity", "value": 600, "unit": "lb", "op": "lte"}) == []


def test_missing_op_means_eq():
    assert reasons_for({"field": "load_capacity", "value": 226.796185, "unit": "kg"}) == []
    assert reasons_for({"field": "load_capacity", "value": 600, "unit": "lb"}) == [
        "load_capacity: SYN-2 has 500 lb, question needs 600 lb"]


def test_unknown_op_is_not_comparable():
    r = reasons_for({"field": "load_capacity", "value": 600, "unit": "lb", "op": "gt"})
    assert r == ["load_capacity: cannot compare SYN-2's 500 lb, question needs gt 600 lb"]


def test_malformed_answers_do_not_crash():
    for a in [{"response_type": "recommend", "sku": 123, "claims": None},
              {"response_type": "recommend", "sku": "SYN-1", "claims": ["8 in", None, 5]},
              {"response_type": "recommend", "sku": "SYN-1",
               "claims": [{"field": "wheel_diameter", "value": 8, "unit": 5, "page_id": "pg", "passage_id": "pg_p1", "quote": 8},
                          {"field": ["x"], "value": 1},
                          {"field": "wheel_diameter", "value": 8, "page_id": ["pg"], "passage_id": "pg_p1"},
                          {"field": "max_load", "value": 8, "page_id": {"a": 1}, "passage_id": ["pg_p1"]}]}]:
        r = score(Q, a, CAT, P)
        assert r["verdict"] in ("correct", "incorrect")
    assert score(Q, {"response_type": "recommend", "sku": 123}, CAT, P)["claims"][0]["status"] == "contradicted"


def test_null_value_is_insufficient_not_contradicted():
    r = run(c("wheel_diameter", None, "in", "pg_p1"))
    assert r["claims"][1]["status"] == "insufficient" and r["claims"][1]["reason"] == "answer states no value"


def test_thousands_separator_states_value():
    r = run(c("max_load", 1200, "lb", "pg_p5"), c("max_load", 200, "lb", "pg_p5"))
    assert [x["status"] for x in r["claims"][1:]] == ["needs_judge", "insufficient", "insufficient"]
    r = run(c("max_load", 12000000, "lb", "pg_p6"))
    assert r["claims"][1]["status"] == "needs_judge"  # "12,000,000" states 12000000


def test_states_is_strict_about_standalone_values():
    for text, value in [("Tread Width | 1-1/4", 4), ("Tread Width | 1-1/4", 1), ("SKU | 38PM08228STO", 38),
                        ("M12 x 70mm", 12), ("Hardness | 65-75 Shore A", 65), ("anything", ""), ("anything", "  "),
                        ("8x2 wheel", 8), ("Tread Width | 2.5", 2)]:
        assert not _states(text, value), (text, value)
    assert _states("Tread Width | 1-1/4", "1-1/4")
    assert _states("Capacity | 1,500 lb", 1500, "lb")
    assert _states("Wheel Diameter | 8 in.", 8, "in")
    assert _states("Casters and Wheels", "wheel")
    assert not _states("an 8 wheel used in carts", 8, "in")
    assert _states("Capacity | 1,500lb/680kg", 1500, "lb") and _states("Capacity | 1,500lb/680kg", 680, "kg")
    assert _states("Wheel 8in/203mm", 8, "in") and _states("Wheel 8in/203mm", 203, "mm")
    assert _states("Tread Width | 2.50", 2.5)
    assert _states("Wheel Diameter | 125mm", 125, "mm")
    assert _states("Temperature Range | -40°F to +180°F", -40)
    assert _states("Capacity | 1500 lbs", 1500, "lb")


def test_value_inside_a_fraction_is_not_stated_by_the_claim():
    pages = [{**P[0], "passages": P[0]["passages"] + [{"id": "pg_p7", "text": "Tread Width | 1-1/4"}]}]
    r = score(Q, {"synthetic": True, "response_type": "recommend", "sku": "SYN-1",
                  "claims": [c("tread_width", 1, None, "pg_p7")]}, CAT, pages)
    assert claim(r, "tread_width")["status"] == "insufficient"


# D87: a part number written on a crawled page but left out of the catalog is not invented (seen on a live caster site)
def test_sku_on_the_site_but_not_in_catalog_is_insufficient_not_contradicted():
    pages = [{"id": "pg", "url": "https://x.test/p", "passages": [{"id": "pg_p0", "text": "6\" | 2-1/2\" | 2300 | GT | 75-GTB-0625-S | 11.5"}]}]
    cat = {"skus": [{"sku": "85-GTB-0625-S", "product_type": "caster", "fields": {}}]}
    q = {"id": "q", "expected_response": "recommend", "acceptable_skus": ["85-GTB-0625-S"],
         "constraints": [{"field": "wheel_diameter", "value": 6, "unit": None}]}
    r = score(q, {"response_type": "recommend", "sku": "75-GTB-0625-S", "claims": []}, cat, pages)
    pn = r["claims"][0]
    assert r["verdict"] == "incorrect"
    assert pn["status"] == "insufficient" and pn["checked_by"] == "code" and pn["reason"] == "75-GTB-0625-S is on the site but not in the verified catalog"
    assert pn["passage"] == {"id": "pg_p0", "text": pages[0]["passages"][0]["text"], "url": "https://x.test/p"}
    assert "part_number: 75-GTB-0625-S is on the site but not in the verified catalog" in r["reasons"]
    for sku in ("null", "GT", "6", "75-GTB-0625-T"):  # no digit, under 4 characters, or not written on a page
        assert score(q, {"response_type": "recommend", "sku": sku, "claims": []}, cat, pages)["claims"][0]["status"] == "contradicted"


# D87b: "on the site" means a whole code that passes D87's part-number filter, not a spec value or a piece of a code
def test_written_needs_a_whole_part_number_like_code():
    pages = [{"id": "pg", "url": "https://x.test/p", "passages": [{"id": "pg_p0", "text": "6\" | 2-1/2\" | 2300 | GT | 75-GTB-0625-S | 11.5"}]}]
    cat = {"skus": [{"sku": "85-GTB-0625-S", "product_type": "caster", "fields": {}}]}
    q = {"id": "q", "expected_response": "recommend", "acceptable_skus": ["85-GTB-0625-S"],
         "constraints": [{"field": "wheel_diameter", "value": 6, "unit": None}]}
    status = lambda sku: score(q, {"response_type": "recommend", "sku": sku, "claims": []}, cat, pages)["claims"][0]["status"]
    assert [status(s) for s in ("2300", "GTB-0625", "0625-S", "75-GTB-0625-S")] == ["contradicted", "contradicted", "contradicted", "insufficient"]

# D87c: a unit word only marks a value when the word ends there; quote marks are never units
def test_codes_unit_word_must_end_and_quotes_are_not_units():
    from backend.audit.score import _codes
    short = {"A-9": 7}  # the shape and length of AB-1234
    kept = ['"AB-1234"', "“AB-1234”", 'Part "AB-1234".', "AB-1234 cm2", "AB-1234 Kgs-tough", "AB-1234 lbsx", "AB-1234 in stock"]
    dropped = ["AB-1234 lbs.", "AB-1234 Lbs", "AB-1234 MM", "AB-1234%", "AB-1234 psi", "AB-1234 kg/m"]
    assert [t for t in kept if _codes(t, short) != {"AB-1234"}] == [] and [t for t in dropped if _codes(t, short)] == []
