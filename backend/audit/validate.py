from backend.audit.units import normalize_sku


def validate_catalog(catalog: dict, pages: list[dict]) -> list[str]:
    passages = {p["id"]: {q["id"] for q in p.get("passages", [])} for p in pages}
    errors, seen = [], set()
    for s in catalog.get("skus", []):
        name = s.get("sku") if isinstance(s, dict) else None
        if not name or not isinstance(name, str):
            errors.append(f"sku entry {s!r}: missing or empty sku")
            continue
        key = normalize_sku(name)
        if key in seen:
            errors.append(f"{name}: duplicate sku")
        seen.add(key)
        fields = s.get("fields", {})
        if not isinstance(fields, dict):
            errors.append(f"{name}: fields must be a dict")
            continue
        for fname, f in fields.items():
            where = f"{name}.{fname}"
            if not isinstance(f, dict):
                errors.append(f"{where}: field must be a dict")
                continue
            if f.get("value") is None:  # no-inference rule: null needs no evidence
                continue
            if f.get("page_id") not in passages:
                errors.append(f"{where}: page_id {f.get('page_id')!r} not in pages")
            elif f.get("passage_id") not in passages[f["page_id"]]:
                errors.append(f"{where}: passage_id {f.get('passage_id')!r} not on page {f['page_id']}")
            if f.get("scope") == "series" and str(f.get("conditions") or "").strip().lower() == "exact rating":
                errors.append(f"{where}: scope series cannot have conditions 'exact rating'")
    return errors
