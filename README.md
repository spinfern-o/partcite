# Partcite

**Correctness and evidence for industrial parts.**

Partcite audits a manufacturer's site the way a buyer would use an AI assistant. It asks questions with a known right answer ("I need a swivel caster with an 8 in wheel and 2 in tread") and checks two things:

1. Did the AI recommend the exact right part for the buyer's constraints?
2. Does the page it cited actually prove that?

Presence trackers such as Peec AI and Profound measure whether and how often a brand shows up in AI answers. Partcite measures whether the answer is correct and backed by the source. The two are complementary: presence tells you that you are mentioned, Partcite tells you whether the mention would get a buyer the right part.

## How an audit works

1. **Crawl** at most 40 pages. Two start pages (A and B, for example a selection guide and an industry hub) take turns, so neither crowds out the other. Code in `backend/audit/crawl.py`. When no product-looking link is left to follow, up to 20 product pages listed in the site's sitemap are read (the robots.txt Sitemap line, else /sitemap.xml; one sitemap file).
2. **Extract the catalog.** One AI pass reads spec-table passages and lists SKUs with fields. Code then verifies every field against its quoted passage and drops what it cannot find (`backend/audit/extract.py`). A SKU with no verified spec field is dropped. The cited page must name the SKU.
3. **Build the questions in code.** Code picks each question target and computes its answer key from the verified catalog, in four types: one qualifying part, several acceptable parts, incomplete requirements (the right answer is to ask), and no match. The AI only rephrases the wording, and code checks each rewrite with a strict word check (every value stated, no part number, no extra number or catalog value). A rewrite that fails falls back to a template sentence. The AI cannot change an answer key (`backend/audit/questions.py`). A one-part, several-part or no-match question is built only when code can rule out every other part, and a part whose specs weren't verified can't be ruled out. So a sparse catalog gives fewer than 12 questions, and the report says how many could be built. Part numbers written on the crawled pages but missed by the catalog count as other parts too. Such a part is ruled out only when no passage naming it, and no passage on its page that names no part, states the asked values. A number followed by a unit word or sign ("10000 lbs", "50%") is a value, not a part number; a quote mark is not a unit. A code in text found on at least half the pages, like a footer, is read only with the other text found that widely.
4. **Answer** each question from each start page. The assistant may read up to 4 extra pages and follow at most 3 link hops (`backend/audit/retrieve.py`). It follows the links whose text and page title share the most words with the question (a plural s is ignored); on a tie, a page with spec rows goes first.
5. **Grade.** Code settles what it can: part number, units, numbers, fixed-value fields. A separate judge model (Groq `openai/gpt-oss-120b`) is used only for claims code cannot settle. (`backend/audit/score.py`, `judge.py`). A recommended part number that is written on the crawled pages but missed by the catalog is "not enough evidence", not "contradicted".
6. **Report.** Metrics, scored for A and B separately and then paired:

| Metric | Meaning |
|---|---|
| correct-and-cited | recommended an acceptable SKU and the cited passage supports the claims |
| correct clarify / no-match | asked for the missing detail, or said no part matches, when that was right |
| unsupported | answers whose claims the cited source does not support |
| errors | runs that failed (timeout, provider error) |
| not-checked | runs with a claim the judge could not check; left out of the scores and shown as a count |

`paired` compares A and B per question: win, tie or loss from A's side. Exact definitions are in [docs/results-schema.md](docs/results-schema.md).

## Why site structure matters (GEO)

A part the AI cannot reach within 4 pages and 3 hops is reported as a site-structure finding, not an AI failure. Live assistants mostly search, then open a few result URLs; a controlled study measured a median of 1 request per question for ChatGPT-User and Claude-User, and most AI fetchers do not run JavaScript. The budget is therefore a generous upper bound on what a live assistant will do, not a measured crawler limit. Details and sources are in [docs/research/ai-crawl-depth.md](docs/research/ai-crawl-depth.md). Its sources were not independently re-verified. Pages found through the sitemap are read for the answer key, but the answering AI moves between pages only by links, so a part listed only in the sitemap is a site-structure finding too.

## Results so far

**Catalog extraction on Colson (baseline).** Against a hand-checked baseline of 12 SKUs and 99 fields, the T8 extraction found 12/12 SKUs and 96/99 fields (97.0%) after verification. Caveats: the field vocabulary in `prompts/extract_v1.txt` is tuned to casters and wheels, so other product types are unmeasured; the baseline is one site; and the verified catalog also holds 3 real parts outside the baseline. See [docs/limits.md](docs/limits.md) (T8 results) for the definition of a correct field and the remaining misses.

**Live sample audit (Colson, production, 2026-12-13).** Answer model `gemini-3.1-flash-lite`, judge `openai/gpt-oss-120b`, prompt `answer_v3`, 12 questions. Each wrong answer shows the answer model's own reply.

| | correct-and-cited | correct clarify / no-match | unsupported | errors |
|---|---|---|---|---|
| Start page A (selection guide) | 1/6 | 5/6 | 2/3 | 0/12 |
| Start page B (robotics hub) | 3/6 | 5/6 | 3/6 | 0/12 |

Paired: 0 wins, 10 ties, 2 losses for A. The data is in `frontend/demo/colson.json`.

Treat these as one snapshot. The AI is not fully consistent: the same question can get a different answer on another run, so scores can swing between audits. In dev checks the same question gave a recommendation in some runs and a clarifying question in others ([docs/limits.md](docs/limits.md), T9 follow-up).

## Limits and caps

- Gemini `gemini-3.1-flash-lite`, free tier: 15 requests per minute, 500 per day, measured by probe on 2026-12-11. Groq `openai/gpt-oss-120b`: 10 requests per minute, 100 per day, from Groq's rate-limits page on 2026-12-14; not yet confirmed on our key (a probe on 2026-12-11 measured 30 and 1,000) ([docs/limits.md](docs/limits.md)).
- Published cap: 10 audits a day site-wide and 1 per visitor.
- An audit takes about 5 minutes (the Vercel Hobby function limit is 300 s per request, so an audit runs as several requests and resumes where it stopped).
- Over a limit, the site says so and shows the demo instead.

**Provider data note.** Free-tier AI providers may use the text sent to them. Audits send only public page text from the audited site and the questions built from it.

## What it does not measure

- Live search rankings, traffic or sales.
- JavaScript-rendered content: pages are read as served, with no browser.
- Scanned, damaged or over-2 MB PDFs: they are listed as skipped, with the reason. Other PDFs are read up to their first 10 pages (about 5,000 characters).
- Whether a live assistant such as ChatGPT or Perplexity would give the same answer. Answers come from the Gemini model working from the retrieved pages.

## Data kept

Stored in Upstash Redis:

- A run summary per site and date, kept without expiry (score, per-question pass or fail, catalog hash).
- A question set per site, reused while the catalog hash and the part numbers the catalog missed are unchanged.
- Audit data (snapshot, catalog, answers, full results) cached for 7 days.
- Visitor IPs appear only in the rate-limit counters (audits and quote requests), which expire after 2 days.
- Quote requests from the site's form (name, company, website, email, note), each at `quote:req:<UTC time>:<random>`, deleted after 90 days; no IP is stored with them. Each request is also emailed to the owner through Resend, which keeps sent email data 30 days; the owner's inbox keeps the email.

Visits to www.partcite.dev are counted with Vercel Web Analytics, without cookies. For each page view Vercel records the page, referrer, rough location, browser, OS and device type, tells visitors apart by a hash of the request that it drops after 24 hours, and shows us totals only. A click on a quote link (the hero button, the footer link or the form's email link) is one event named "Quote link click", and a request the form sent is one event named "Quote request sent"; neither carries other data. Audit inputs and results and the quote form's fields are never sent to it.

The site's privacy page (`frontend/privacy.html`) says the same in plain words. Change both together, with a new date on the page (D86). The terms are `frontend/terms.html`.

Design notes: [docs/research/redis-tracking.md](docs/research/redis-tracking.md).

## Tech stack and layout

Python 3, Flask functions on Vercel, a static frontend, Gemini and Groq through their SDKs, Upstash Redis over REST.

```
backend/audit/   crawl, extract, questions, retrieve, answer scoring, judge, store, summary
api/*.py         Flask functions: snapshot, catalog, questions, answer, grade, keepalive, quote
frontend/        static site (index.html, script.js, style.css, privacy.html, terms.html, demo/ sample results)
prompts/         frozen, versioned prompts (extract_v1, questions_v2, answer_v2, judge_v1)
data/colson/     hand-checked baseline: catalog, questions, trimmed crawl (see its README)
scripts/         baseline checkers (check_draft.py, check_questions.py)
tests/           pytest suite
docs/            limits, results schema, research, specs and plans
```

## Run locally

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

Environment variables (set them in your shell or a local env file; never commit values):

- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `KV_REST_API_URL` and `KV_REST_API_TOKEN`, the same names with a `PARTCITE_` prefix, or `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN`. Without them, outside Vercel, an in-memory store is used.

Tests make no AI calls. To view the site, serve the static folder:

```
.venv/bin/python -m http.server 8000 --directory frontend
```

The audit endpoints are the Flask functions in `api/`; the static server shows the page and the demo data only.

## Deploy notes

- Vercel project with `"framework": null`; `frontend/` is the output directory and `api/*.py` run as Python functions with `maxDuration` 300 and `backend/` and `prompts/` bundled.
- `.vercelignore` keeps the local env file, `tests`, `docs`, `data` and other working files out of the deploy.
- Set `GEMINI_API_KEY`, `GROQ_API_KEY` and the Redis variables in the Vercel project settings.
- The quote form (`/api/quote`) needs `RESEND_API_KEY` in the Vercel project and partcite.dev verified in Resend. Until both are set it answers 503, and the form points visitors to its email link.
- A daily cron (`/api/keepalive`, 12:00 UTC) touches Redis so the free database is not deleted for inactivity (Upstash deletes idle free databases after about 30 days).

## Future work

- Live-assistant tracking (ask real assistants, not only a Gemini model on retrieved pages).
- Full PDF catalogs, not only spec sheets.
- Look-ahead link ranking, so the retrieval budget is spent on the likelier pages.
- A question-refresh policy (for example every 90 days) so questions follow site changes.
- A paid tier with parallel calls for speed.
- A trend chart from run history.

## Docs

- [docs/limits.md](docs/limits.md): provider limits, measured numbers, T8 results
- [docs/results-schema.md](docs/results-schema.md): API and results contract
- [docs/research/ai-crawl-depth.md](docs/research/ai-crawl-depth.md)
- [docs/research/redis-tracking.md](docs/research/redis-tracking.md)
- [Design spec](docs/superpowers/specs/2026-12-08-sku-visibility-design.md)
- [data/colson/README.md](data/colson/README.md): the baseline
