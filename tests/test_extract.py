from backend.audit import extract
from backend.audit.extract import draft_catalog, verify_catalog
from backend.audit.llm import GEMINI_MODEL

PAGES = [
    {"id": "p1", "url": "https://x.test/a", "title": "A", "passages": [
        {"id": "p1_0", "text": "Top Plate Swivel Caster"},
        {"id": "p1_1", "text": "SKU | 38PM08228STO"},
        {"id": "p1_2", "text": "Wheel Diameter | 8"},
        {"id": "p1_3", "text": "Capacity | 1,500 lb"},
        {"id": "p1_4", "text": "Tread Width | 1-1/4"},
    ]},
]


def f(value, pid, unit=None, page="p1"):
    return {"value": value, "unit": unit, "page_id": page, "passage_id": pid, "scope": "exact", "conditions": None}


def sku(name="38PM08228STO", **fields):
    fields = {"wheel_diameter": f(8, "p1_2"), **fields}
    return {"sku": name, "product_type": "caster",
            "fields": {"part_number": f(name, "p1_1"), "product_type": f("caster", "p1_0"), **fields}}


def test_value_not_on_its_passage_is_dropped():
    out = verify_catalog({"skus": [sku(wheel_diameter=f(10, "p1_2"), tread_width=f("1-1/4", "p1_4"))]}, PAGES)
    fields = out["skus"][0]["fields"]
    assert "wheel_diameter" not in fields
    assert fields["tread_width"]["value"] == "1-1/4"


def test_value_cited_to_wrong_or_missing_passage_is_dropped():
    out = verify_catalog({"skus": [sku(hardness=f("95A", "p1_3"), tread_width=f("1-1/4", "nope"),
                                       capacity=f(1500, "p1_3", page="p9"))]}, PAGES)
    assert set(out["skus"][0]["fields"]) == {"part_number", "product_type", "wheel_diameter"}


def test_unit_must_appear_in_passage_when_given():
    out = verify_catalog({"skus": [sku(wheel_diameter=f(8, "p1_2", unit="in"), capacity=f(1500, "p1_3", unit="lb"))]}, PAGES)
    fields = out["skus"][0]["fields"]
    assert fields["wheel_diameter"]["unit"] is None  # "Wheel Diameter | 8" states no unit: value kept, unit nulled
    assert fields["wheel_diameter"]["value"] == 8
    assert fields["capacity"]["unit"] == "lb"


def test_sku_absent_from_pages_is_dropped():
    out = verify_catalog({"skus": [sku(), sku("99ZZ00000")]}, PAGES)
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]


def test_missing_value_stays_null():
    out = verify_catalog({"skus": [sku(hardness=f(None, None))]}, PAGES)
    assert out["skus"][0]["fields"]["hardness"]["value"] is None


def test_product_type_kept_only_when_verified():
    s = sku()
    s["fields"]["product_type"] = f("wheel", "p1_0")
    out = verify_catalog({"skus": [s]}, PAGES)
    assert out["skus"][0]["product_type"] is None
    assert "product_type" not in out["skus"][0]["fields"]


def test_zero_skus_message():
    assert verify_catalog({"skus": []}, PAGES) == {"skus": [], "message": "0 SKUs found, not auditable"}
    assert verify_catalog({"skus": [sku("NOPE1")]}, PAGES) == {"skus": [], "message": "0 SKUs found, not auditable"}
    assert verify_catalog({}, PAGES)["message"] == "0 SKUs found, not auditable"


def fake_ask(parsed, status="ok", calls=None):
    def ask(provider, model, prompt, prompt_version, client=None):
        if calls is not None:
            calls.append((provider, model, prompt, prompt_version))
        return {"raw": "x", "parsed": parsed, "status": status, "error": None, "model": model, "prompt_version": prompt_version}
    return ask


def test_draft_catalog_unwraps_skus_and_uses_gemini():
    calls = []
    out = draft_catalog(PAGES, ask=fake_ask({"skus": [sku()]}, calls=calls))
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]
    assert calls[0][0] == "gemini" and calls[0][1] == GEMINI_MODEL and calls[0][3] == "extract_v1"
    assert "p1_2" in calls[0][2] and "Wheel Diameter | 8" in calls[0][2]


def test_draft_catalog_bad_output_does_not_crash():
    for ask in [fake_ask(None, status="parse_error"), fake_ask(None, status="api_error"),
                fake_ask({"items": []}), fake_ask({"skus": "none"}), fake_ask({"skus": [1, "a", None]})]:
        assert draft_catalog(PAGES, ask=ask)["skus"] == []
    mixed = draft_catalog(PAGES, ask=fake_ask({"skus": [sku(), 3, {"no_sku": 1}]}))
    assert [s["sku"] for s in mixed["skus"]] == ["38PM08228STO"]


def test_draft_catalog_batches_and_merges(monkeypatch):
    monkeypatch.setattr(extract, "BATCH_CHARS", 10)  # force one batch per page
    pages = PAGES + [{"id": "p2", "url": "u", "title": "B", "passages": [{"id": "p2_0", "text": "Hardness | 95A"},
                                                                         {"id": "p2_1", "text": "SKU | 38PM08228STO"}]}]
    answers = iter([{"skus": [sku()]}, {"skus": [{"sku": "38pm-08228-sto", "product_type": None,
                                                 "fields": {"hardness": f("95A", "p2_0", page="p2")}}]}])
    calls = []

    def ask(provider, model, prompt, prompt_version, client=None):
        calls.append(prompt)
        return {"parsed": next(answers), "status": "ok"}

    out = draft_catalog(pages, ask=ask)
    assert len(calls) == 2
    assert len(out["skus"]) == 1
    assert set(out["skus"][0]["fields"]) == {"part_number", "product_type", "wheel_diameter", "hardness"}
    assert verify_catalog(out, pages)["skus"][0]["fields"]["hardness"]["value"] == "95A"


def test_malformed_model_output_does_not_crash_verify():
    bad_fields = sku(capacity=f(1500, "p1_3", page=["p1"]), tread_width=f("1-1/4", 4), hardness="95A", bearing=[1])
    out = verify_catalog({"skus": [bad_fields, 1, "x", None, {"sku": 5, "fields": {}}, {"fields": {}},
                                   {"sku": "38PM08228STO", "fields": []}, {"sku": "38PM08228STO"}]}, PAGES)
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]
    assert set(out["skus"][0]["fields"]) == {"part_number", "product_type", "wheel_diameter"}
    for draft in [{"skus": "38PM08228STO"}, {"skus": {"sku": "38PM08228STO"}}, {"skus": None}, [], "x"]:
        assert verify_catalog(draft, PAGES) == {"skus": [], "message": "0 SKUs found, not auditable"}


def test_null_field_with_bad_citation_stays_null():
    out = verify_catalog({"skus": [sku(hardness=f(None, ["x"], page=["p1"]))]}, PAGES)
    assert out["skus"][0]["fields"]["hardness"] == {**f(None, None), "page_id": None}


def test_sku_must_match_on_token_boundaries():
    out = verify_catalog({"skus": [sku("38"), sku("PM08"), sku("38PM08228"), sku("STO"), sku()]}, PAGES)
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]


def test_draft_catalog_merge_survives_malformed_entries():
    entries = [{"sku": "38PM08228STO", "fields": []}, {"sku": None, "fields": {}}, {"sku": "38PM08228STO", "fields": {"x": 1}},
               {"sku": "38PM08228STO", "product_type": ["caster"], "fields": {"hardness": None}}]
    out = draft_catalog(PAGES, ask=fake_ask({"skus": entries}))
    assert out["skus"] == [{"sku": "38PM08228STO", "product_type": None, "fields": {}}]


def test_draft_catalog_merge_keeps_page_spelling(monkeypatch):
    monkeypatch.setattr(extract, "BATCH_CHARS", 10)
    pages = PAGES + [{"id": "p2", "url": "u", "title": "B", "passages": [{"id": "p2_0", "text": "Hardness | 95A"}]}]
    answers = iter([{"skus": [sku("38pm-08228-sto")]}, {"skus": [sku()]}])
    out = draft_catalog(pages, ask=lambda *a, **k: {"parsed": next(answers), "status": "ok"})
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]
    assert [s["sku"] for s in verify_catalog(out, pages)["skus"]] == ["38PM08228STO"]


def test_sku_without_verified_spec_is_dropped():
    pages = PAGES + [{"id": "p2", "url": "u", "title": "T", "passages": [
        {"id": "p2_0", "text": "Tango Threaded Stem Rigid Caster with 125 x 32 TPR (80a) Wheel (TS60) View Details"}]}]
    ts60 = {"sku": "TS60", "product_type": "caster", "fields": {
        "part_number": f("TS60", "p2_0", page="p2"), "product_type": f("caster", "p2_0", page="p2"),
        "series": f("Tango", "p2_0", page="p2"), "hardness": f(None, None)}}
    assert [s["sku"] for s in verify_catalog({"skus": [ts60, sku()]}, pages)["skus"]] == ["38PM08228STO"]
    assert verify_catalog({"skus": [ts60]}, pages) == {"skus": [], "message": "0 SKUs found, not auditable"}


def test_any_spec_label_counts():
    s = sku(bore_diameter=f(8, "p1_2"))
    del s["fields"]["wheel_diameter"]
    assert set(verify_catalog({"skus": [s]}, PAGES)["skus"][0]["fields"]) == {"part_number", "product_type", "bore_diameter"}


def test_field_cited_to_a_page_not_naming_the_sku_is_dropped():
    pages = PAGES + [{"id": "p2", "url": "u", "title": "B", "passages": [
        {"id": "p2_0", "text": "SKU | 38PM08228S80A"}, {"id": "p2_1", "text": "Hardness | 80 Shore A"}]}]
    out = verify_catalog({"skus": [sku(hardness=f("80 Shore A", "p2_1", page="p2"))]}, pages)
    assert set(out["skus"][0]["fields"]) == {"part_number", "product_type", "wheel_diameter"}  # D19


def test_empty_string_value_is_dropped_and_is_no_spec():
    s = sku(hardness=f("", "p1_3"), bearing=f("  ", "p1_3"))
    del s["fields"]["wheel_diameter"]
    assert verify_catalog({"skus": [s]}, PAGES) == {"skus": [], "message": "0 SKUs found, not auditable"}
    kept = verify_catalog({"skus": [sku(hardness=f("", "p1_3"))]}, PAGES)["skus"][0]["fields"]
    assert "hardness" not in kept


def test_page_title_names_the_sku():
    pages = PAGES + [{"id": "p2", "url": "u", "title": "Swivel Caster - 38PM08228SLTO", "passages": [
        {"id": "p2_0", "text": "Hardness | 95 Shore A"}]}]
    s = sku("38PM08228SLTO", hardness=f("95 Shore A", "p2_0", page="p2"))
    s["fields"] = {k: v for k, v in s["fields"].items() if k == "hardness"}
    out = verify_catalog({"skus": [s]}, pages)  # only the title names it: SKU kept, D19 satisfied
    assert [x["sku"] for x in out["skus"]] == ["38PM08228SLTO"]
    assert set(out["skus"][0]["fields"]) == {"hardness"}


OPTION_PAGES = [{"id": "p1", "url": "https://x.test/a", "title": "A", "passages": PAGES[0]["passages"] + [
    {"id": "p1_5", "text": "★-4SL-SEC | -4SL | Wheel Diameter | 8"}]}]


def test_verify_drops_sku_not_starting_with_letter_or_digit():  # D39: Hamilton option codes
    out = verify_catalog({"skus": [sku("★-4SL-SEC", wheel_diameter=f(8, "p1_5")), sku("-4SL", wheel_diameter=f(8, "p1_5")), sku()]},
                         OPTION_PAGES)
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]


def test_draft_merge_drops_sku_not_starting_with_letter_or_digit():  # D39
    out = draft_catalog(OPTION_PAGES, ask=fake_ask({"skus": [sku("★-4SL-SEC"), sku("-4SL"), sku()]}))
    assert [s["sku"] for s in out["skus"]] == ["38PM08228STO"]


PDF_PAGE = {"id": "page_002", "url": "https://x.test/e.pdf", "title": "E Series", "hop": 1, "links": [], "passages": [
    {"id": "page_002_p0", "text": "SKU | 20-500 | 5 in"}, {"id": "page_002_p1", "text": "Wheel width 21/2 in"}]}


def test_pdf_fraction_misread_is_not_verified():  # pypdf renders "2 1/2" as "21/2"
    s = {"sku": "20-500", "product_type": None, "fields": {
        "part_number": f("20-500", "page_002_p0", page="page_002"),
        "wheel_diameter": f(5, "page_002_p0", unit="in", page="page_002"),
        "wheel_width": f(21, "page_002_p1", unit="in", page="page_002")}}
    out = verify_catalog({"skus": [s]}, [PDF_PAGE])
    assert "wheel_width" not in out["skus"][0]["fields"]


def test_sku_cited_from_pdf_passage_verifies():
    s = {"sku": "20-500", "product_type": None, "fields": {
        "part_number": f("20-500", "page_002_p0", page="page_002"),
        "wheel_diameter": f(5, "page_002_p0", unit="in", page="page_002")}}
    out = verify_catalog({"skus": [s]}, PAGES + [PDF_PAGE])
    assert [x["sku"] for x in out["skus"]] == ["20-500"]
    assert out["skus"][0]["fields"]["wheel_diameter"]["value"] == 5
