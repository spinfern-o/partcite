# SKU Visibility Implementation Plan

> **For the builder (you):** you write all the code. This plan tells you which files, which functions, what each test checks, and what to search when something is new. Tick the boxes (`- [ ]`) as you go.

**Goal:** A public website where a manufacturer enters their site and gets a dashboard showing whether an AI recommends their exact right SKU, with citations that hold up.

**Architecture:** Python modules in `backend/audit/` do the work (crawl, extract, question, answer, score, judge). Thin Vercel Python functions in `api/` call one module each, one step per request. A plain HTML/JS page in `frontend/` drives the steps, shows progress, and renders the overview + evidence dashboard.

**Tech stack:** Python 3, pytest, `requests` + `beautifulsoup4` (crawl), Gemini API free tier (drafting + answering), Groq free tier with a Llama model (judge), Vercel Hobby (static site + Python functions + a small key-value store for cache/quota), plain HTML/CSS/JS.

**Spec:** `docs/superpowers/specs/2026-12-08-sku-visibility-design.md` (builds on `~/Downloads/2026-12-08-colson-sku-audit.md`). Read both before starting.

## Global constraints

- Gemini never judges its own answers. Judge = Groq Llama, sees only one claim + one passage.
- Code decides correctness first; the judge only gets claims code can't settle. No judge available → "not checked", left out of the score.
- Starting pages are scored separately everywhere. No single combined score.
- Snapshot: up to ~40 same-domain pages, 3 hops. Per question: ≤4 extra pages, ≤2 hops.
- Each audit: 12 questions × 2 starting pages × 1 repeat = 24 answer calls. Prompts pinned; prompt version + model names saved in every result.
- Every server function finishes well under 5 minutes (Vercel Hobby limit). One AI call per request.
- Public output: only cited excerpts + links, never full page copies.
- No-SKU site → "0 SKUs found, not auditable".
- Quota: cache by site + date; ~1 new audit per visitor (IP) per day; global daily cap; when capped, show the cached Colson demo + "daily free limit reached, try tomorrow".
- API keys live only in Vercel environment variables, never in the frontend or git.

## Review focus

The things the design implies but no feature test naturally hits. Each has a test in the task named.

1. **Site can't be read** (403, timeout, JavaScript-only page with no text): show "couldn't read this site", don't crash or score 0. → Task 4.
2. **AI returns broken JSON or an API error mid-audit:** save it as an error, keep going, count it in "errors / planned runs". → Task 7.
3. **Quota runs out halfway through an audit:** finished steps stay cached; the visitor sees the limit message, and tomorrow's retry resumes instead of starting over. → Task 9.
4. **Same part, different spelling** (`38PM08228STO` vs `38pm-08228-sto`, `8 in` vs `8"` vs `203 mm`): matched as the same. → Task 3.
5. **Messy URL input** (`colsongroup.com` without https, trailing paths, a redirect to another domain): normalized; crawl never leaves the entered domain. → Task 4.

---

## Week 0 · Check the free limits (first 2 hours)

### Task 0: Write down the real limits

**Files:** Create `docs/limits.md`.

- [ ] Look up and record, with the date and source link: Gemini free-tier requests per minute and per day for the model you'll use; Groq free-tier limits for a Llama model; Vercel Hobby function duration, memory and key-value store limits.
- [ ] Compute: calls per audit ≈ 24 answers + catalog drafting + question drafting + judge calls (estimate ~10). Divide the daily limit by that number → your **global daily audit cap**. Write it down.
- [ ] Get both API keys; put them in a local `.env` file and add `.env` to `.gitignore`.
- **Search:** `Gemini API rate limits free tier`, `Groq rate limits`, `Vercel Hobby limits`, `python dotenv`.
- **Done when:** `docs/limits.md` has all numbers and the daily cap.

---

## Week 1 · Colson baseline (hand-checked)

### Task 1: Hand-checked Colson catalog, pages and questions

**Files:**
- Create: `data/colson/pages.json`, `data/colson/catalog.json`, `data/colson/questions.json`
- Create: `backend/audit/validate.py`
- Test: `tests/test_validate.py`

**Interfaces:**
- Produces: `validate_catalog(catalog: dict, pages: dict) -> list[str]` (list of error messages; empty = valid).
- Produces the JSON shapes every later task uses:
  - page: `id`, `url`, `title`, `fetched_on`, `passages` (list of `{id, text}`), `links` (list of `{to_url, anchor}`), `hash`
  - SKU: `sku`, `product_type`, `fields` (each: `value`, `unit`, `page_id`, `passage_id`, `scope` = `"exact"` or `"series"`, `conditions`)
  - question: `id`, `text`, `constraints`, `acceptable_skus`, `expected_response` (`recommend` / `clarify` / `no_match`), `split` (`dev` / `heldout`)

- [ ] By hand, follow the Colson plan's Week 1: trace the Robotics overview and the selection guide, record 8–12 SKUs (start with AN0822808MAX and 38PM08228STO), 16 questions (4 dev, 12 held-out) covering all four question types.
- [ ] Write failing tests: duplicate SKU → error; field pointing at a page ID that doesn't exist → error; field with `scope: "series"` used as an exact rating → error; the real Colson files → no errors.
- [ ] Run `python -m pytest -q tests/test_validate.py`. Expect failures.
- [ ] Write `validate_catalog` until they pass.
- [ ] Commit: "Colson baseline + validator".
- **Search:** `python json load`, `pytest tutorial`, `test driven development python`.

---

## Week 2 · Scorer (plain code, no AI)

### Task 2: Answer format and example answers

**Files:** Create `data/colson/example_answers.json`.

- [ ] Write one example answer per fixture in the Colson plan's Week 2 list (wrong configuration, invented SKU, wheel vs caster, correct SKU with irrelevant citation, missing capacity, multiple qualifying parts, ambiguous vehicle load, one correct answer using equivalent units). Label all of them `"synthetic": true`.
- Answer shape: `response_type`, `sku`, `claims` (list of `{field, value, unit, page_id, passage_id}`).

### Task 3: `score()`

**Files:**
- Create: `backend/audit/score.py`, `backend/audit/units.py`
- Test: `tests/test_score.py`, `tests/test_units.py`

**Interfaces:**
- Produces: `normalize_sku(s: str) -> str`; `to_base_unit(value: float, unit: str) -> tuple[float, str]`.
- Produces: `score(question: dict, answer: dict, catalog: dict, pages: dict) -> dict` returning `{verdict, reasons, claims}`, where each claim has a `status` of `supported`, `contradicted`, `insufficient` or `needs_judge`, plus a one-line `reason`.

- [ ] Failing tests in `test_units.py`: `38PM08228STO`, `38pm-08228-sto` and ` 38PM 08228STO ` normalize to the same value; `8 in`, `8"` and `203.2 mm` convert to the same base value. *(Review focus 4.)*
- [ ] Failing tests in `test_score.py`, one per example answer from Task 2: assert the verdict and the reason (e.g. the wheel-vs-caster answer is contradicted on `product_type`; the invented SKU is contradicted on "part exists"; the correct SKU with an irrelevant citation has the right SKU but citation `insufficient`).
- [ ] Rule to encode: a quoted passage that isn't found word for word on the cited page → `needs_judge`, never `supported`.
- [ ] Implement until green. Run `python -m pytest -q`.
- [ ] Print the claim-by-claim verdict for one example and compare it with your hand-scored version.
- [ ] Commit.
- **Search:** `python string normalize regex`, `unit conversion python`, `pytest parametrize`.

---

## Week 3 · Crawling and per-question retrieval

### Task 4: `snapshot()`

**Files:**
- Create: `backend/audit/crawl.py`
- Test: `tests/test_crawl.py`, plus saved HTML files in `tests/fixtures/html/`

**Interfaces:**
- Produces: `normalize(url: str) -> str` (built as `normalize`, not `normalize_url`).
- Produces: `snapshot(start_urls: list[str], max_pages: int = 40, max_hops: int = 3, fetch=fetch_html) -> dict` returning `{pages, unreachable, error}`. `fetch` lets tests pass a fake fetcher instead of the internet. `snapshot()` only returns data; it does not write files.
- Produces: `save_pages(site: str, pages: list[dict], base_dir: Path) -> Path`, called by the route/script, not by `snapshot()`.

- [ ] Failing tests:
  - `colsongroup.com` → `https://colsongroup.com/`; links to other domains are never followed; a redirect to another domain is recorded in `unreachable`. *(Review focus 5.)*
  - never more than 40 pages or 3 hops.
  - 403 / timeout → the page appears in `unreachable`; if *every* start page fails or has no text, `error` = `"couldn't read this site"`. *(Review focus 1.)*
  - passages are split from the page text, and each page gets a content hash.
  - `pick_start_pages(entered_url: str, pages: dict) -> list[str]`: if the visitor gives only one URL, the second start page is the linked page whose anchor/title best matches catalog words ("product", "catalog", "selection", "guide"); ties broken by page ID.
- [ ] Implement until green. Save two real Colson pages as fixtures once, by hand.
- [ ] Commit.
- **Search:** `python requests get timeout`, `beautifulsoup get text`, `breadth first search`, `urllib.parse urljoin`, `hashlib sha256`, `robots.txt`.

**Audit fixes (2026-12-11; BFS, hops, passages, links and hash are built and tested):**
- [ ] **Spec tables:** passages must include table rows (`tr`), one passage per row, cells joined with ` | `. Test: a page with a `<table>` row "Load capacity | 600 lb" produces that passage. SKU specs usually live in tables; without this, extraction in Task 7 has nothing to read.
- [ ] **Menu noise:** remove `nav`, `header`, `footer` before collecting passages. Test: a page whose only `li` items sit inside `<nav>` produces no passages from them.
- [ ] **No file writes in `snapshot()`:** move the JSON save into `save_pages()`; Vercel's filesystem is read-only outside `/tmp`. Tests then no longer need `monkeypatch` on `BASE_DIR`.
- [ ] **Time budget:** stop crawling after `max_seconds: float = 60` total and record the rest as not visited. 40 pages × a 10 s timeout could otherwise reach 400 s, past Vercel's 300 s limit. Test with a fake fetcher plus a fake clock.
- [ ] **Politeness:** send a `User-Agent` naming the tool, honour `robots.txt` (`urllib.robotparser`), and skip disallowed URLs with reason `"robots.txt"`. Test: a disallowed path lands in `unreachable`.
- [ ] **PDF spec sheets:** for now keep them in `unreachable` with reason `"pdf (not read yet)"` and count them in the report, because missing evidence must be distinguishable from a wrong answer. Reading PDFs (with page numbers, per the Colson plan) is a stretch task after Week 6.
- [ ] **Repo hygiene:** add `__pycache__/`, `.pytest_cache/`, `.DS_Store`, `.env`, `.venv/` and `backend/data/` to `.gitignore`, and untrack the committed `.pyc` and `.DS_Store` files with `git rm --cached`.
- **Search:** `beautifulsoup table rows`, `urllib.robotparser`, `requests user agent header`, `time.monotonic`, `git rm --cached`.

### Task 5: `retrieve()`

**Files:**
- Create: `backend/audit/retrieve.py`
- Test: `tests/test_retrieve.py`

**Interfaces:**
- Consumes: `pages` from `snapshot()`.
- Produces: `retrieve(question_text: str, start_page_id: str, pages: dict, max_extra: int = 4, max_hops: int = 2, max_tokens: int = 3000) -> dict` returning `{visited, passages}`.

- [ ] Failing tests: link ranking by word overlap between the question and the anchor/title, with ties broken by page ID; never more than 4 extra pages or 2 hops; the same input gives the same output twice; a page in `unreachable` never appears; two different start pages can give different `visited` lists.
- [ ] Implement until green. Commit.
- **Search:** `tokenize text python`, `set intersection python`, `sorted with key tuple python`.

---

## Week 4 · AI drafting, checked by code

### Task 6: Model adapter

**Files:**
- Create: `backend/audit/llm.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces: `ask(provider: str, model: str, prompt: str, prompt_version: str) -> dict` returning `{raw, parsed, status, error, model, prompt_version}`. `provider` is `"gemini"` or `"groq"`; keys are read from environment variables.

- [ ] Failing tests that use a fake client, so no internet is needed: valid JSON → `parsed` is filled and `status` = `"ok"`; broken JSON → `status` = `"parse_error"` with `raw` kept; an API error → `status` = `"api_error"`. Nothing raises. *(Review focus 2.)*
- [ ] Implement, then make one real call to each provider by hand.
- [ ] Commit.
- **Search:** `Gemini API python quickstart`, `Gemini structured output JSON`, `Groq python SDK`, `environment variables python os.environ`, `mock in pytest`.

### Task 7: Catalog extraction and question drafting

**Files:**
- Create: `backend/audit/extract.py`, `backend/audit/questions.py`, `prompts/extract_v1.txt`, `prompts/questions_v1.txt`
- Test: `tests/test_extract.py`, `tests/test_questions.py`

**Interfaces:**
- Consumes: `ask()`, `normalize_sku()`, `to_base_unit()`, `validate_catalog()`.
- Produces: `draft_catalog(pages: dict) -> dict`; `verify_catalog(draft: dict, pages: dict) -> dict` (keeps only fields whose value is found on the cited passage); `draft_questions(catalog: dict, n: int = 12) -> list[dict]`; `acceptable_skus(constraints: dict, catalog: dict) -> list[str]`.

- [ ] Failing tests for `verify_catalog`: a field whose value isn't on its passage is dropped; a SKU that isn't on any page is dropped; zero SKUs left → the result says `"0 SKUs found, not auditable"`.
- [ ] Failing tests for `acceptable_skus`, using the Colson baseline: each held-out question's computed list equals your hand-made `acceptable_skus`.
- [ ] Implement. Then run `draft_catalog` + `verify_catalog` on the real Colson snapshot and compare with the baseline. Write the match rate (SKUs found, fields correct) in `docs/limits.md` under "Extraction accuracy".
- [ ] Use the 4 dev questions to tune both prompts until the match rate stops improving. Freeze them as `_v1`. Never tune on held-out questions.
- [ ] Commit.
- **Search:** `prompt engineering extraction JSON`, `few-shot prompting`, `precision and recall`.

---

## Week 5 · Answers, judge, and server functions

### Task 8: Answer runs and the judge

**Files:**
- Create: `backend/audit/run.py`, `backend/audit/judge.py`, `backend/audit/summary.py`, `prompts/answer_v1.txt`, `prompts/judge_v1.txt`
- Test: `tests/test_run.py`, `tests/test_judge.py`, `tests/test_summary.py`

**Interfaces:**
- Consumes: `retrieve()`, `ask()`, `score()`.
- Produces: `answer_question(question: dict, start_page_id: str, pages: dict) -> dict` (one run: visited, passages sent, raw/parsed answer, status); `judge_claim(claim: dict, passage_text: str) -> str` (`supported` / `contradicted` / `insufficient` / `not_checked`); `summarize(runs: list[dict]) -> dict`.

- [ ] Failing tests:
  - the answer prompt never contains `acceptable_skus` or catalog labels.
  - the judge prompt contains only the claim and the passage: no question, no answer reasoning, no catalog.
  - the Groq call fails → `not_checked`, and `not_checked` claims don't count in the score.
  - `summarize` keeps the two starting pages separate and returns the Colson plan's Week 4 counts: evidence-backed correct ÷ answerable; correct clarify/no-match ÷ matching trials; unsupported ÷ recommendations; errors ÷ planned. It also returns paired win/tie/loss per question.
- [ ] Implement. Run the full Colson audit locally once from a small script and look at the summary.
- [ ] Commit.
- **Search:** `LLM as a judge`, `Groq llama models`.

### Task 9: Vercel functions, cache and quota

**Files:**
- Create: `api/snapshot.py`, `api/catalog.py`, `api/questions.py`, `api/answer.py`, `api/grade.py`, `backend/audit/store.py`, `vercel.json`, `requirements.txt`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: Tasks 4–8.
- Produces: `store.get(key) / store.put(key, value)`; `store.check_quota(ip: str, today: str) -> str` (`"ok"`, `"visitor_limit"` or `"global_limit"`); every `api/*` endpoint takes `{site, date, ...}` and returns saved JSON when it already exists.
- Cache keys: `audit:{site}:{date}:{step}` and `audit:{site}:{date}:answer:{question_id}:{start}`.

- [ ] Failing tests using an in-memory fake store:
  - the second request for the same step is served from the cache without calling the AI.
  - a second new audit from the same IP on the same day → `visitor_limit`.
  - audits past the daily cap from `docs/limits.md` → `global_limit`.
  - quota runs out mid-audit → the steps already done stay cached; a retry the next day resumes from the first missing step. *(Review focus 3.)*
- [ ] Implement. Test locally with `vercel dev`, then check that no single request takes longer than ~60 s.
- [ ] Commit.
- **Search:** `Vercel Python serverless function`, `vercel dev`, `Vercel KV` or `Upstash Redis free`, `get client IP Vercel`, `idempotent API`.

---

## Week 6 · Dashboard, deploy, write-up

### Task 10: Dashboard (layouts A + B)

**Files:**
- Modify: `frontend/index.html` (your form, which already takes "website")
- Create/Modify: `frontend/script.js`, `frontend/style.css`, `frontend/demo/colson.json` (the cached Colson audit)

- [ ] On submit: call `/api/snapshot`, then `/api/catalog`, `/api/questions`, each `/api/answer` one at a time, then `/api/grade`, showing "step X of Y" as it goes.
- [ ] Overview (A): two headline scores (one per starting page), four tiles, one row per question showing "Overview a/b · Guide c/d".
- [ ] Evidence view (B), when a row is clicked: each starting page's recommended SKU, the claim-by-claim check, the quoted passage with a link to the original, the pages visited, and labels for "checked by code", "AI-judged" and "not checked".
- [ ] Messages: "couldn't read this site", "0 SKUs found, not auditable", "daily free limit reached, try tomorrow" (shown with the Colson demo).
- [ ] The results JSON sent to the browser holds only cited excerpts plus links, never whole pages. Add a footer line saying the AI providers' free tiers may use the inputs, and showing the model names and prompt version for the audit.
- [ ] Check by hand: run Colson, a site with no SKUs, and a misspelled URL; open the page on a phone width.
- **Search:** `fetch API async await`, `JavaScript render table from JSON`, `CSS grid dashboard`, `details summary HTML`, `accessible color contrast`.

### Task 11: Deploy and README

**Files:** Create `README.md`.

- [ ] Add the API keys as Vercel environment variables, deploy, and run one Colson audit on the live site.
- [ ] Write the README: what it measures, how verdicts are decided (code first, then a separate judge), the Colson baseline match rate, limits, the fact that free-tier inputs may be used by providers, and that this can't measure live search rankings or sales.
- [ ] Run `python -m pytest -q`: all green.
- [ ] Record a 60-second demo: one buyer question and the evidence behind its verdict. If every answer passes, show a labeled seeded failure.
- **Search:** `Vercel environment variables`, `deploy to Vercel from GitHub`, `writing a good README`.

---

**Definition of done:** a visitor enters a manufacturer site, watches the audit run, and can click any verdict to see the exact passage behind it, with the two starting pages compared. The automated pipeline's accuracy on the hand-checked Colson baseline is published in the README. If time runs short, cut in this order: phone layout polish, then the second starting page's default-detection (ask the visitor for both), then the judge (ship with "not checked").
