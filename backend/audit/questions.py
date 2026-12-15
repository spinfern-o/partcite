"""Build buyer questions in code from a verified catalog; one AI call only rephrases them, and code checks each rephrasing."""
import itertools
import json
import logging
import re
from collections import Counter
from pathlib import Path

from backend.audit.llm import GEMINI_MODEL, ask
from backend.audit.score import RATING_FIELDS, _codes, _facts, _match, _num, _shortest, _states
from backend.audit.units import normalize_sku, to_base_unit

PROMPT_VERSION = "questions_v2"
PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.txt").read_text()
OPS = {"eq", "gte", "lte"}
NO_QUESTIONS = {"questions": [], "message": "too few specs found, not auditable"}  # D40: a verified catalog with no question targets
log = logging.getLogger(__name__)


def _satisfies(rec, c, assume_units):
    fact = _facts(rec).get(c.get("field")) or {}
    have, have_unit = fact.get("value"), fact.get("unit")
    if have is None:
        return False  # no inference: a null never matches
    if have_unit is None and c.get("unit") is not None:
        have_unit = (assume_units or {}).get(c["field"])  # D11; None keeps it uncomparable
    # SKU value first: gte means SKU >= question, as in score.py and scripts/check_questions.py
    return _match(have, have_unit, c.get("value"), c.get("unit"), c["field"], c.get("op") or "eq") is True


def acceptable_skus(constraints: list, catalog: dict, assume_units: dict | None = None) -> list[str]:
    return sorted(s["sku"] for s in catalog.get("skus", []) if all(_satisfies(s, c, assume_units) for c in constraints))


def _clean(c, fields):
    # mirrors scripts/check_questions.constraint_errors: a bad constraint would fake a no_match
    if not (isinstance(c, dict) and isinstance(c.get("field"), str) and c.get("value") is not None):
        return None
    c = {"field": c["field"], "value": c["value"], "unit": c.get("unit"), "op": c.get("op") or "eq"}
    numeric = _num(c["value"]) is not None
    if c["field"] not in fields or c["op"] not in OPS or (c["op"] != "eq" and not numeric):
        return None
    if c["unit"] is not None and numeric:
        try:
            to_base_unit(1, c["unit"])
        except (ValueError, AttributeError):  # AttributeError: unit is not a string
            return None
    return c


def _comparable(c, catalog):
    for s in catalog.get("skus", []):
        fact = _facts(s).get(c["field"]) or {}
        if fact.get("value") is not None and _match(fact["value"], fact.get("unit"), c["value"], c["unit"], c["field"], c["op"]) is not None:
            return True
    return False


# shortcut: caster/wheel vocabulary, tested on Colson only; move to per-industry config when a second industry is planned
MINOR = {"part_number", "series", "hardness", "swivel_lock", "bearing_type", "tread_material", "wheel_material"}  # D12 minor + series (D34)


def _differing(matches, catalog):
    """Non-minor fields on which the matching SKUs state different values (D12: a null is not a difference).
    Fields outside D12's lists count as basic (owner, 2026-12-12)."""
    recs = [s for s in catalog.get("skus", []) if s["sku"] in matches]
    out = set()
    for f in {f for s in recs for f in _facts(s)} - MINOR:
        vals = [x for s in recs if (x := _facts(s).get(f) or {}).get("value") is not None]
        if any(_match(a["value"], a.get("unit"), b["value"], b.get("unit"), f) is not True for a in vals for b in vals):
            out.add(f)
    return out


def _only_minor_differences(matches, catalog, waived=()):
    return not _differing(matches, catalog) - set(waived)


def _consistent(expected, matches, cons, catalog):
    if expected == "no_match":  # 0 matches only counts when code could actually compare each constraint
        return not matches and all(_comparable(c, catalog) for c in cons)
    return {"recommend": len(matches) >= 1, "clarify": len(matches) >= 2 and not _only_minor_differences(matches, catalog)}.get(expected, False)


# shortcut: caster/wheel vocabulary, tested on Colson only; move to per-industry config when a second industry is planned
# D12 waivers: phrase -> fields it accepts any value of. A recommend-several text must contain the phrase; no other text may.
WAIVERS = {"any size": {"wheel_diameter", "tread_width"}, "swivel or rigid": {"fastening_type", "caster_type"}}
# shortcut: caster/wheel vocabulary, tested on Colson only; move to per-industry config when a second industry is planned
# question targets prefer these fields, in this order (brief: product_type + size + one distinguishing attribute)
PRIORITY = ["product_type", "wheel_diameter", "tread_width", "series", "wheel_type", "caster_type", "fastening_type"]
KINDS = ["one", "several", "clarify", "no_match"]  # picked round-robin: n/4 each when the catalog allows
EXPECTED = {"one": "recommend", "several": "recommend", "clarify": "clarify", "no_match": "no_match"}
_LIST = re.compile(r"\b(?:all|list|every)\b|\bwhich\b[^?]*\bdo you (?:have|carry|sell|offer|stock)\b", re.I)
_WORDS = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+(?:'[^\W\d_]+)?")  # contractions are one word: "i'm"
_SYMBOLS = re.compile(r"[<>~+=%#*&]|\d\s*['’]")  # can change a value: ">10", "10+", "10%", 10' (feet)
# owner C1: a rewrite may only use the spec's own words plus these; anything else could add a requirement
GLUE = set("""a an the i i'm i'd i've what's me my we our us you your do does have has need want looking look for what which would
recommend suggest should could can use get buy pick choose one with is it that this to and of please hi hello help find
best part what's""".split())
INCH_WORDS = {"inch", "inches", "in"}


def _tokens(text):
    return _WORDS.findall(str(text).casefold().replace("’", "'"))


def _unknown(rec, c):
    """Code can't tell whether rec meets c: its value is null, or numeric in a unit that can't be compared.
    A text difference is a real mismatch (owner I1), even though _match returns None for free text."""
    fact = _facts(rec).get(c["field"]) or {}
    if fact.get("value") is None:
        return True
    return _num(fact["value"]) is not None and _num(c["value"]) is not None and \
        _match(fact["value"], fact.get("unit"), c["value"], c.get("unit"), c["field"]) is None


def unlisted_parts(catalog: dict, pages: list[dict]) -> dict:
    """D87: part numbers on the crawled pages that the catalog left out (score._codes), each with the passages that might state
    its specs: those naming it, and those on its page naming no part. D87b: text on most pages (a footer) lends no page evidence."""
    listed = {normalize_sku(s["sku"]) for s in catalog.get("skus", [])}
    shortest = _shortest(catalog)
    on = Counter(x for p in pages for x in {q["text"] for q in p.get("passages", [])})
    sitewide = {x for x, k in on.items() if k >= max(3, len(pages) / 2)}
    shared = [x for x in sitewide if not _codes(x, shortest)]  # D87c: a site-wide code is read with the other site-wide text
    out = {}
    for p in pages:
        texts = [q["text"] for q in p.get("passages", [])]
        named = [_codes(x, shortest) for x in texts]
        free = [x for x, n in zip(texts, named) if not n]
        for x, n in zip(texts, named):
            for t in n:
                if normalize_sku(t) not in listed:
                    out.setdefault(t, set()).update([x, *shared] if x in sitewide else [x, *free])
    return out


def _maybe(unlisted):
    """D87: constraints -> might an unlisted part meet them all? It might when its passages state every value (units ignored)."""
    texts, hits = set().union(*unlisted.values()), {}

    def check(cons):
        for c in cons:
            k = json.dumps(c["value"])
            if k not in hits:  # cached per value: up to MAX_COMBOS checks per catalog
                said = {x for x in texts if _states(x, c["value"])}
                hits[k] = {t for t, xs in unlisted.items() if not xs.isdisjoint(said)}
        return bool(set(unlisted).intersection(*(hits[json.dumps(c["value"])] for c in cons)))
    return check


def _complete(cons, matches, catalog, maybe=lambda cons: False):
    """No SKU outside matches might still meet every constraint: else a one/several/no_match key could leave it out.
    D87: nor might a part number the catalog left out (maybe)."""
    return not maybe(cons) and not any(s["sku"] not in matches and all(_satisfies(s, c, None) or _unknown(s, c) for c in cons)
                   for s in catalog.get("skus", []))


def _usable(rec):
    """Fields a question may constrain: stated scalar values, no ratings (conditions unknown), no identity fields."""
    return {f: x for f, x in _facts(rec).items()
            if f not in RATING_FIELDS | {"part_number"} and isinstance(x, dict) and not isinstance(x.get("value"), bool)
            and isinstance(x.get("value"), (str, int, float)) and str(x["value"]).strip()}


def _prio(f):
    return (PRIORITY.index(f) if f in PRIORITY else len(PRIORITY), f)


def _num_value(n):
    return int(n) if float(n).is_integer() else n


def _key(cons):
    return json.dumps(cons, sort_keys=True)


MAX_FIELDS, MAX_COMBOS = 6, 5000  # work caps so a 200-SKU x 15-field catalog stays well under the request budget


def _match_specs(catalog, skus, fields, maybe=lambda cons: False):
    """recommend-one / several / clarify targets: constraint sets copied from real SKUs, product_type + up to 3 fields
    (of the SKU's first MAX_FIELDS fields by priority; at most MAX_COMBOS sets in SKU order)."""
    combos, seen = [], set()
    need_pt = any(s.get("product_type") for s in skus)
    for s in skus:
        if len(combos) >= MAX_COMBOS:
            break
        u = _usable(s)
        if need_pt and "product_type" not in u:
            continue
        base = ["product_type"] if "product_type" in u else []
        rest = sorted((f for f in u if f != "product_type"), key=_prio)[:MAX_FIELDS]
        for k in range(1, 4):  # product_type alone is never a question: it needs one more constraint
            for extra in itertools.combinations(rest, k):
                cons = [_clean({"field": f, "value": u[f]["value"], "unit": u[f].get("unit")}, fields) for f in base + list(extra)]
                if None not in cons and _key(cons) not in seen:
                    seen.add(_key(cons))
                    combos.append(cons)
    # sizes first, then fewest constraints, then field priority, then value: stable for a given catalog
    combos.sort(key=lambda cs: (not any(_num(c["value"]) is not None for c in cs), len(cs),
                                [_prio(c["field"]) for c in cs], [str(c["value"]) for c in cs]))
    out, used = {k: [] for k in KINDS[:3]}, set()

    def add(kind, cons, matches, waivers=()):
        if (kind, tuple(matches)) not in used:  # one question per distinct answer set and kind
            used.add((kind, tuple(matches)))
            out[kind].append({"kind": kind, "constraints": cons, "matches": matches, "waivers": list(waivers)})

    for cons in combos:
        m = acceptable_skus(cons, catalog)
        diff = _differing(m, catalog)
        complete = _complete(cons, m, catalog, maybe)
        if len(m) == 1 and complete:
            add("one", cons, m)
        elif len(m) > 1 and not diff and complete:
            add("several", cons, m)
        elif len(m) > 1 and diff - RATING_FIELDS:
            # groups that differ only in a rating are skipped: the questions never ask about ratings (see report)
            add("clarify", cons, m)
            waivers = [w for w, fs in WAIVERS.items() if fs & diff]
            waived = set().union(*(WAIVERS[w] for w in waivers))
            if diff <= waived and not waived & {c["field"] for c in cons} and complete:
                add("several", cons, m, waivers)
    return out


def _no_match_specs(catalog, skus, fields, maybe=lambda cons: False):
    """Sizes between listed sizes of a product type (or just above a lone size), and series in sizes they don't come in."""
    gaps, series_sizes = [], []
    for pt in sorted({s.get("product_type") for s in skus}, key=str):
        recs = [s for s in skus if s.get("product_type") == pt]
        pt_con = [{"field": "product_type", "value": pt, "unit": None}] if pt is not None else []
        size_fields = sorted({f for s in recs for f, x in _usable(s).items() if _num(x["value"]) is not None}, key=_prio)
        for f in size_fields:
            for unit in sorted({_usable(s)[f].get("unit") for s in recs if f in _usable(s)}, key=str):
                have = [s for s in recs if f in _usable(s) and _usable(s)[f].get("unit") == unit and _num(_usable(s)[f]["value"]) is not None]
                vals = sorted({_num(_usable(s)[f]["value"]) for s in have})
                if not vals:  # this unit has only text values ("Soft"): no sizes to place a gap between
                    continue
                mids = [((a + b) // 2 if a < (a + b) // 2 < b else (a + b) / 2) for a, b in zip(vals, vals[1:])] or [vals[-1] + 1]
                gaps += [pt_con + [{"field": f, "value": _num_value(v), "unit": unit}] for v in mids]
                by_series = {}
                for s in have:
                    if "series" in _usable(s):
                        by_series.setdefault(str(_usable(s)["series"]["value"]), set()).add(_num(_usable(s)[f]["value"]))
                for name, sizes in sorted(by_series.items()):
                    series_sizes += [pt_con + [{"field": "series", "value": name, "unit": None},
                                               {"field": f, "value": _num_value(v), "unit": unit}] for v in vals if v not in sizes]
    out, seen = [], set()
    for cons in itertools.chain.from_iterable(itertools.zip_longest(gaps, series_sizes)):  # alternate the two kinds
        cons = cons and [_clean(c, fields) for c in cons]
        if cons and None not in cons and _key(cons) not in seen and _consistent("no_match", acceptable_skus(cons, catalog), cons, catalog) \
                and _complete(cons, [], catalog, maybe):
            seen.add(_key(cons))
            out.append({"kind": "no_match", "constraints": cons, "matches": [], "waivers": []})
    return out


def _specs(catalog, n, pages=()):
    """Code picks every question target and its answer key; deterministic for a given catalog (inputs sorted, no randomness)."""
    skus = sorted(catalog.get("skus", []), key=lambda s: s["sku"])
    fields = {f for s in skus for f, x in _facts(s).items() if (x or {}).get("value") is not None}
    maybe = _maybe(unlisted_parts(catalog, pages))
    queues = {**_match_specs(catalog, skus, fields, maybe), "no_match": _no_match_specs(catalog, skus, fields, maybe)}
    picked, i = [], 0
    while len(picked) < n and any(queues.values()):
        q = queues[KINDS[i % 4]]
        if q:
            picked.append(q.pop(0))
        i += 1
    return [{**s, "id": f"q_{j}"} for j, s in enumerate(picked, 1)]


def _template(spec):
    """Plain-English fallback; always passes _verify (tested)."""
    cons = spec["constraints"]
    pt = next((str(c["value"]) for c in cons if c["field"] == "product_type"), "part")
    parts = [f"{c['field'].replace('_', ' ')} {c['value']}" + (f" {c['unit']}" if c["unit"] else "") for c in cons if c["field"] != "product_type"]
    said = (" with " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])) if parts else ""
    text = f"I'm looking for {'an' if pt[:1].lower() in 'aeiou' else 'a'} {pt}{said}."
    text += "".join(f" {w.capitalize()} is fine." for w in spec["waivers"])
    return text + " What would you recommend?"  # one ending for every type: no type cue


def _rejected(text, spec, catalog):
    """Why a rewrite is rejected, or None. It may change wording only: every value stated, each unitless size after its own
    label, the same waivers, and outside the values and waiver phrases only glue words and field labels (owner C1)."""
    if not isinstance(text, str) or not text.strip() or len(text) > 400:
        return "missing or too long"
    if _LIST.search(text) or _SYMBOLS.search(text):
        return "list request or value-changing symbol"  # a clarify asks for a pick, never a list; same for every type
    cons, low = spec["constraints"], text.casefold().replace("’", "'")
    if not all(any(_states(text, c["value"], u) for u in (["in", "inch", '"'] if c["unit"] == "in" else [c["unit"]])) for c in cons):
        return "a value is missing"
    # unit null: no unit word, so the size follows its own label ("wheel diameter 10"); D11 inches are ground truth only
    for c in cons:
        if c["unit"] is None and _num(c["value"]) is not None and not re.search(
                rf"(?<!\w){re.escape(c['field'].replace('_', ' '))}\s+{re.escape(str(c['value']))}(?!\w|\.\d)", low):
            return f"{c['value']} does not follow its label {c['field']}"
    if any((w in low) != (w in spec["waivers"]) for w in WAIVERS):
        return "waiver added or missing"
    inch = any(c["unit"] == "in" for c in cons)
    if '"' in text and not inch:
        return "inch mark on a unitless size"
    # remove the values and waiver phrases (longest first); what is left may not reuse their words, e.g. "rigid", "max"
    rest = low
    for phrase in sorted(spec["waivers"] + [str(c["value"]).casefold() for c in cons], key=len, reverse=True):
        rest = re.sub(rf"(?<![\w.]){re.escape(phrase)}(?!\w|\.\d)", " ", rest)
    allowed = GLUE | {"fine"} | {t for c in cons for t in _tokens(c["field"].replace("_", " "))}
    allowed |= INCH_WORDS if inch else {t for c in cons for t in _tokens(c["unit"] or "")}
    extra = set(_tokens(rest)) - allowed
    if extra:
        return f"words outside the allowlist: {sorted(extra)}"
    for s in catalog.get("skus", []):
        pn = ((s.get("fields") or {}).get("part_number") or {}).get("value")
        # shortcut: ids under 4 chars are not checked (they collide with words); the allowlist still rejects most ids
        if any(isinstance(t, str) and len(t) >= 4 and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text, re.I) for t in (s["sku"], pn)):
            return "part number"
    return None


def _verify(text, spec, catalog):
    return _rejected(text, spec, catalog) is None


def _text(spec, text, catalog):
    why = _rejected(text, spec, catalog)
    if why is None:
        return text
    if text is not None:
        log.debug("rewrite %s rejected: %s", spec["id"], why)  # for tuning the allowlist; output shape unchanged
    return _template(spec)


def draft_questions(catalog: dict, n=12, ask=ask, pages=()) -> list[dict]:
    specs = _specs(catalog, n, pages)
    if not specs:
        return []
    brief = [{"id": s["id"], "must_include": s["waivers"],
              "requirements": [{"field": c["field"], "value": c["value"], "unit": c["unit"]} for c in s["constraints"]]} for s in specs]
    out = ask("gemini", GEMINI_MODEL, PROMPT.replace("{specs}", json.dumps(brief, indent=1)), PROMPT_VERSION)
    got = (out.get("parsed") or {}).get("questions") if out.get("status") == "ok" else None  # D16; errors -> all templates
    texts = {d["id"]: d.get("text") for d in got if isinstance(d, dict) and isinstance(d.get("id"), str)} if isinstance(got, list) else {}
    return [{"id": s["id"], "text": _text(s, texts.get(s["id"]), catalog),
             "constraints": s["constraints"], "acceptable_skus": s["matches"] if EXPECTED[s["kind"]] == "recommend" else [],
             "expected_response": EXPECTED[s["kind"]]} for s in specs]
