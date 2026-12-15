import re

from backend.audit.crawl import normalize, page_key

SPEC_ROW = re.compile(r"^[^|]+ \| [^|]+$")  # two-cell table row, e.g. "Wheel Diameter | 8"


def _tokens(s):
    # D87: a plural s is dropped, so "caster" meets "Casters" ("glass" keeps its s)
    return {t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t
            for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) >= 3 or t.isdigit()}


def _key(url):
    return page_key(url)


def retrieve(question_text, start_page_id, pages, max_extra=4, max_hops=3, max_chars=12000):
    """Best-first walk from the start page; visited includes the start page."""
    by_id = {p["id"]: p for p in pages}
    by_url = {normalize(p["url"]): p for p in pages}
    # one page per URL: prefer the query-less copy (old snapshots), else the lowest id
    canon = {}
    for p in sorted(pages, key=lambda p: ("?" in p["url"], p["id"])):
        canon.setdefault(_key(p["url"]), p)
    q = _tokens(question_text)
    visited, frontier = ([start_page_id] if start_page_id in by_id else []), {}

    def expand(page, hop):
        if hop >= max_hops:
            return
        for link in page.get("links", []):
            t = by_url.get(normalize(link["to_url"])) or canon.get(_key(link["to_url"]))
            t = t and canon[_key(t["url"])]
            if t and _key(t["url"]) not in seen:
                score = len(q & _tokens(link.get("anchor", "") + " " + t.get("title", "")))
                best = frontier.get(t["id"])
                if best is None or (-score, hop + 1) < (-best[0], best[1]):
                    frontier[t["id"]] = (score, hop + 1)

    def has_spec(pid):
        return any(SPEC_ROW.match(p["text"]) for p in by_id[pid].get("passages", []))

    seen = {_key(by_id[i]["url"]) for i in visited}
    if visited:
        expand(by_id[start_page_id], 0)
    while frontier and len(visited) - 1 < max_extra:  # start page is not an extra
        pid = min(frontier, key=lambda i: (-frontier[i][0], not has_spec(i), i))  # D87: on a tie, a page with spec rows first
        _, hop = frontier.pop(pid)
        visited.append(pid)
        seen.add(_key(by_id[pid]["url"]))
        expand(by_id[pid], hop)

    passages, used = [], 0
    # spec pages first so a long start page can't crowd them out of max_chars; stable sort keeps visited order
    for pid in sorted(visited, key=lambda i: not has_spec(i)):
        page = by_id[pid]
        for ps in page.get("passages", []):
            if used + len(ps["text"]) > max_chars:  # stop at first overflow, by design
                return {"visited": visited, "passages": passages}
            used += len(ps["text"])
            passages.append({"id": ps["id"], "text": ps["text"], "url": page["url"]})
    return {"visited": visited, "passages": passages}
