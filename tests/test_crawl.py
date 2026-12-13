import requests
from backend.audit.crawl import snapshot, save_pages, pick_start_pages


def fake_ok(url):
    return "<html><head><title>Robotics Casters</title></head></html>"


def fake_403(url):
    response = requests.Response()
    response.status_code = 403
    raise requests.exceptions.HTTPError(response=response)


def fake_timeout(url):
    raise requests.exceptions.Timeout()

def test_403_goes_to_unreachable():
    result = snapshot(["colsongroup.com"], fetch=fake_403)
    assert result["unreachable"][0]["reason"] == 403
    assert result["error"] == "couldn't read this site"


def test_timeout_does_not_crash():
    result = snapshot(["colsongroup.com"], fetch=fake_timeout)
    assert result["unreachable"][0]["reason"] == "timeout or connection error"

def fake_site(url):
    # page n links to n+1, back to the home page, and off-site
    n = 0 if url.endswith("/") else int(url.rsplit("/", 1)[1])
    return f"""<html><body><p>page {n}</p>
    <a href="/{n + 1}">next</a><a href="/#top">home</a>
    <a href="https://other.com/x">away</a></body></html>"""


def test_follows_links_up_to_max_hops():
    result = snapshot(["colsongroup.com"], fetch=fake_site)
    urls = [p["url"] for p in result["pages"]]
    assert urls == ["https://colsongroup.com/", "https://colsongroup.com/1",
                    "https://colsongroup.com/2", "https://colsongroup.com/3"]
    assert max(p["hop"] for p in result["pages"]) == 3


def test_never_more_than_max_pages():
    result = snapshot(["colsongroup.com"], max_hops=100, fetch=fake_site)
    assert len(result["pages"]) == 40
    assert len({p["url"] for p in result["pages"]}) == 40


def test_table_rows_become_passages():
    html = "<html><body><table><tr><td>Load capacity</td><td>600 lb</td></tr></table></body></html>"
    page = snapshot(["x.com"], fetch=lambda u: html)["pages"][0]
    assert any(p["text"] == "Load capacity | 600 lb" for p in page["passages"])


def test_nav_header_footer_removed():
    html = "<html><body><nav><li>Home</li></nav><header><p>Hdr</p></header><p>Real text</p><footer><p>Ftr</p></footer></body></html>"
    texts = [p["text"] for p in snapshot(["x.com"], fetch=lambda u: html)["pages"][0]["passages"]]
    assert texts == ["Real text"]


def test_snapshot_writes_no_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    snapshot(["x.com"], fetch=lambda u: "<p>a</p>")
    assert list(tmp_path.iterdir()) == []


def test_time_budget_stops_crawl():
    ticks = iter(range(0, 1000, 30))           # each fetch "takes" 30 s
    result = snapshot(["x.com"], fetch=fake_site, clock=lambda: next(ticks))
    assert len(result["pages"]) <= 2


def test_robots_disallowed_goes_to_unreachable():
    result = snapshot(["x.com"], fetch=fake_site, robots=lambda u: False)
    assert result["unreachable"][0]["reason"] == "robots.txt"
    assert result["error"] == "couldn't read this site"


def test_pdf_labelled():
    def pdf(u): raise ValueError("pdf (not read yet)")
    assert snapshot(["x.com"], fetch=pdf)["unreachable"][0]["reason"] == "pdf (not read yet)"


def test_pick_start_pages_prefers_catalog_link():
    pages = [{"id": "page_001", "url": "https://x.com/", "title": "Home",
              "links": [{"to_url": "https://x.com/about", "anchor": "About us"},
                        {"to_url": "https://x.com/guide", "anchor": "Caster selection guide"}]},
             {"id": "page_002", "url": "https://x.com/about", "title": "About", "links": []},
             {"id": "page_003", "url": "https://x.com/guide", "title": "Guide", "links": []}]
    assert pick_start_pages("x.com", pages) == ["https://x.com/", "https://x.com/guide"]


def test_save_pages_writes_json(tmp_path):
    path = save_pages("x.com", [{"id": "page_001"}], tmp_path)
    assert path == tmp_path / "data" / "x.com" / "pages.json" and path.exists()


def test_links_inside_nav_still_followed():
    pages = {"https://x.com/": '<nav><a href="/a">A</a></nav><p>home</p>',
             "https://x.com/a": "<p>deep</p>"}
    result = snapshot(["x.com"], fetch=pages.__getitem__)
    assert [p["url"] for p in result["pages"]] == ["https://x.com/", "https://x.com/a"]
    assert [p["text"] for p in result["pages"][0]["passages"]] == ["home"]


def site_of(pages):
    return lambda u: pages[u]


def test_product_links_beat_about_links_under_page_cap():
    about = "".join(f'<a href="/about/{c}">About {c}</a>' for c in "abcde")
    prods = '<a href="/products/abc123x">A</a><a href="/products/xyz789q">B</a>'
    pages = {"https://x.com/": f"<p>home</p>{about}{prods}"}
    for c in "abcde":
        pages[f"https://x.com/about/{c}"] = "<p>about</p>"
    pages["https://x.com/products/abc123x"] = "<p>a</p>"
    pages["https://x.com/products/xyz789q"] = "<p>b</p>"
    urls = [p["url"] for p in snapshot(["x.com"], max_pages=3, fetch=site_of(pages))["pages"]]
    assert urls[1:] == ["https://x.com/products/abc123x", "https://x.com/products/xyz789q"]


def test_careers_fetched_after_product_link():
    pages = {"https://x.com/": '<p>home</p><a href="/careers">Jobs</a><a href="/products/abc123x">P</a>',
             "https://x.com/careers": "<p>c</p>", "https://x.com/products/abc123x": "<p>p</p>"}
    urls = [p["url"] for p in snapshot(["x.com"], fetch=site_of(pages))["pages"]]
    assert urls.index("https://x.com/products/abc123x") < urls.index("https://x.com/careers")


def test_crawl_order_is_deterministic():
    pages = {"https://x.com/": '<p>home</p><a href="/b">b</a><a href="/careers">c</a><a href="/38pm08228sto">p</a><a href="/a">a</a>'}
    for p in ("b", "careers", "38pm08228sto", "a"):
        pages[f"https://x.com/{p}"] = f"<p>{p}</p>"
    run = lambda: [p["url"] for p in snapshot(["x.com"], fetch=site_of(pages))["pages"]]
    assert run() == run()


def test_part_number_beats_product_word_category():
    pages = {"https://x.com/": '<p>home</p><a href="/casters">Casters</a><a href="/c/wheel-38pm08228sto">W</a>',
             "https://x.com/casters": "<p>c</p>", "https://x.com/c/wheel-38pm08228sto": "<p>p</p>"}
    urls = [p["url"] for p in snapshot(["x.com"], fetch=site_of(pages))["pages"]]
    assert urls[1] == "https://x.com/c/wheel-38pm08228sto"


def test_nav_link_seen_on_three_pages_goes_last():
    nav = '<a href="/menu">Menu</a>'
    pages = {"https://x.com/": f'<p>h</p><a href="/a">a</a><a href="/b">b</a><a href="/c">c</a>',
             "https://x.com/a": f'<p>a</p>{nav}<a href="/z">z</a>', "https://x.com/z": "<p>z</p>", "https://x.com/b": f"<p>b</p>{nav}",
             "https://x.com/c": f"<p>c</p>{nav}", "https://x.com/menu": "<p>m</p>"}
    urls = [p["url"] for p in snapshot(["x.com"], fetch=site_of(pages))["pages"]]
    assert urls[-1] == "https://x.com/menu" and len(urls) == 6


def test_demoted_link_still_fetched_when_nothing_better():
    pages = {"https://x.com/": '<p>h</p><a href="/careers">c</a>', "https://x.com/careers": "<p>c</p>"}
    assert len(snapshot(["x.com"], fetch=site_of(pages))["pages"]) == 2


def test_junk_check_uses_path_not_anchor():
    pages = {"https://x.com/": '<p>h</p><a href="/zzz">Plain</a><a href="/info">About this product</a>',
             "https://x.com/zzz": "<p>z</p>", "https://x.com/info": "<p>i</p>"}
    urls = [p["url"] for p in snapshot(["x.com"], fetch=site_of(pages))["pages"]]
    assert urls[1] == "https://x.com/info"


# SSRF guard: DNS and requests are mocked, no network
import socket as _socket
import pytest
from backend.audit import crawl as _crawl


def _dns(monkeypatch, table):
    def gai(host, port, **kw):
        return [(2, 1, 6, "", (table.get(host, "93.184.216.34"), port))]
    monkeypatch.setattr(_crawl.socket, "getaddrinfo", gai)


@pytest.mark.parametrize("url", ["http://localhost/", "http://127.0.0.1/", "http://10.0.0.5/", "http://169.254.169.254/latest",
                                 "http://[::1]/", "http://0.0.0.0/"])
def test_private_hosts_blocked(monkeypatch, url):
    _dns(monkeypatch, {"localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "10.0.0.5": "10.0.0.5",
                       "169.254.169.254": "169.254.169.254", "::1": "::1", "0.0.0.0": "0.0.0.0"})
    monkeypatch.setattr(_crawl.requests, "get", lambda *a, **k: pytest.fail("fetched"))
    with pytest.raises(ValueError, match="blocked address"):
        _crawl.fetch_html(url)
    assert snapshot([url], fetch=_crawl.fetch_html)["unreachable"][0]["reason"] == "blocked address"


def test_redirect_to_private_ip_blocked(monkeypatch):
    _dns(monkeypatch, {"evil.test": "10.0.0.5", "good.test": "93.184.216.34", "www.good.test": "10.0.0.5"})

    class R:
        status_code, headers = 302, {"Location": "http://www.good.test/x"}
        close = lambda self: None
    calls = []
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: calls.append((url, k["allow_redirects"])) or R())
    with pytest.raises(ValueError, match="blocked address"):
        _crawl.fetch_html("http://good.test/")
    assert calls == [("http://good.test/", False)]


def test_redirect_cross_site_and_loop_rejected(monkeypatch):
    _dns(monkeypatch, {})

    class R:
        status_code, headers = 301, {"Location": "https://other.test/"}
        close = lambda self: None
    monkeypatch.setattr(_crawl.requests, "get", lambda *a, **k: R())
    with pytest.raises(ValueError, match="another domain"):
        _crawl.fetch_html("https://good.test/")
    R.headers = {"Location": "/again"}
    with pytest.raises(ValueError, match="too many"):
        _crawl.fetch_html("https://good.test/")


def test_non_http_scheme_blocked(monkeypatch):
    _dns(monkeypatch, {})
    with pytest.raises(ValueError, match="blocked address"):
        _crawl.check_public("ftp://x.test/")


def test_seeds_first_and_deduped():
    seen = []
    pages = {"https://x.com/": '<a href="/p1">p1</a><a href="/p2">p2</a>', "https://x.com/b": "<p>b</p>", "https://x.com/p1": "<p>1</p>", "https://x.com/p2": "<p>2</p>"}
    def f(u):
        seen.append(u)
        return pages[u]
    snapshot(["x.com", "x.com/b", "https://x.com/b"], max_pages=2, fetch=f)
    assert seen == ["https://x.com/", "https://x.com/b"]  # second seed not starved by the home page's links; duplicate dropped


def test_dns_lookup_bounded(monkeypatch):
    import threading
    gate = threading.Event()
    monkeypatch.setattr(_crawl.socket, "getaddrinfo", lambda *a, **k: gate.wait(5) or [])
    with pytest.raises(ValueError, match="dns timeout"):
        _crawl.check_public("https://slow.test/", timeout=0.05)
    gate.set()


def test_safe_get_total_deadline_across_hops(monkeypatch):
    _dns(monkeypatch, {})
    now = [0.0]
    seen = []

    class R:
        status_code, headers = 302, {"Location": "/next"}
        close = lambda self: None

    def get(url, timeout, **k):
        seen.append(timeout)
        now[0] += 4  # each hop "takes" 4 s
        return R()
    monkeypatch.setattr(_crawl.requests, "get", get)
    with pytest.raises(ValueError, match="timeout"):
        _crawl.safe_get("https://good.test/", 10, clock=lambda: now[0])
    assert seen == [10, 6, 2]  # each hop gets only what is left; chain stops at the deadline


def test_crawl_starts_no_page_without_budget():
    now, fetched = [0], []

    def f(u):
        fetched.append(u)
        now[0] += 31  # first page ends with 14 s of the 45 s left: less than one page's worst case (15 s)
        return '<a href="/b">b</a><p>x</p>'
    snapshot(["x.com"], max_seconds=45, fetch=f, clock=lambda: now[0])
    assert fetched == ["https://x.com/"]


def test_each_seed_gets_its_share():
    pages = {"https://x.com/a": "<p>a</p>" + "".join(f'<a href="/a/x{i:05d}">p</a>' for i in range(100)),
             "https://x.com/b": "<p>b</p>" + "".join(f'<a href="/b/{i}">p</a>' for i in range(10))}
    order = []
    def f(u):
        order.append(u)
        return pages.get(u, "<p>leaf</p>")
    result = snapshot(["x.com/a", "x.com/b"], fetch=f)
    assert [u.split("/")[3] for u in order[:6]] == ["a", "b", "a", "b", "a", "b"]
    assert {f"https://x.com/b/{i}" for i in range(10)} <= set(order)
    assert len(result["pages"]) == 40


def test_link_both_seeds_have_is_in_b_queue_too():
    pages = {"https://x.com/a": "<p>a</p><a href=\"/listing\">Listing</a>" + "".join(f'<a href="/a/x{i:05d}">p</a>' for i in range(50)),
             "https://x.com/b": '<p>b</p><a href="/listing">View products</a>'}
    order = []
    def f(u):
        order.append(u)
        return pages.get(u, "<p>leaf</p>")
    snapshot(["x.com/a", "x.com/b"], fetch=f)
    assert order[3] == "https://x.com/listing"
    assert order.count("https://x.com/listing") == 1


def test_backup_seed_waits_for_given_seeds():
    pages = {"https://x.com/": "<p>h</p>" + "".join(f'<a href="/h/{i}">p</a>' for i in range(5)),
             "https://x.com/a": "<p>a</p>" + "".join(f'<a href="/a/{i}">p</a>' for i in range(3)),
             "https://x.com/b": "<p>b</p>" + "".join(f'<a href="/b/{i}">p</a>' for i in range(3))}
    order = []
    def f(u):
        order.append(u)
        return pages.get(u, "<p>leaf</p>")
    snapshot(["x.com", "x.com/a", "x.com/b"], fetch=f, backup=True)
    last_given = max(i for i, u in enumerate(order) if "/a" in u or "/b" in u)
    assert order[0] != "https://x.com/" and all(not u.startswith("https://x.com/h") and u != "https://x.com/" for u in order[:last_given + 1])
    assert {f"https://x.com/h/{i}" for i in range(5)} <= set(order)  # leftover budget goes to home's links


def test_backup_seed_crawled_when_given_seeds_unreadable():
    order = []
    def f(u):
        order.append(u)
        if u == "https://x.com/":
            return "<p>home</p>"
        raise ValueError("not an html page")
    result = snapshot(["x.com", "x.com/a"], fetch=f, backup=True)
    assert order == ["https://x.com/a", "https://x.com/"]
    assert [p["url"] for p in result["pages"]] == ["https://x.com/"]


def test_noise_query_params_dropped_others_kept():
    from backend.audit.crawl import normalize
    assert normalize("x.com/p?setCurrencyId=2&id=5&utm_source=a&PHPSESSID=z&sku=A1&variant=3") == "https://x.com/p?id=5&sku=A1&variant=3"
    assert normalize("https://x.com/p?utm_medium=e") == "https://x.com/p"
    assert normalize("https://x.com?a=1") == "https://x.com/?a=1"
    for u in ("https://x.com/p?id=5&gclid=1", "https://x.com?a=1", "x.com"):
        assert normalize(normalize(u)) == normalize(u)


def test_currency_copies_not_fetched():
    pages = {"https://x.com/": '<p>h</p><a href="/p?setCurrencyId=1">a</a><a href="/p?setCurrencyId=2">b</a><a href="/p">c</a>'}
    order = []
    def f(u):
        order.append(u)
        return pages.get(u, "<p>leaf</p>")
    snapshot(["x.com"], fetch=f)
    assert order == ["https://x.com/", "https://x.com/p"]


class Body(requests.Response):
    """Fake streamed response: yields chunks, advancing the fake clock by `step` s per chunk."""
    def __init__(self, chunks, now=None, step=0, ctype="text/html"):
        super().__init__()
        self.status_code, self.encoding = 200, "utf-8"
        self.headers["Content-Type"] = ctype
        self.chunks, self.now, self.step, self.closed = chunks, now, step, False

    def iter_content(self, size):
        for c in self.chunks:
            if self.now:
                self.now[0] += self.step
            yield c

    def close(self):
        self.closed = True


def test_slow_drip_body_stops_at_deadline(monkeypatch):
    _dns(monkeypatch, {})
    now = [0.0]
    r = Body((b"x" for _ in range(1000)), now, step=1)
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: k["stream"] and r)
    with pytest.raises(ValueError, match="^timeout$"):
        _crawl.safe_get("https://good.test/", 10, clock=lambda: now[0])
    assert r.closed and now[0] <= 12


def test_oversized_body_rejected(monkeypatch):
    _dns(monkeypatch, {})
    r = Body(b"x" * 65536 for _ in range(100))  # 6.5 MB
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: r)
    assert snapshot(["https://good.test/"], fetch=_crawl.fetch_html)["unreachable"][0]["reason"] == "page too large"
    assert r.closed


def test_body_read_and_text_kept(monkeypatch):
    _dns(monkeypatch, {})
    r = Body([b"<p>hello ", b"world</p>"])
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: r)
    assert _crawl.fetch_html("https://good.test/") == "<p>hello world</p>" and r.closed


def test_robots_body_capped_smaller(monkeypatch):
    _dns(monkeypatch, {})
    _crawl._robots_cache.clear()
    r = Body([b"User-agent: *\nDisallow: /\n" + b"#" * 600_000], ctype="text/plain")
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: r)
    assert _crawl.allowed_by_robots("https://big.test/x")  # too large: unreadable, treated as allowed
    _crawl._robots_cache.clear()
    r2 = Body([b"User-agent: *\nDisallow: /\n"], ctype="text/plain")
    monkeypatch.setattr(_crawl.requests, "get", lambda url, **k: r2)
    assert not _crawl.allowed_by_robots("https://big.test/x")
    _crawl._robots_cache.clear()


def test_pick_start_pages_matches_links_with_fragment_or_tracking():
    pages = [{"id": "page_001", "url": "https://x.com/", "title": "Home",
              "links": [{"to_url": "https://x.com/products#top", "anchor": "Products"},
                        {"to_url": "https://x.com/guide?utm_source=x", "anchor": "Selection guide"}]},
             {"id": "page_002", "url": "https://x.com/products", "title": "Products", "links": []},
             {"id": "page_003", "url": "https://x.com/guide", "title": "Guide", "links": []}]
    assert pick_start_pages("x.com", pages) == ["https://x.com/", "https://x.com/guide"]  # guide: 2 start words beat 1


def test_article_header_kept_site_header_dropped():
    html = ("<html><body><header><nav><a href='/'>Home</a></nav><p>Site banner</p></header>"
            "<main><article><header><h1>SKU X</h1></header><p>Body</p></article></main><footer><p>F</p></footer></body></html>")
    texts = [p["text"] for p in snapshot(["x.com"], fetch=lambda u: html)["pages"][0]["passages"]]
    assert texts == ["SKU X", "Body"]


def test_user_agent_names_partcite():
    assert _crawl.USER_AGENT == "Partcite/1.0 (+https://getpartcite.vercel.app)"


def test_pick_start_pages_skips_news_and_counts_caster_words():  # Hamilton home page
    links = [("https://x.com/Top-Menu/Resources/New-Products", "New Products"), ("https://x.com/casters", "Casters"),
             ("https://x.com/wheels", "Wheels"), ("https://x.com/cad", "CAD Drawings")]
    pages = [{"id": "page_001", "url": "https://x.com/", "title": "Home", "links": [{"to_url": u, "anchor": a} for u, a in links]}]
    pages += [{"id": f"page_{i:03d}", "url": u, "title": a, "links": []} for i, (u, a) in enumerate(links, 2)]
    assert pick_start_pages("x.com", pages) == ["https://x.com/", "https://x.com/casters"]
    newark = [{**p, "links": [{"to_url": "https://x.com/newark", "anchor": "Newark casters"}]} if p["id"] == "page_001" else p
              for p in pages[:1]] + [{"id": "page_002", "url": "https://x.com/newark", "title": "Newark", "links": []}]
    assert pick_start_pages("x.com", newark) == ["https://x.com/", "https://x.com/newark"]  # "new" only as a whole word


from tests.pdf_maker import make_pdf

SHEET = make_pdf([["Series 20 Caster", "SKU | 20-500 | 5 in"]], title="E Series")


def _serve(monkeypatch, body, ctype):
    def get(url, timeout, **k):
        r = requests.Response()
        r.status_code, r._content, r.encoding, r.url = 200, body, "utf-8", url
        r.headers["Content-Type"] = ctype
        return r
    monkeypatch.setattr(_crawl, "safe_get", get)


def test_pdf_becomes_a_page():
    def f(u):
        if u == "https://x.com/e.pdf":
            return {"pdf": {"title": "E Series", "lines": ["SKU | 20-500 | 5 in"]}}
        return '<p>home</p><a href="/e.pdf">E Series sheet</a><a href="/more">more</a>'
    pages = snapshot(["x.com"], fetch=f, max_pages=2)["pages"]
    assert len(pages) == 2
    pdf = pages[1]
    assert pdf["url"] == "https://x.com/e.pdf" and pdf["title"] == "E Series" and pdf["links"] == []
    assert pdf["hop"] == 1 and pdf["passages"] == [{"id": f"{pdf['id']}_p0", "text": "SKU | 20-500 | 5 in"}]
    assert set(pdf) == {"id", "url", "title", "fetched_on", "hop", "passages", "links", "hash"}


def test_fetch_reads_pdf_by_content_type(monkeypatch):
    _serve(monkeypatch, SHEET, "application/pdf")
    assert _crawl.fetch_html("https://x.com/download?id=7") == {
        "pdf": {"title": "E Series", "lines": ["Series 20 Caster", "SKU | 20-500 | 5 in"]}}


def test_pdf_url_serving_html_is_html(monkeypatch):
    _serve(monkeypatch, b"<p>Page not found</p>", "text/html; charset=utf-8")
    assert _crawl.fetch_html("https://x.com/old.pdf") == "<p>Page not found</p>"


def test_big_pdf_is_too_large(monkeypatch):
    def get(url, timeout, **k):
        raise ValueError("page too large")
    monkeypatch.setattr(_crawl, "safe_get", get)
    with pytest.raises(ValueError, match=r"^pdf \(too large\)$"):
        _crawl.fetch_html("https://x.com/cat.pdf")
    with pytest.raises(ValueError, match="^page too large$"):
        _crawl.fetch_html("https://x.com/catalog")


def test_octet_stream_pdf_is_read(monkeypatch):
    _serve(monkeypatch, SHEET, "application/octet-stream")
    assert _crawl.fetch_html("https://x.com/file?id=7")["pdf"]["title"] == "E Series"


def test_pdf_content_type_with_html_body_is_unreadable(monkeypatch):
    _serve(monkeypatch, b"<html><p>Download moved</p></html>", "application/pdf")
    with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
        _crawl.fetch_html("https://x.com/e.pdf")


def test_pdf_parse_shares_the_fetch_deadline(monkeypatch):
    _serve(monkeypatch, SHEET, "application/pdf")
    monkeypatch.setattr(_crawl, "FETCH_S", -1)
    with pytest.raises(ValueError, match=r"^pdf \(unreadable\)$"):
        _crawl.fetch_html("https://x.com/e.pdf")


# Sitemap reading (D53-D55): snapshot gets a fake `sitemap` callable; sitemap_urls gets a fake safe_get
def _order(pages):
    order = []
    def f(u):
        order.append(u)
        return pages.get(u, "<p>leaf</p>")
    return order, f


def test_sitemap_entry_ranks_after_product_links_before_ordinary_ones():  # D55
    pages = {"https://x.com/": '<p>h</p><a href="/plain">Plain</a><a href="/about">About</a>'
                               '<a href="/products/wheels">Wheels</a><a href="/p/ab1234">AB1234</a>'}
    order, f = _order(pages)
    snapshot(["x.com"], fetch=f, sitemap=lambda u: ["https://x.com/listed"])
    assert order == ["https://x.com/", "https://x.com/p/ab1234", "https://x.com/products/wheels",
                     "https://x.com/listed", "https://x.com/plain", "https://x.com/about"]


def test_sitemap_picks_best_half_of_max_pages_same_site_no_seed_no_dupes():  # D55
    listed = ["https://other.com/p/ab0001", "https://x.com/", "https://x.com/s/1", "https://x.com/s/1#top",
              "https://x.com/about/1", "https://x.com/products/1", "https://x.com/s/2", "https://x.com/p/ab0002",
              "https://x.com/products/2", "https://x.com/s/3", "https://x.com/s/4"]
    asked = []
    order, f = _order({"https://x.com/": "<p>h</p>"})
    snapshot(["x.com"], max_pages=10, fetch=f, sitemap=lambda u: asked.append(u) or listed)
    assert asked == ["https://x.com/"]
    assert order == ["https://x.com/", "https://x.com/p/ab0002", "https://x.com/products/1",
                     "https://x.com/products/2", "https://x.com/s/1", "https://x.com/s/2"]


def test_unreadable_seed_gets_no_sitemap_entries():  # backup home still waits (D36)
    order = []
    def f(u):
        order.append(u)
        if u == "https://x.com/a":
            raise ValueError("not an html page")
        return "<p>page</p>"
    snapshot(["x.com", "x.com/a"], fetch=f, backup=True, sitemap=lambda u: ["https://x.com/s/1"])
    assert order == ["https://x.com/a", "https://x.com/", "https://x.com/s/1"]


def test_sitemap_url_fetched_once_across_seeds_and_links():
    pages = {"https://x.com/a": '<p>a</p><a href="/s/1">one</a>', "https://x.com/b": "<p>b</p>"}
    order, f = _order(pages)
    snapshot(["x.com/a", "x.com/b"], fetch=f, sitemap=lambda u: ["https://x.com/s/1", "https://x.com/s/2"])
    assert order.count("https://x.com/s/1") == 1 and order.count("https://x.com/s/2") == 1


def test_sitemap_read_inside_crawl_budget():  # D54: its time counts, the first page still starts
    now, fetched = [0], []
    def slow_sitemap(u):
        now[0] += 20  # worst case 2 * ROBOTS_S + FETCH_S
        return ["https://x.com/s/1"]
    def f(u):
        fetched.append(u)
        now[0] += 11
        return "<p>x</p>"
    snapshot(["x.com"], max_seconds=45, fetch=f, clock=lambda: now[0], sitemap=slow_sitemap)
    assert fetched == ["https://x.com/"]


def _sitemaps(monkeypatch, files, now=None, step=0):
    """Serve {url: (status, body)} through a fake safe_get (404 otherwise); returns [(url, timeout)] of non-robots fetches."""
    monkeypatch.setattr(_crawl, "_robots_cache", {})
    got = []
    def get(url, timeout, **k):
        status, body = files.get(url, (404, b""))
        if not url.endswith("/robots.txt"):
            got.append((url, timeout))
            if now:
                now[0] += step
        if isinstance(body, Exception):
            raise body
        r = requests.Response()
        r.status_code, r._content, r.encoding, r.url = status, body, "utf-8", url
        return r
    monkeypatch.setattr(_crawl, "safe_get", get)
    return got


def _urlset(*locs):
    return ("<?xml version='1.0'?><urlset>" + "".join(f"<url><loc>{l}</loc></url>" for l in locs) + "</urlset>").encode()


def _index(*locs):
    return ("<sitemapindex>" + "".join(f"<sitemap><loc>{l}</loc></sitemap>" for l in locs) + "</sitemapindex>").encode()


def test_sitemap_robots_line_with_product_preferred(monkeypatch):
    got = _sitemaps(monkeypatch, {
        "https://x.test/robots.txt": (200, b"User-agent: *\nAllow: /\nSitemap: /sitemap-pages.xml\nSitemap: https://x.test/sitemap-products.xml\n"),
        "https://x.test/sitemap-pages.xml": (200, _urlset("https://x.test/about")),
        "https://x.test/sitemap-products.xml": (200, _urlset("https://x.test/products/a", "https://x.test/products/b"))})
    assert _crawl.sitemap_urls("https://x.test/some/page") == ["https://x.test/products/a", "https://x.test/products/b"]
    assert [u for u, _ in got] == ["https://x.test/sitemap-products.xml"]


def test_sitemap_index_gets_one_product_child_and_no_line_means_sitemap_xml(monkeypatch):
    got = _sitemaps(monkeypatch, {
        "https://x.test/sitemap.xml": (200, _index("https://x.test/sitemap-pages.xml", "https://x.test/sitemap-products.xml")),
        "https://x.test/sitemap-products.xml": (200, _urlset("https://x.test/products/a"))})
    assert _crawl.sitemap_urls("https://x.test/") == ["https://x.test/products/a"]
    assert [u for u, _ in got] == ["https://x.test/sitemap.xml", "https://x.test/sitemap-products.xml"]


def test_sitemap_nested_index_is_empty_after_two_fetches(monkeypatch):
    got = _sitemaps(monkeypatch, {
        "https://x.test/sitemap.xml": (200, _index("https://x.test/a.xml")),
        "https://x.test/a.xml": (200, _index("https://x.test/b.xml")),
        "https://x.test/b.xml": (200, _urlset("https://x.test/products/a"))})
    assert _crawl.sitemap_urls("https://x.test/") == []
    assert len(got) == 2


def test_sitemap_non_200_is_empty(monkeypatch):
    got = _sitemaps(monkeypatch, {})
    assert _crawl.sitemap_urls("https://x.test/") == [] and [u for u, _ in got] == ["https://x.test/sitemap.xml"]


def test_sitemap_off_site_and_robots_disallowed_skipped(monkeypatch):
    got = _sitemaps(monkeypatch, {
        "https://x.test/robots.txt": (200, b"User-agent: *\nDisallow: /private\nSitemap: https://other.test/products.xml\n"
                                           b"Sitemap: /private/products.xml\nSitemap: /sitemap-b.xml\n"),
        "https://x.test/sitemap-b.xml": (200, _index("https://other.test/products.xml", "https://x.test/private/products.xml",
                                                    "https://x.test/c.xml")),
        "https://x.test/c.xml": (200, _urlset("https://x.test/c"))})
    assert _crawl.sitemap_urls("https://x.test/") == ["https://x.test/c"]
    assert [u for u, _ in got] == ["https://x.test/sitemap-b.xml", "https://x.test/c.xml"]


def test_sitemap_loc_unescaped_and_image_loc_ignored(monkeypatch):
    body = (b"<urlset><url><loc> https://x.test/p?a=1&amp;b=2 </loc><image:image><image:loc>https://x.test/i.jpg"
            b"</image:loc></image:image></url></urlset>")
    _sitemaps(monkeypatch, {"https://x.test/sitemap.xml": (200, body)})
    assert _crawl.sitemap_urls("https://x.test/") == ["https://x.test/p?a=1&b=2"]


def test_sitemap_second_fetch_gets_rest_of_shared_deadline(monkeypatch):  # D54
    now = [0]
    got = _sitemaps(monkeypatch, {
        "https://x.test/sitemap.xml": (200, _index("https://x.test/products.xml")),
        "https://x.test/products.xml": (200, _urlset("https://x.test/products/a"))}, now=now, step=3)
    assert _crawl.sitemap_urls("https://x.test/", clock=lambda: now[0]) == ["https://x.test/products/a"]
    assert [t for _, t in got] == [10, 7]


@pytest.mark.parametrize("body", [ValueError("page too large"), ValueError("timeout"), requests.exceptions.Timeout(),
                                  b"\xff\xfe not a sitemap \x00"])
def test_sitemap_failure_or_garbage_is_empty(monkeypatch, body):
    _sitemaps(monkeypatch, {"https://x.test/sitemap.xml": (200, body)})
    assert _crawl.sitemap_urls("https://x.test/") == []


def test_sitemap_bad_loc_dropped_bad_robots_line_empty(monkeypatch):  # D60
    _sitemaps(monkeypatch, {"https://x.test/sitemap.xml": (200, _urlset("http://[", "http://[abc]/", "https://x.test/products/a"))})
    assert _crawl.sitemap_urls("https://x.test/") == ["https://x.test/products/a"]
    _sitemaps(monkeypatch, {"https://x.test/robots.txt": (200, b"User-agent: *\nAllow: /\nSitemap: http://[\n")})
    assert _crawl.sitemap_urls("https://x.test/") == []


def test_sitemap_only_off_site_lines_fall_back_to_sitemap_xml(monkeypatch):  # D61
    got = _sitemaps(monkeypatch, {
        "https://x.test/robots.txt": (200, b"User-agent: *\nAllow: /\nSitemap: https://other.test/products.xml\n"),
        "https://x.test/sitemap.xml": (200, _urlset("https://x.test/products/a"))})
    assert _crawl.sitemap_urls("https://x.test/") == ["https://x.test/products/a"]
    assert [u for u, _ in got] == ["https://x.test/sitemap.xml"]


def _passages(html):  # D58
    from bs4 import BeautifulSoup
    return [p["text"] for p in _crawl.extract_passages(BeautifulSoup(html, "html.parser"), "pg")]


def test_dt_dd_pair_is_one_passage():  # D58
    assert _passages('<div><dt>Wheel Diameter</dt><dd>8"</dd></div>') == ['Wheel Diameter | 8"']


def test_dt_without_dd_is_dt_alone():  # D58
    assert _passages('<dl><dt>Wheel Diameter</dt></dl>') == ['Wheel Diameter']


def test_dt_followed_by_dt_is_dt_alone():  # D58
    assert _passages('<dl><dt>A</dt><dt>B</dt><dd>b</dd></dl>') == ['A', 'B | b']


def test_p_inside_dd_not_repeated():  # D58
    assert _passages('<dl><dt>Load</dt><dd><p>300 lb</p><ul><li>max</li></ul></dd></dl>') == ['Load | 300 lb max']


def test_empty_dt_gives_dd_alone():  # D63: empty parts dropped, like empty table cells
    assert _passages('<dl><dt></dt><dd>8"</dd></dl>') == ['8"']


def test_table_row_inside_dd_stays_its_own_passage():  # D64: like a row nested in a row
    assert _passages('<dl><dt>X</dt><dd><table><tr><td>a</td></tr></table></dd></dl>') == ['X | a', 'a']


def test_every_dd_after_a_dt_joins_its_passage():  # D65: several values for one label
    assert _passages('<dl><dt>C</dt><dd>red</dd><dd><p>blue</p></dd></dl>') == ['C | red | blue']


def test_dd_run_ends_at_next_dt_and_drops_empty_dd():  # D65, D63
    assert _passages('<dl>\n<dt>C</dt>\n<dd>red</dd>\n<dd></dd>\n<dd>blue</dd>\n<dt>D</dt>\n<dd>d</dd>\n</dl>') == ['C | red | blue', 'D | d']


def test_dd_without_dt_is_read_as_before():  # D65: only a dd joined to a dt is skipped
    assert _passages('<dl><dd><p>x</p></dd></dl>') == ['x']


def test_bad_href_is_skipped():  # D60
    from bs4 import BeautifulSoup
    html = '<html><body><p>home</p><a href="http://[">x</a><a href="/products/a">y</a></body></html>'
    links = _crawl.extract_links(BeautifulSoup(html, "html.parser"), "https://x.test/")
    assert links == [{"to_url": "https://x.test/products/a", "anchor": "y"}]
    result = snapshot(["x.test"], fetch=lambda url: html)
    assert result["pages"][0]["url"] == "https://x.test/"


def test_link_score_junk_path_beats_part_number_nav_does_not():  # D68
    from backend.audit.crawl import link_score
    assert link_score("https://x.com/aktuelles/news/rueckblick-auf-die-showtech25", "", 0) == 3
    assert link_score("https://x.com/c/wheel-38pm08228sto", "W", 5) == 0  # SKU siblings linked from 3+ pages stay first


def test_news_post_with_part_like_slug_read_last():  # D68
    order, f = _order({"https://x.com/": '<p>h</p><a href="/news/recap-showtech25">Recap</a><a href="/plain">Plain</a>'})
    snapshot(["x.com"], fetch=f)
    assert order == ["https://x.com/", "https://x.com/plain", "https://x.com/news/recap-showtech25"]


def test_sitemap_picks_skip_news_with_part_like_slug():  # D68
    order, f = _order({"https://x.com/": "<p>h</p>"})
    snapshot(["x.com"], max_pages=2, fetch=f, sitemap=lambda u: ["https://x.com/news/expo2026", "https://x.com/s/1"])
    assert order == ["https://x.com/", "https://x.com/s/1"]


def test_www_twin_of_a_read_or_queued_page_not_read():  # D69
    pages = {"https://x.com/": '<p>h</p><a href="/p">p</a><a href="https://www.x.com/p">p</a><a href="https://www.x.com/">home</a>'}
    order, f = _order(pages)
    snapshot(["x.com"], fetch=f, sitemap=lambda u: ["https://www.x.com/", "https://www.x.com/p", "https://www.x.com/q"])
    assert order == ["https://x.com/", "https://www.x.com/q", "https://x.com/p"]


def test_www_twin_seeds_read_once():  # D69: website x.com with start page www.x.com/
    order, f = _order({})
    result = snapshot(["x.com", "https://www.x.com/"], fetch=f, backup=True)
    assert order == ["https://www.x.com/"] and [p["url"] for p in result["pages"]] == ["https://www.x.com/"]
