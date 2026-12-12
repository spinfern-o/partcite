"""Check every field of a draft catalog against its cited passage.

Usage: python scripts/check_draft.py CATALOG PAGES   |   python scripts/check_draft.py --selftest
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _ws(s: str) -> str:
    return " ".join(s.split())


def _value_in_quote(value, quote: str) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = f"{value:g}"
        # the number must stand alone, so 8 does not match inside 38PM or 0.8
        return re.search(rf"(?<![\d.]){re.escape(num)}(?![\d.])", quote) is not None
    return _ws(str(value)).lower() in quote.lower()


def check_fields(catalog: dict, pages: list[dict]) -> list[str]:
    texts = {p["id"]: {q["id"]: _ws(q["text"]) for q in p.get("passages", [])} for p in pages}
    errors = []
    for s in catalog.get("skus", []):
        for fname, f in (s.get("fields") or {}).items():
            where = f"{s.get('sku')}.{fname}"
            if f.get("value") is None:
                continue  # no-inference: a null value cites nothing
            page, pid, quote = f.get("page_id"), f.get("passage_id"), _ws(f.get("quote") or "")
            if page not in texts:
                errors.append(f"{where}: page_id {page!r} not in pages")
            elif pid not in texts[page]:
                errors.append(f"{where}: passage_id {pid!r} not on page {page}")
            elif not quote:
                errors.append(f"{where}: missing quote")
            elif quote not in texts[page][pid]:
                errors.append(f"{where}: quote not found in passage {pid}")
            elif not _value_in_quote(f["value"], quote):
                errors.append(f"{where}: value {f['value']!r} not in quote {quote!r}")
    return errors


def selftest() -> None:
    pages = [{"id": "page_1", "passages": [{"id": "page_1_p0", "text": "Wheel  Diameter | 8"}]}]
    good = {"value": 8, "page_id": "page_1", "passage_id": "page_1_p0", "quote": "Wheel Diameter | 8"}
    fake = {"value": 10, "page_id": "page_1", "passage_id": "page_1_p0", "quote": "Wheel Diameter | 10"}
    assert check_fields({"skus": [{"sku": "A", "fields": {"d": good}}]}, pages) == []
    errs = check_fields({"skus": [{"sku": "A", "fields": {"d": fake}}]}, pages)
    assert errs == ["A.d: quote not found in passage page_1_p0"], errs
    assert not _value_in_quote(8, "SKU | 38PM08228STO")
    print("selftest ok")


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        selftest()
        return 0
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    from backend.audit.validate import validate_catalog

    catalog = json.loads(Path(argv[0]).read_text())
    pages = json.loads(Path(argv[1]).read_text())
    errors = check_fields(catalog, pages) + [f"validate_catalog: {e}" for e in validate_catalog(catalog, pages)]
    for e in errors:
        print(e)
    n = sum(len(s.get("fields") or {}) for s in catalog.get("skus", []))
    print(f"{'FAIL' if errors else 'OK'}: {len(catalog.get('skus', []))} skus, {n} fields, {len(errors)} failures")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
