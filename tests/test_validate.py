from backend.audit.validate import validate_catalog

PAGES = [
    {"id": "page_001", "url": "u", "title": "t", "passages": [{"id": "page_001_p0", "text": "x"}]},
    {"id": "page_002", "url": "u2", "title": "t2", "passages": [{"id": "page_002_p0", "text": "y"}]},
]


def sku(name="38PM08228STO", **field):
    f = {"value": 8, "unit": "in", "page_id": "page_001", "passage_id": "page_001_p0", "scope": "exact", "conditions": None}
    f.update(field)
    return {"sku": name, "product_type": "caster", "fields": {"wheel_diameter": f}}


def test_valid_catalog():
    assert validate_catalog({"skus": [sku()]}, PAGES) == []


def test_duplicate_sku():
    errs = validate_catalog({"skus": [sku("38PM08228STO"), sku("38pm-08228-sto")]}, PAGES)
    assert len(errs) == 1 and "duplicate" in errs[0]


def test_unknown_page():
    errs = validate_catalog({"skus": [sku(page_id="page_999")]}, PAGES)
    assert len(errs) == 1 and "page_999" in errs[0] and "wheel_diameter" in errs[0]


def test_passage_not_on_page():
    errs = validate_catalog({"skus": [sku(passage_id="page_002_p0")]}, PAGES)
    assert len(errs) == 1 and "page_002_p0" in errs[0]


def test_series_with_exact_rating_condition():
    errs = validate_catalog({"skus": [sku(scope="series", conditions="exact rating")]}, PAGES)
    assert len(errs) == 1 and "series" in errs[0]


def test_malformed_entries_return_errors():
    cat = {"skus": [{"sku": "", "fields": {}}, {"fields": {}}, {"sku": "A1", "fields": []}, {"sku": "B2", "fields": {"f": "x"}}]}
    errs = validate_catalog(cat, PAGES)
    assert len(errs) == 4 and any("A1" in e for e in errs) and any("B2.f" in e for e in errs)


def test_series_rule_case_and_space_insensitive():
    assert validate_catalog({"skus": [sku(scope="series", conditions="Exact rating ")]}, PAGES)


def test_null_field_without_evidence_passes():
    s = sku(value=None, page_id=None, passage_id=None)
    assert validate_catalog({"skus": [s]}, PAGES) == []


def test_series_with_other_conditions_passes():
    assert validate_catalog({"skus": [sku(scope="series", conditions="swivel only")]}, PAGES) == []


def test_colson_baseline_is_valid():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "data" / "colson"
    pages = json.loads((root / "pages.json").read_text())
    pages = pages["pages"] if isinstance(pages, dict) else pages
    catalog = json.loads((root / "catalog.json").read_text())
    questions = json.loads((root / "questions.json").read_text())["questions"]
    assert validate_catalog(catalog, pages) == []
    assert len(catalog["skus"]) == 12
    assert len(questions) == 16
    assert sum(q["split"] == "dev" for q in questions) == 4
