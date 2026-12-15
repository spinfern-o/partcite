from backend.audit.crawl import snapshot
from backend.audit.retrieve import retrieve


def fake_site(url):  # copy of tests/test_crawl.py fixture
    n = 0 if url.endswith("/") else int(url.rsplit("/", 1)[1])
    return f"""<html><body><p>page {n}</p>
    <a href="/{n + 1}">next</a><a href="/#top">home</a>
    <a href="https://other.com/x">away</a></body></html>"""


def site(max_hops=10):
    return snapshot(["colsongroup.com"], max_hops=max_hops, fetch=fake_site)["pages"]


def test_at_most_four_extra_pages():
    pages = site()
    r = retrieve("page", pages[0]["id"], pages)
    assert len(r["visited"]) - 1 <= 4


def test_at_most_three_hops():
    pages = site()
    r = retrieve("page", pages[0]["id"], pages)
    assert r["visited"] == [p["id"] for p in pages[:4]]


def test_deterministic():
    pages = site()
    assert retrieve("page", pages[0]["id"], pages) == retrieve("page", pages[0]["id"], pages)


def test_absent_url_never_visited():
    pages = site()
    r = retrieve("page", pages[0]["id"], pages[:2])  # page 3 links to page 2, not in list
    assert set(r["visited"]) <= {p["id"] for p in pages[:2]}


def test_different_starts_differ():
    pages = site()
    a = retrieve("page", pages[0]["id"], pages)
    b = retrieve("page", pages[5]["id"], pages)
    assert a["visited"] != b["visited"]


def test_max_chars_respected():
    pages = site()
    r = retrieve("page", pages[0]["id"], pages, max_chars=12)
    assert sum(len(p["text"]) for p in r["passages"]) <= 12
    assert all({"id", "text", "url"} <= set(p) for p in r["passages"])


def test_ranks_by_shared_tokens():
    mk = lambda i, title, links: {"id": f"page_{i}", "url": f"https://x.com/{i}", "title": title,
                                  "passages": [{"id": f"page_{i}_p0", "text": title}], "links": links}
    pages = [mk(1, "Home", [{"to_url": "https://x.com/2", "anchor": "About"},
                            {"to_url": "https://x.com/3", "anchor": "Caster load"}]),
             mk(2, "About", []), mk(3, "Caster specs", [])]
    r = retrieve("caster load rating", "page_1", pages, max_extra=1)
    assert r["visited"] == ["page_1", "page_3"]


def _mk(i, links=(), passages=("t",), title="T"):
    return {"id": f"page_{i}", "url": f"https://x.com/{i}", "title": title, "links": list(links),
            "passages": [{"id": f"page_{i}_p{j}", "text": t} for j, t in enumerate(passages)]}


def _l(*ids):
    return [{"to_url": f"https://x.com/{i}", "anchor": "a"} for i in ids]


def test_unknown_start_is_empty():
    assert retrieve("q", "nope", site()) == {"visited": [], "passages": []}


def test_tie_broken_by_page_id():
    pages = [_mk(1, _l(3, 2)), _mk(2), _mk(3)]
    assert retrieve("zzz", "page_1", pages, max_extra=1)["visited"] == ["page_1", "page_2"]


def test_no_links_and_no_passages_ok():
    pages = [_mk(1, _l(2), passages=()), _mk(2, links=())]
    r = retrieve("q", "page_1", pages)
    assert r["visited"] == ["page_1", "page_2"] and [p["id"] for p in r["passages"]] == ["page_2_p0"]


def test_fanout_capped_and_start_not_extra():
    pages = [_mk(1, _l(2, 3, 4, 5, 6, 7)), *[_mk(i) for i in range(2, 8)]]
    r = retrieve("q", "page_1", pages)
    assert len(r["visited"]) == 5 and r["visited"][0] == "page_1"


def test_fragment_link_matches_page():
    pages = [_mk(1, [{"to_url": "https://x.com/3#specs", "anchor": "a"}]), _mk(3)]
    assert retrieve("q", "page_1", pages)["visited"] == ["page_1", "page_3"]


def test_numeric_tokens_rank_links():
    def link(i, a): return {"to_url": f"https://x.com/{i}", "anchor": a}
    pages = [_mk(1, [link(2, "8 x 2 Wheel"), link(3, "12 x 3 Wheel")]), _mk(2), _mk(3)]
    assert retrieve("12 inch wheel", "page_1", pages, max_extra=1)["visited"] == ["page_1", "page_3"]


def test_spec_row_page_filled_first():
    pages = [_mk(1, _l(2), passages=("x" * 110,)), _mk(2, passages=("Wheel Diameter | 8",))]
    r = retrieve("q", "page_1", pages, max_chars=120)
    assert r["visited"] == ["page_1", "page_2"]
    assert "Wheel Diameter | 8" in [p["text"] for p in r["passages"]]


def test_query_string_duplicates_visited_once():
    def u(i, q=""): return {"id": f"page_{i}", "url": f"https://x.com/p{q}", "title": "T", "links": [],
                            "passages": [{"id": f"page_{i}_p0", "text": "t"}]}
    home = _mk(1, [{"to_url": "https://x.com/p?setCurrencyId=1", "anchor": "a"},
                   {"to_url": "https://x.com/p?setCurrencyId=2", "anchor": "a"},
                   {"to_url": "https://x.com/q?a=1", "anchor": "a"},
                   {"to_url": "https://x.com/q?a=2", "anchor": "a"}])
    pages = [home, u(4, "?setCurrencyId=1"), u(3), u(2, "?setCurrencyId=2"),
             {**_mk(6), "url": "https://x.com/q?a=2"}, {**_mk(5), "url": "https://x.com/q?a=1"}]
    # noise params (currency) fold into the plain page; other queries (?a=1, ?a=2) are different pages
    assert retrieve("q", "page_1", pages)["visited"] == ["page_1", "page_3", "page_5", "page_6"]


def test_link_to_www_twin_reaches_page():  # D69
    pages = [_mk(1, [{"to_url": "https://www.x.com/2", "anchor": "a"}]), _mk(2)]
    assert retrieve("q", "page_1", pages)["visited"] == ["page_1", "page_2"]



# D87: a plural s is folded on both sides, and on a tie a page with spec rows goes first (on a live caster site this took most runs from missing to reaching a matching page)
def test_plural_meets_singular():
    pages = [_mk(1, [{"to_url": "https://x.com/2", "anchor": "About"}, {"to_url": "https://x.com/3", "anchor": "Casters"}]),
             _mk(2, title="About"), _mk(3, title="Casters")]
    assert retrieve("caster with wheel diameter 5", "page_1", pages, max_extra=1)["visited"] == ["page_1", "page_3"]


def test_tie_goes_to_a_page_with_spec_rows():
    pages = [_mk(1, _l(2, 3)), _mk(2), _mk(3, passages=("Wheel Diameter | 8",))]
    assert retrieve("zzz", "page_1", pages, max_extra=1)["visited"] == ["page_1", "page_3"]
