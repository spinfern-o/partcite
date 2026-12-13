"""Draft a SKU catalog from snapshot pages with Gemini, then keep only what code can verify."""
import re
from pathlib import Path

from backend.audit.llm import GEMINI_MODEL, ask
from backend.audit.score import _states
from backend.audit.units import normalize_sku

PROMPT_VERSION = "extract_v1"
PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.txt").read_text()
BATCH_CHARS = 15000  # F5: several calls per request when pages don't fit one prompt
ID_FIELDS = {"part_number", "product_type", "series"}  # name the item or family; state no spec
ZERO = {"skus": [], "message": "0 SKUs found, not auditable"}


def _render(page):
    lines = [f"## page_id={page['id']} url={page.get('url')} title={page.get('title')}"]
    return "\n".join(lines + [f"[{p['id']}] {p['text']}" for p in page.get("passages", [])])


def _batches(pages):
    batch, size = [], 0
    for text in map(_render, pages):
        if batch and size + len(text) > BATCH_CHARS:
            yield batch
            batch, size = [], 0
        batch.append(text)
        size += len(text)
    if batch:
        yield batch


def _on_page(sku, texts):
    # token boundaries: "8" or "PM08" inside "38PM08228STO" is not a SKU
    pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(sku)}(?![A-Za-z0-9])")
    return any(pat.search(t) for t in texts)


def _page_texts(p):
    return [t for t in [p.get("title")] if isinstance(t, str)] + [q["text"] for q in p.get("passages", [])]


def _rec_ok(s):
    # D39: a SKU starts with an ASCII letter or digit; option codes like "★-4SL-SEC" or "-4SL" are not SKUs
    return isinstance(s, dict) and isinstance(s.get("sku"), str) and s["sku"].strip()[:1].isascii() \
        and s["sku"].strip()[:1].isalnum() and isinstance(s.get("fields"), dict)


def draft_catalog(pages: list[dict], ask=ask) -> dict:
    texts = [t for p in pages for t in _page_texts(p)]
    merged = {}
    for batch in _batches(pages):
        out = ask("gemini", GEMINI_MODEL, PROMPT.replace("{pages}", "\n\n".join(batch)), PROMPT_VERSION)
        skus = (out.get("parsed") or {}).get("skus")
        if out.get("status") != "ok" or not isinstance(skus, list):
            continue  # D16: treated like parse_error; other batches still count
        for s in filter(_rec_ok, skus):
            rec = merged.setdefault(normalize_sku(s["sku"]), {"sku": s["sku"], "product_type": None, "fields": {}})
            if not _on_page(rec["sku"], texts) and _on_page(s["sku"], texts):
                rec["sku"] = s["sku"]  # keep the spelling the page uses, or verify drops a real SKU
            if rec["product_type"] is None and isinstance(s.get("product_type"), str):
                rec["product_type"] = s["product_type"]
            for name, f in s["fields"].items():
                if isinstance(f, dict) and (rec["fields"].get(name) or {}).get("value") is None:
                    rec["fields"][name] = f
    return {"skus": list(merged.values())}


def verify_catalog(draft: dict, pages: list[dict]) -> dict:
    texts = {(p["id"], q["id"]): q["text"] for p in pages for q in p.get("passages", [])}
    by_page = {p["id"]: _page_texts(p) for p in pages}
    skus = []
    drafted = draft.get("skus") if isinstance(draft, dict) else None
    for s in drafted if isinstance(drafted, list) else []:
        if not _rec_ok(s) or not _on_page(s["sku"], [t for v in by_page.values() for t in v]):
            continue  # malformed, or SKU not written on any page
        fields = {}
        for name, f in s["fields"].items():
            if not isinstance(f, dict):
                continue
            value, unit, page_id, passage_id = f.get("value"), f.get("unit"), f.get("page_id"), f.get("passage_id")
            if value is None:
                fields[name] = {**f, "unit": None, "page_id": None, "passage_id": None}  # no-inference: stays null, cites nothing
                continue
            if not (isinstance(page_id, str) and isinstance(passage_id, str)):
                continue
            text = texts.get((page_id, passage_id))
            if text is None or isinstance(value, (dict, list)) or not _states(text, value):
                continue
            if not _on_page(s["sku"], by_page.get(page_id, [])):
                continue  # D19: the cited page must name this SKU
            if unit is not None and not (isinstance(unit, str) and _states(text, value, unit)):
                f = {**f, "unit": None}  # rule 5: unit only when written next to the value
            fields[name] = f
        if not any(f.get("value") is not None for k, f in fields.items() if k not in ID_FIELDS):
            continue  # D17: no verified spec -> nothing to audit
        pt = (fields.get("product_type") or {}).get("value")
        skus.append({**s, "product_type": pt, "fields": fields})
    return {"skus": skus} if skus else dict(ZERO)
