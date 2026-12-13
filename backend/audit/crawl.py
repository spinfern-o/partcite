import hashlib
import ipaddress
import socket
import threading
import json
import re
import time
from datetime import date
from html import unescape
from pathlib import Path
from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse, urljoin, urldefrag
import requests
from bs4 import BeautifulSoup
from backend.audit.pdf import read_pdf

BASE_DIR = Path(__file__).resolve().parent.parent
SITE_URL = "https://getpartcite.vercel.app"  # the one place the host lives (frontend canonical/og:url must match; tested)
USER_AGENT = f"Partcite/1.0 (+{SITE_URL})"
CRAWL_SECONDS = 45  # crawl budget; api/snapshot.py uses it, and it is part of the 60 s request rule (see llm.REQUEST_BUDGET_S)
START_WORDS = {"product", "products", "catalog", "selection", "guide", "series"}
# shortcut: caster/wheel vocabulary, tested on Colson only; move to per-industry config when a second industry is planned
PRODUCT_WORDS = {"caster", "casters", "wheel", "wheels", "product", "products", "series",
                 "sku", "part", "parts", "model", "models", "spec", "specs"}
JUNK_WORDS = {"about", "contact", "careers", "news", "blog", "login", "cart", "search",
              "privacy", "terms"}
START_JUNK = {"new", "press"}  # never a start page ("New Products" is a news list); whole words only, not "Newark"
_robots_cache = {}
FETCH_S, ROBOTS_S, DNS_S = 10, 5, 3  # total deadline per page fetch (all redirect hops, and a PDF's parse), per robots fetch, per DNS lookup
PAGE_S = FETCH_S + ROBOTS_S  # worst case for one page: the crawl starts no page with less budget left
PAGE_BYTES, ROBOTS_BYTES = 2_000_000, 512_000  # body caps (decoded bytes)

def link_score(url, anchor, pages_seen_on):
    """0 part number, 1 product words, 2 normal, 3 junk path or site-wide nav; a junk path wins over a part number (D68)."""
    path = set(re.findall(r"[a-z0-9]+", urlparse(url).path.lower()))
    tokens = path | set(re.findall(r"[a-z0-9]+", anchor.lower()))
    if not JUNK_WORDS & path and any(len(t) >= 6 and re.search(r"\d", t) and re.search(r"[a-z]", t) for t in tokens):
        return 0
    if pages_seen_on >= 3 or JUNK_WORDS & path:
        return 3
    return 1 if PRODUCT_WORDS & tokens else 2

NOISE_PARAMS = re.compile(r"utm_\w*|gclid|fbclid|setcurrencyid|phpsessid|jsessionid|sessionid", re.I)

def normalize(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    p = urlparse(urldefrag(url).url)  # page#reviews is the same page as page
    query = "&".join(kv for kv in p.query.split("&") if not NOISE_PARAMS.fullmatch(kv.split("=", 1)[0]))  # currency/tracking/session params never change the page (D37)
    return p._replace(path=p.path or "/", query=query).geturl()

def page_key(url):
    """www.x.com/p and x.com/p are one page (one site, see get_company_folder_name); crawl and retrieval match pages by this (D69)."""
    p = urlparse(normalize(url))
    return p._replace(netloc=p.netloc.removeprefix("www.")).geturl()

def get_company_folder_name(url):
    domain = urlparse(url).netloc
    return domain.removeprefix("www.")


def _resolve(host, port, timeout):
    """getaddrinfo has no timeout; run it in a thread and give up after `timeout` s."""
    out = []

    def run():
        try:
            out.append(socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP))
        except socket.gaierror:
            out.append(None)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout)
    if not out or out[0] is None:
        raise ValueError("blocked address" if out else "dns timeout")
    return out[0]


def check_public(url, timeout=DNS_S):
    """Raise ValueError unless url is http(s) and every address its host resolves to is public (SSRF guard).
    shortcut: resolve-then-connect leaves a DNS-rebinding gap; pin the IP if this ever fronts untrusted users at scale."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("blocked address")
    infos = _resolve(p.hostname, p.port or (443 if p.scheme == "https" else 80), timeout)
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast
                or ip.is_unspecified or not ip.is_global):
            raise ValueError("blocked address")


def _read_body(r, end, max_bytes, clock):
    """Stream the body into r (so r.text works); stop at the deadline or past max_bytes. Always closes r.
    shortcut: the deadline is checked between chunks, so one stalled chunk can overrun it by a socket read timeout."""
    body = bytearray()
    try:
        for chunk in r.iter_content(1024):
            body += chunk
            if len(body) > max_bytes:
                raise ValueError("page too large")
            if clock() > end:
                raise ValueError("timeout")
    finally:
        r.close()
    r._content = bytes(body)
    return r


def safe_get(url, timeout, max_redirects=5, clock=time.monotonic, max_bytes=PAGE_BYTES):
    """GET with every hop (redirects followed by hand) checked and kept on the same site.
    `timeout` is the TOTAL for the whole chain, body download included: each DNS lookup and request gets what is left."""
    site = get_company_folder_name(url)
    end = clock() + timeout
    for _ in range(max_redirects + 1):
        left = end - clock()
        if left <= 0:
            raise ValueError("timeout")
        check_public(url, min(DNS_S, left))
        left = end - clock()
        if left <= 0:
            raise ValueError("timeout")
        r = requests.get(url, timeout=left, headers={"User-Agent": USER_AGENT}, allow_redirects=False, stream=True)
        if r.status_code not in (301, 302, 303, 307, 308):
            return _read_body(r, end, max_bytes, clock)
        r.close()
        url = urljoin(url, r.headers.get("Location", ""))
        if get_company_folder_name(url) != site:
            raise ValueError("redirected to another domain")
    raise ValueError("too many redirects")


def fetch_html(url):
    """HTML text as a str, or {"pdf": {"title", "lines"}} for a PDF (D47)."""
    end = time.monotonic() + FETCH_S  # a PDF's parse shares the fetch deadline, so PAGE_S still bounds one page (D48)
    try:
        response = safe_get(url, FETCH_S)
    except ValueError as e:
        if str(e) == "page too large" and urlparse(url).path.lower().endswith(".pdf"):
            # shortcut: size known only from the URL suffix; a PDF without .pdf over 2 MB reads "page too large"
            raise ValueError("pdf (too large)")
        raise
    response.raise_for_status()
    if "application/pdf" in response.headers.get("Content-Type", "") or response.content.startswith(b"%PDF-"):
        return {"pdf": read_pdf(response.content, url, end)}
    if "text/html" not in response.headers.get("Content-Type", ""):
        raise ValueError("not an html page")
    return response.text

def allowed_by_robots(url):
    domain = urlparse(url).netloc
    if domain not in _robots_cache:
        parser = RobotFileParser()
        try:
            r = safe_get(f"{urlparse(url).scheme}://{domain}/robots.txt", ROBOTS_S, max_bytes=ROBOTS_BYTES)
            if r.status_code != 200:
                raise ValueError(r.status_code)
            parser.parse(r.text.splitlines())
        except Exception:
            parser = None  # robots.txt unreadable: treat as allowed
        _robots_cache[domain] = parser
    parser = _robots_cache[domain]
    return parser is None or parser.can_fetch(USER_AGENT, url)

def _parses(u):
    try:
        normalize(u)  # the parse snapshot() applies to every sitemap URL
        return True
    except ValueError:
        return False


def sitemap_urls(url, seconds=FETCH_S, clock=time.monotonic):
    """Page URLs listed in the site's sitemap, product sitemap preferred; any failure -> [] (D53). Both fetches share one deadline (D54).
    shortcut: .xml.gz sitemaps are not read; add zlib.decompressobj(31).decompress(body, PAGE_BYTES) if a site needs it.
    shortcut: only /sitemap.xml is guessed when robots.txt has no Sitemap line; add other paths if a site needs it."""
    p = urlparse(url)
    root, site = f"{p.scheme}://{p.netloc}", get_company_folder_name(url)
    allowed_by_robots(root + "/")  # loads robots.txt into the cache
    parser = _robots_cache.get(p.netloc)
    try:
        listed = [urljoin(root + "/", s) for s in ((parser and parser.site_maps()) or [])]
        candidates = [c for c in listed if get_company_folder_name(c) == site] or [root + "/sitemap.xml"]
        end = clock() + seconds
        for _ in range(2):
            ok = [c for c in candidates if get_company_folder_name(c) == site and allowed_by_robots(c)]
            if not ok:
                return []
            pick = next((c for c in ok if "product" in (urlparse(c).path + urlparse(c).query).lower()), ok[0])
            r = safe_get(pick, end - clock(), max_bytes=PAGE_BYTES)
            if r.status_code != 200:
                return []
            text = r.content.decode("utf-8", "replace")
            locs = [u for u in (unescape(m) for m in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)) if _parses(u)]  # a bad <loc> drops only itself (D60)
            if "<sitemapindex" not in text:
                return locs
            candidates = locs
    except (ValueError, requests.RequestException):
        return []
    return []  # an index inside an index


def _after_dt(dd):  # in the dd run right after a dt, so its text is already in that dt's passage (D65)
    prev = dd.find_previous_sibling(lambda t: t.name != 'dd')
    return prev is not None and prev.name == 'dt'

def extract_passages(soup, page_id):
    for tag in soup(['script', 'style', 'noscript', 'nav', 'header', 'footer']):
        if tag.name != 'header' or not tag.find_parent(['article', 'main']):  # an article's header holds the product title
            tag.decompose()
    passages=[]

    for element in soup.find_all(['tr', 'p', 'h1', 'h2', 'h3', 'li', 'dt']):
        if element.name == 'tr':  # one passage per table row, cells joined; first, so a row inside a dd stays its own (D64)
            cells = (c.get_text(" ", strip=True) for c in element.find_all(['td', 'th']))
            text = " | ".join(c for c in cells if c)
        elif element.find_parent('tr') or any(_after_dt(d) for d in element.find_parents('dd')):  # already part of its row / its dt's passage (D58, D65)
            continue
        elif element.name == 'dt':  # D58/D65: "dt | dd | dd ..." over the dd run right after it
            parts = [element.get_text(" ", strip=True)]
            for sib in element.find_next_siblings():  # element siblings only; the run ends at the first non-dd
                if sib.name != 'dd':
                    break
                parts.append(sib.get_text(" ", strip=True))
            text = " | ".join(t for t in parts if t)  # empty parts dropped, like empty cells (D63)
        else:
            text = element.get_text(" ", strip=True)
        if text:
            passages.append({
                "id":  f"{page_id}_p{len(passages)}",
                "text": text
            })
    return passages

def extract_links(soup, base_url):
    links=[]
    for a in soup.find_all('a', href=True):
        href = a['href'].strip()
        if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            continue
        try:
            full_url=urljoin(base_url, href)
            normalize(full_url)  # snapshot normalizes every link; a bad one is dropped here, not a crash (D60)
        except ValueError:
            continue
        anchor=a.get_text(" ", strip=True)
        links.append({
            "to_url": full_url,
            "anchor": anchor
        })
    return links

def compute_hash(passages):
    combined_text = "\n".join(p["text"] for p in passages)
    return hashlib.sha256(combined_text.encode('utf-8')).hexdigest()

def snapshot(start_urls, max_pages=40, max_hops=3, max_seconds=CRAWL_SECONDS,
             fetch=fetch_html, robots=None, clock=time.monotonic, backup=False, sitemap=None):
    start = clock()
    pages = []
    unreachable = []
    start_urls = list(dict.fromkeys(normalize(u) for u in start_urls))  # seeds first, deduped
    site = get_company_folder_name(start_urls[0]) if start_urls else ""

    # best-scored link first (ties: discovery order); score is recomputed at pop
    # time because nav detection depends on how many pages linked to a url so far
    # one queue per seed, seeds take turns, so each start page gets its share of max_pages (D35)
    queue = [(url, 0, "", r) for r, url in enumerate(start_urls)]  # (url, hop, anchor, seed index)
    seen = {(r, page_key(url)) for r, url in enumerate(start_urls)}
    done = set()
    tries = [0] * len(start_urls)
    seen_on = {}
    picks = []  # sitemap URLs, queued behind each read seed's own links (D55)
    if sitemap and start_urls:
        listed = dict.fromkeys(normalize(u) for u in sitemap(start_urls[0]))  # inside the budget: start was taken first (D54)
        seeds = {page_key(u) for u in start_urls}
        listed = [u for u in listed if get_company_folder_name(u) == site and page_key(u) not in seeds]
        picks = sorted(listed, key=lambda u: link_score(u, "", 0))[:max_pages // 2]

    while queue and len(pages) < max_pages:
        if clock() - start > max_seconds - PAGE_S:  # not enough budget left for one more page (fetch + robots)
            break
        turn = min({q[3] for q in queue}, key=lambda r: (backup and r == 0, tries[r], r))  # fewest attempts goes next; a backup first seed only when the others have nothing queued (D36)
        best = min((i for i in range(len(queue)) if queue[i][3] == turn),
                   key=lambda i: (queue[i][1] > 0,
                                  # sitemap entry ranks after product-looking links, before ordinary ones (D55)
                                  1.5 if queue[i][2] is None else link_score(queue[i][0], queue[i][2], seen_on.get(queue[i][0], 0)), i))
        url, hop, _, root = queue[best]
        queue = [q for q in queue if q[0] != url]  # fetched once, whichever seed got there first
        if page_key(url) in done:  # its www twin was already fetched (D69)
            continue
        done.add(page_key(url))
        tries[root] += 1
        if robots and not robots(url):
            unreachable.append({"url": url, "reason": "robots.txt"})
            continue
        try:
            html = fetch(url)
        except requests.exceptions.HTTPError as e:
            unreachable.append({"url": url, "reason": e.response.status_code})
            continue
        except requests.exceptions.RequestException:
            unreachable.append({"url": url, "reason": "timeout or connection error"})
            continue
        except ValueError as e:
            unreachable.append({"url": url, "reason": str(e)})
            continue

        page_id = f"page_{len(pages) + 1:03d}"
        if isinstance(html, dict):  # a PDF: one passage per line, links not followed (D47)
            title, links = html["pdf"]["title"], []
            passages = [{"id": f"{page_id}_p{n}", "text": t} for n, t in enumerate(html["pdf"]["lines"])]
        else:
            soup = BeautifulSoup(html, 'html.parser')
            title = soup.title.get_text(strip=True) if soup.title else ""
            # shortcut: links resolve against the requested URL, so a bare-entered www site pays a redirect per page (raedervogel 26 pages in 45 s); resolve against the final URL if such audits run short
            links = extract_links(soup, url)  # before passages: those drop nav/header/footer in place
            passages = extract_passages(soup, page_id)
        if not passages:
            unreachable.append({"url": url, "reason": "no text"})
            continue

        pages.append({
            "id": page_id,
            "url": url,
            "title": title,
            "fetched_on": date.today().isoformat(),
            "hop": hop,
            "passages": passages,
            "links": links,
            "hash": compute_hash(passages)
        })

        if hop < max_hops:
            linked = set()
            for link in links:
                next_url = normalize(link["to_url"])
                if next_url.startswith("http") and get_company_folder_name(next_url) == site:
                    if next_url not in linked:
                        linked.add(next_url)
                        seen_on[next_url] = seen_on.get(next_url, 0) + 1
                    if page_key(next_url) not in done and (root, page_key(next_url)) not in seen:
                        seen.add((root, page_key(next_url)))
                        queue.append((next_url, hop + 1, link["anchor"], root))
            for u in picks if hop == 0 else []:
                if page_key(u) not in done and (root, page_key(u)) not in seen:
                    seen.add((root, page_key(u)))
                    queue.append((u, 1, None, root))

    error = None if pages else "couldn't read this site"
    return {"pages": pages, "unreachable": unreachable, "error": error}

def save_pages(site, pages, base_dir):
    output_file = Path(base_dir)/"data"/site/"pages.json"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(pages, f, indent=4, ensure_ascii=False)
    return output_file

def pick_start_pages(entered_url, pages):
    entered = normalize(entered_url)
    home = next((p for p in pages if p["url"] == entered), None)
    if not home:
        return [entered]
    anchors = {normalize(l["to_url"]): l["anchor"] for l in home["links"]}
    best, best_score = None, 0
    for p in sorted(pages, key=lambda p: p["id"]):
        if p["url"] == entered or p["url"] not in anchors:
            continue
        if (JUNK_WORDS | START_JUNK) & set(re.findall(r"[a-z0-9]+", f"{anchors[p['url']]} {urlparse(p['url']).path}".lower())):
            continue
        words = set(f"{anchors[p['url']]} {p['title']}".lower().split())
        if len(words & (START_WORDS | PRODUCT_WORDS)) > best_score:
            best, best_score = p["url"], len(words & (START_WORDS | PRODUCT_WORDS))
    return [entered] + ([best] if best else [])
