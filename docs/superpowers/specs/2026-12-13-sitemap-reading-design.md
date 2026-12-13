# Sitemap reading — design (decider D53–D58, 2026-12-12; owner delegated)

## Intent
Some catalogs build navigation with JavaScript but serve every product page as plain HTML and list them in an XML sitemap (casterconcepts.com: 3,890 product pages). Link-following finds none, so the audit wrongly says "0 SKUs". Reading the sitemap lets those pages into the snapshot and answer key; the answering AI still moves only by links, so a part nothing links to is a site-structure finding, not hidden.

## Evidence (measured 2026-12-12)
- casterconcepts robots.txt -> /sitemap.xml = index of sitemap-pages.xml (65) and sitemap-products.xml (3,890 URLs, 642 KB, 2.9 s). Home: 7 same-site links, all link_score 2; product pages link to no other product. Specs are 16 server-rendered `<dt>/<dd>` pairs; SKU shown as "SKU: 112-08202-61-1".
- Colson: no Sitemap line, /sitemap.xml 404 -> unaffected. Parsing + ranking 3,890 locs: 28 ms.

## Goals
- Up to 20 sitemap-listed product pages read; well-linked sites crawl as before; crawl ends within CRAWL_SECONDS, requests < 60 s; `<dt>/<dd>` specs read.

## Non-goals
- All sitemap URLs or > 1 sitemap file; `<lastmod>`; `.xml.gz`; guessed paths beyond /sitemap.xml; CDATA `<loc>`; linked-vs-sitemap report section / reach label (future); any change to retrieve.py, the contract, extract prompt, JS rendering (D41), start-page picking.

## Design
### Discovery — `sitemap_urls(url, seconds=FETCH_S, clock=time.monotonic) -> list[str]` in backend/audit/crawl.py
1. root = scheme://netloc of url; call `allowed_by_robots(root + "/")` to load robots, read `_robots_cache[netloc]`.
2. Candidates = parser `site_maps()` urljoin'd to root, same-site only; none -> `[root + "/sitemap.xml"]`.
3. `end = clock() + seconds`; at most 2 fetches: keep same-site, robots-allowed candidates; pick first whose path or query contains "product" (case-insensitive) else first; none -> `[]`. `safe_get(pick, end - clock(), max_bytes=PAGE_BYTES)`; non-200 -> `[]`. `text = r.content.decode("utf-8", "replace")`; `locs = [html.unescape(m) for m in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)]`. No `"<sitemapindex"` in text -> return locs; else locs become candidates; an index on the 2nd fetch -> `[]`.
4. `ValueError` / `requests.RequestException` -> `[]`; nothing added to unreachable.
5. `shortcut:` comments: `.xml.gz` not read (add `zlib.decompressobj(31).decompress(body, PAGE_BYTES)` if needed); only /sitemap.xml guessed.

### Budget (D54)
Both fetches share one FETCH_S deadline; bodies capped at PAGE_BYTES (bigger -> skipped). `snapshot()` calls it once after `start = clock()`, before the loop. Worst case before the loop 2*ROBOTS_S + FETCH_S = 20 s <= CRAWL_SECONDS - PAGE_S = 30 s (pinned by a test).

### Queue — `snapshot(..., sitemap=None)` (D55)
- picks: normalize `sitemap(start_urls[0])`; keep same-site, not in start_urls, dedup; stable-sort by `link_score(u, "", 0)`; first `max_pages // 2`.
- When a seed page (hop 0) is read, append picks to that seed's queue after its own links as `(u, 1, None, root)`, skipping URLs in `done` or `(root, u)` in `seen`. Unread seeds get no picks.
- Pick key `(hop > 0, 1.5 if anchor is None else link_score(...), i)` with comment "sitemap entry ranks after product-looking links, before ordinary ones (D55)".
- Otherwise unchanged (fetched once, robots in loop, unreachable reasons, links followed). api/snapshot.py passes `sitemap=sitemap_urls`.

### Passages (D58)
`extract_passages`: add 'dt' to find_all; for a dt, `nxt = element.find_next_sibling()`; text `"dt | dd"` when nxt is a non-empty dd, else dt text alone; elements inside a dd are skipped (like inside a tr).

### Measurement (D56)
retrieve.py unchanged; sitemap pages feed the answer key only; no contract change (`pages_count` includes them).

### Copy (D57) — exact strings
- Landing step 1 first sentence: `Up to <span data-limit="pages">40</span> pages, <span data-limit="hops">3</span> links deep or listed in your sitemap, in <span data-limit="crawlSeconds">45</span> seconds.`
- Appended to FAQ item "What the audit measures": `Product pages listed in your sitemap are read for the answer key too, but the AI moves between pages only by links, so a part it can’t reach from the starting page counts as a miss.`
- Appended to README step 1: `When no product-looking link is left to follow, up to 20 product pages listed in the site's sitemap are read (the robots.txt Sitemap line, else /sitemap.xml; one sitemap file).`
- Appended to README GEO section: `Pages found through the sitemap are read for the answer key, but the answering AI moves between pages only by links, so a part listed only in the sitemap is a site-structure finding too.`

## Required tests (fakes, no network)
- Ranking: fetch order score-0 link, then sitemap URL, then score-2 link.
- Selection: <= max_pages // 2 queued, best link_score first; off-site, seed and duplicate URLs dropped.
- Seeds: unreadable given seed gets no sitemap entries (backup-home unchanged); two read seeds fetch a sitemap URL once.
- Discovery: robots line with "product" preferred; index -> one "product" child; nested index -> []; <= 2 fetches; no Sitemap line -> /sitemap.xml; non-200 -> []; off-site and robots-disallowed sitemaps skipped; `&amp;` unescaped, `<image:loc>` ignored; 2nd fetch gets only the rest of the shared deadline (fake clock); "page too large" / timeout -> [].
- Limits: `CRAWL_SECONDS - PAGE_S >= 2 * ROBOTS_S + FETCH_S`.
- Passages: `<div><dt>Wheel Diameter</dt><dd>8"</dd></div>` -> `Wheel Diameter | 8"`; dt without dd -> dt alone; `<dt>A</dt><dt>B</dt><dd>b</dd>` -> A alone; a `<p>` inside a dd not repeated.
- Existing tests pass unchanged; no `sitemap` passed -> identical behaviour.

## Live check (no AI quota)
Real crawl of https://www.casterconcepts.com/: >= 10 /products/ pages, with "SKU: …" and "Wheel Diameter | …" passages, finishing under CRAWL_SECONDS. Colson: `sitemap_urls` -> [] and same page set.

## Known consequence (owner informed)
casterconcepts will likely score 0 correct-and-cited from both starts: the AI can't reach any product by links. Honest under current rules; explained by the FAQ sentence and "Pages visited".

## Left to the builder
Helper layout, test names, how test_api asserts the new kwarg, exact regex spelling.
