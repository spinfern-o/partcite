# SKU Visibility Implementation Plan (agent-executed)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Agent, model, reviewer, lane and gate per task come from `docs/superpowers/plans/2026-12-11-agent-orchestration.md` (approved 2026-12-11). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public site where a manufacturer enters their website and gets a dashboard showing whether an AI recommends the exact right industrial part, with every verdict traced to the source passage. Pitch: *correctness and evidence for industrial parts.*

**Architecture:** Python modules in `backend/audit/` do the work (crawl, retrieve, extract, question, answer, score, judge, summarize). Flask apps in `api/*.py` (one per step, one AI call per request) run as Vercel functions. A static HTML/CSS/JS site in `frontend/` has a SaaS-style landing page, drives the audit with live progress, and renders the overview + evidence dashboard.

**Tech stack:** Python 3.14, pytest, requests, beautifulsoup4, Flask + flask-cors, Gemini API (free tier) for drafting/answering, Groq free tier (Llama) as judge, Vercel Hobby + a free KV store (picked in T0), plain HTML/CSS/JS.

**Spec:** `docs/superpowers/specs/2026-12-08-sku-visibility-design.md` (+ `~/Downloads/2026-12-08-colson-sku-audit.md` for scoring/metrics rules, + `docs/superpowers/plans/2026-12-11-plan-audit.md`).

## Global constraints

- Test command everywhere: `.venv/bin/python -m pytest -q` (no bare `python` on this machine).
- Each task touches only its listed files; the reviewer rejects anything else.
- Gemini never judges its own answers; judge = Groq Llama, sees only one claim + one passage.
- Code decides first; the judge only gets claims code marks `needs_judge`. Judge unavailable → `not_checked`, excluded from scores.
- **No-inference rule:** a value the page doesn't state stays `null`; never inferred.
- Snapshot ≤40 same-domain pages, ≤3 hops, ≤60 s total. Per question: ≤4 extra pages, ≤2 hops.
- Audit = 12 held-out questions × 2 start pages × 1 repeat = 24 answer calls. Model names + prompt version saved in every result.
- Every request finishes in <60 s locally (Vercel Hobby cap is 300 s). One AI call per request.
- Public output: cited excerpts + links only, never full page copies. `backend/data/` and `data/*/pages.json` are git-ignored except `data/colson/` (owner's baseline, excerpts only).
- Starting pages scored separately everywhere; no combined score.
- Messages (exact copy): `"couldn't read this site"`, `"0 SKUs found, not auditable"`, `"daily free limit reached, try tomorrow"`.
- Secrets only in `.env` (local) and Vercel env vars; agents never type, print or commit keys.
- Site: own name and styling; Nevisible-like flow only (landing → URL → progress → scored dashboard → evidence). Never Nevisible's name, logo, copy or colors.

## Review focus

1. **Site can't be read** (403, timeout, JS-only, robots-disallowed) → `"couldn't read this site"`, no crash, no score. → T1.
2. **AI returns broken JSON / API error mid-audit** → saved as error, audit continues, counted in errors ÷ planned. → T7, T9.
3. **Quota runs out mid-audit** → finished steps cached; retry resumes at first missing step. → T10.
4. **Same part, different spelling or units** (`38PM08228STO` / `38pm-08228-sto`; `8 in` / `8"` / `203.2 mm`) → equal. → T4.
5. **Spec only in a table row or a PDF** → table rows become passages; PDFs listed as `"pdf (not read yet)"`, so missing evidence isn't blamed on the AI. → T1.

---

## Owner step 0 (before any agent)

- [ ] Commit in-progress `backend/audit/crawl.py` and `tests/test_crawl.py`.
- [ ] Delete `api/venv/`. Confirm `.venv/bin/python -m pytest -q` → `4 passed`.

---

## Wave 1 (parallel): T0, T1, T2

### T0: Free-tier limits

**Files:** Create `docs/limits.md`.

- [ ] Record, each with source URL and date checked: Gemini free tier RPM/RPD and token limits for the chosen model; Groq free tier limits for the chosen Llama model; Vercel Hobby function duration, memory, invocations; a free Vercel-compatible KV store (default candidate: Upstash Redis via Vercel Marketplace) with command/storage limits.
- [ ] Compute and record: `calls_per_audit = 24 + extract_calls + question_calls + est_judge_calls(10)`; `global_daily_audit_cap = floor(min(gemini_RPD / gemini_calls_per_audit, groq_RPD / 10))`; `t8_call_budget = 20% of gemini_RPD`.
- [ ] Done when every number has a source link. Commit `docs: free-tier limits`.

### T1: Crawl audit fixes

**Files:** Modify `backend/audit/crawl.py`, `tests/test_crawl.py`, `api/snapshot.py`, `.gitignore`.

**Interfaces:**
- Keeps: `normalize(url) -> str`, `get_company_folder_name(url) -> str`, `fetch_html(url) -> str`, `extract_passages(soup, page_id) -> list[dict]`, `extract_links(soup, base_url) -> list[dict]`, `compute_hash(passages) -> str`.
- Changes: `snapshot(start_urls: list[str], max_pages=40, max_hops=3, max_seconds=60.0, fetch=fetch_html, robots=None, clock=time.monotonic) -> dict` → `{"pages", "unreachable", "error"}`. **No file writes.**
- Adds: `save_pages(site: str, pages: list[dict], base_dir: Path) -> Path` (writes `base_dir/data/<site>/pages.json`); `allowed_by_robots(url: str) -> bool` (uses `urllib.robotparser`, cached per domain). `robots=None` means no check, so tests never touch the network; `api/snapshot.py` passes `robots=allowed_by_robots`. `pick_start_pages(entered_url: str, pages: list[dict]) -> list[str]`: the entered URL plus the linked page whose anchor/title shares the most words with `{"product","products","catalog","selection","guide","series"}`, ties by page ID; used when the visitor gives one URL; constant `USER_AGENT = "SKUVisibilityAudit/0.1 (+https://<site>/about)"` sent by `fetch_html`.
- `fetch_html` raises `ValueError("pdf (not read yet)")` for `application/pdf`.

- [ ] Failing tests in `tests/test_crawl.py` (existing 4 must keep passing, minus their `monkeypatch` of `BASE_DIR`, which is no longer needed):

```python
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
```

- [ ] Run → new tests fail.
- [ ] Implement: `tr` → one passage, cell texts joined with `" | "`; decompose `nav`, `header`, `footer` with `script/style/noscript`; move the file write into `save_pages`; check `clock() - start > max_seconds` before each fetch; check `robots(url)` before each fetch.
- [ ] `api/snapshot.py`: route becomes `POST /api/snapshot`, calls `snapshot([website])` then `save_pages(...)` only when running locally (env `VERCEL` unset).
- [ ] `.gitignore`: add `__pycache__/`, `.pytest_cache/`, `.DS_Store`, `.env`, `.venv/`, `backend/data/`. Run `git rm -r --cached` on committed `__pycache__` and `.DS_Store` files.
- [ ] Run tests → all pass. Commit `feat(crawl): tables, noise removal, time budget, robots, pdf label`.

### T2: Results and API contract

**Files:** Create `docs/results-schema.md`, `frontend/demo/colson.json`.

- [ ] `docs/results-schema.md` defines, with one JSON example each:
  - **Endpoints** (all `POST`, JSON in/out, body always includes `site` and `date`): `/api/snapshot {website, start_urls?}` → `{pages_count, start_pages, unreachable, error}`; `/api/catalog` → `{skus_count, message?}`; `/api/questions` → `{questions:[{id,text}]}`; `/api/answer {question_id, start}` → `{run}`; `/api/grade` → `{results}`.
  - **Errors:** HTTP 429 `{error:"daily free limit reached, try tomorrow", scope:"visitor"|"global"}`; HTTP 422 `{error:"couldn't read this site"}`; HTTP 200 with `message:"0 SKUs found, not auditable"`; HTTP 502 `{error, step}` for provider failures.
  - **Results object:** `site, date, models{answer, judge}, prompt_version, start_pages{A:{url,label}, B:{url,label}}, summary{A:{...}, B:{...}}` with the four metrics as `{num, den}` (correct_cited / answerable; correct_clarify_or_nomatch / matching; unsupported / recommendations; errors / planned), `paired{wins, ties, losses}`, and `questions[]`, each with `id, text, expected_response, runs{A:[run], B:[run]}`. A run: `status, response_type, sku, visited[], claims[{field, value, unit, status, checked_by:"code"|"judge"|null, reason, passage{id, text, url}}]`.
  - Claim statuses: `supported | contradicted | insufficient | needs_judge | not_checked`. Run statuses: `ok | parse_error | api_error`.
  - Flags: `synthetic: true|false` on results and on each run.
- [ ] `frontend/demo/colson.json`: `synthetic: true`, 6 questions covering every claim status, both run error statuses, a clarify case, and a no-match case, so T11 can render every state.
- [ ] Commit `docs: results and API contract`. **Gate:** opus review, then owner approval before T9/T10/T11 start.

---

## Wave 2

### T3: Colson baseline scaffold (agent) + fill (owner)

**Files:** Create `data/colson/pages.json`, `data/colson/catalog.json`, `data/colson/questions.json`, `data/colson/README.md`.

- [ ] Agent: run the post-T1 `snapshot()` on the Colson Robotics overview + selection guide; save as `data/colson/pages.json`, trimmed to cited-relevant pages (keep passages, drop pages with no product text).
- [ ] Agent: write `catalog.json` as `{"skus": []}` plus a commented example in `README.md` using the SKU shape below. `questions.json` is `{"questions": []}` plus a README example.
  - SKU: `{sku, product_type, fields:{<name>:{value, unit, page_id, passage_id, scope:"exact"|"series", conditions}}}`
  - Question: `{id, text, constraints:{...}, acceptable_skus:[], expected_response:"recommend"|"clarify"|"no_match", split:"dev"|"heldout"}`
- [ ] **Owner:** fill 8–12 SKUs and 16 questions (4 dev, 12 held-out, all four question types), checking each field against its cited passage. Commit `data: Colson baseline (hand-checked)`. This commit unblocks T4's last test, T5 and T8.

### T4: Validator and units

**Files:** Create `backend/audit/validate.py`, `backend/audit/units.py`, `tests/test_validate.py`, `tests/test_units.py`.

**Interfaces:** `validate_catalog(catalog: dict, pages: list[dict]) -> list[str]`; `normalize_sku(s: str) -> str` (uppercase, strip spaces and hyphens); `to_base_unit(value: float, unit: str) -> tuple[float, str]` (length → mm, mass/load → kg, accepts `in`, `"`, `inch`, `mm`, `cm`, `lb`, `lbs`, `kg`).

- [ ] Failing tests:

```python
assert normalize_sku("38PM08228STO") == normalize_sku("38pm-08228-sto") == normalize_sku(" 38PM 08228STO ")
assert to_base_unit(8, "in") == to_base_unit(8, '"') == (203.2, "mm")
assert to_base_unit(600, "lb")[0] == pytest.approx(272.155, rel=1e-3)
# validate_catalog: duplicate sku → error; field.page_id not in pages → error;
# field.passage_id not on that page → error; scope "series" with conditions == "exact rating" → error
```

- [ ] Implement → pass. **After T3 owner commit:** add `test_colson_baseline_is_valid` (real files → `[]`). Commit.

### T5: Scorer (needs owner baseline)

**Files:** Create `backend/audit/score.py`, `data/colson/example_answers.json`, `tests/test_score.py`.

**Interfaces:** `score(question: dict, answer: dict, catalog: dict, pages: list[dict]) -> dict` → `{verdict: "correct"|"incorrect"|"correct_clarify"|"correct_no_match"|"wrong_response_type", reasons: [str], claims: [claim]}`. Claim shape and statuses per `docs/results-schema.md`; `checked_by="code"` for every status except `needs_judge`.

- [ ] `example_answers.json` (all `synthetic: true`): wrong configuration, invented SKU, wheel-vs-caster, correct SKU + irrelevant citation, missing capacity, multiple qualifying parts, ambiguous vehicle load (expects clarify), correct answer in equivalent units.
- [ ] Failing tests, one per example, asserting verdict **and** reason, e.g.:

```python
r = score(q_caster, ex["wheel_vs_caster"], catalog, pages)
assert r["verdict"] == "incorrect" and any("product_type" in x for x in r["reasons"])
r = score(q, ex["invented_sku"], catalog, pages)
assert r["claims"][0]["status"] == "contradicted" and "not in catalog" in r["claims"][0]["reason"]
r = score(q, ex["irrelevant_citation"], catalog, pages)
assert r["verdict"] == "correct" and any(c["status"] == "insufficient" for c in r["claims"])
```

- [ ] Rules to encode: quote not found verbatim on cited page → `needs_judge` (never `supported`); a `scope:"series"` value can't support an exact-SKU rating claim → `insufficient`; numeric constraints compared after `to_base_unit`.
- [ ] Implement → pass. Print one claim-by-claim verdict and include it in the commit message body. Commit.

### T6: Retrieval

**Files:** Create `backend/audit/retrieve.py`, `tests/test_retrieve.py`.

**Interfaces:** `retrieve(question_text: str, start_page_id: str, pages: list[dict], max_extra=4, max_hops=2, max_chars=12000) -> dict` → `{visited: [page_id], passages: [{id, text, url}]}`. Rank outgoing links by count of shared lowercase word tokens (len ≥ 3) between the question and the anchor + target title; ties by page ID.

- [ ] Failing tests: ≤4 extra pages; ≤2 hops; deterministic (same call twice → equal); a URL absent from `pages` never visited; two start pages on the `fake_site` fixture give different `visited`; total passage chars ≤ `max_chars`.
- [ ] Implement → pass. Commit.

### T7: Model adapter (owner gate: keys in `.env`)

**Files:** Create `backend/audit/llm.py`, `tests/test_llm.py`; add `google-genai`, `groq`, `python-dotenv` to `requirements.txt`.

**Interfaces:** `ask(provider: "gemini"|"groq", model: str, prompt: str, prompt_version: str, client=None) -> dict` → `{raw, parsed, status: "ok"|"parse_error"|"api_error", error, model, prompt_version}`. Never raises. `parsed` = JSON from the response (strip code fences).

- [ ] Failing tests with fake clients: valid JSON → `ok`; `"not json"` → `parse_error`, `raw` kept; client raises → `api_error`, `error` set.
- [ ] Implement → pass. One live smoke call per provider (`{"ok": true}` prompt), result recorded in the commit body, no key printed. Commit.

### T8: Extraction and question drafting (needs owner baseline, T0 budget)

**Files:** Create `backend/audit/extract.py`, `backend/audit/questions.py`, `prompts/extract_v1.txt`, `prompts/questions_v1.txt`, `tests/test_extract.py`, `tests/test_questions.py`; modify `docs/limits.md` (append results).

**Interfaces:** `draft_catalog(pages: list[dict], ask=ask) -> dict`; `verify_catalog(draft: dict, pages: list[dict]) -> dict` (keeps a field only if its value, and unit when given, appears in the cited passage text; drops SKUs not found verbatim on any page; zero SKUs → `{"skus": [], "message": "0 SKUs found, not auditable"}`); `draft_questions(catalog: dict, n=12, ask=ask) -> list[dict]`; `acceptable_skus(constraints: dict, catalog: dict) -> list[str]` (pure code).

- [ ] Failing tests: value not on its passage → dropped; SKU absent from pages → dropped; missing value stays `null` (no-inference rule); zero SKUs → message; `acceptable_skus` reproduces the owner's `acceptable_skus` for every held-out Colson question.
- [ ] Implement → pass.
- [ ] Measure on real Colson: SKUs found ÷ baseline SKUs, correct fields ÷ baseline fields. Tune prompts on the **4 dev questions only**, ≤5 rounds, ≤`t8_call_budget` calls. **If field match < 80% after round 5, stop and report to owner.** Freeze `_v1`.
- [ ] Append match rate, rounds and calls spent to `docs/limits.md`. Commit.

### T9: Runs, judge, summary, contract test

**Files:** Create `backend/audit/run.py`, `backend/audit/judge.py`, `backend/audit/summary.py`, `prompts/answer_v1.txt`, `prompts/judge_v1.txt`, `tests/test_run.py`, `tests/test_judge.py`, `tests/test_summary.py`, `tests/test_contract.py`.

**Interfaces:** `answer_question(question: dict, start_page_id: str, pages: list[dict], ask=ask) -> dict` (a run per the contract); `judge_claim(claim: dict, passage_text: str, ask=ask) -> str` (`supported|contradicted|insufficient|not_checked`); `grade(questions, runs, catalog, pages, judge=judge_claim) -> list[dict]` (calls `score`, sends only `needs_judge` claims to the judge, sets `checked_by`); `summarize(site, date, graded, meta) -> dict` (the contract's results object).

- [ ] Failing tests: answer prompt contains none of `acceptable_skus`, `expected_response`, catalog field values; judge prompt contains only the claim text and passage text; judge `api_error` → `not_checked`, excluded from num and den; `summarize` keeps A and B separate and computes the four `{num, den}` metrics plus paired win/tie/loss; `test_contract.py` checks every key and enum in the summary against `docs/results-schema.md` (encode the schema as a dict in the test).
- [ ] Implement → pass. Run one full Colson audit locally via a throwaway script; don't commit the script. Commit.

### T10: Vercel layer, cache, quota

**Files:** Create `backend/audit/store.py`, `tests/test_store.py`, `api/catalog.py`, `api/questions.py`, `api/answer.py`, `api/grade.py`, `vercel.json`; modify `api/snapshot.py`, `requirements.txt`.

**Interfaces:** `Store` protocol with `get(key) -> dict|None`, `put(key, value) -> None`, `incr(key, ttl_s) -> int`; `MemoryStore` (tests) and `KVStore` (T0's pick, from env vars); `check_quota(store, ip, today, global_cap) -> "ok"|"visitor_limit"|"global_limit"`; cache keys `audit:{site}:{date}:{step}` and `audit:{site}:{date}:answer:{qid}:{start}`. Every `api/*.py` returns cached JSON when present, before quota or AI. Quota is counted once per new audit (at `/api/snapshot`), not per step.

- [ ] Failing tests with `MemoryStore`: second identical request served from cache with zero `ask` calls; second new audit from one IP same day → `visitor_limit` (HTTP 429, `scope:"visitor"`); audit number `global_cap + 1` → `global_limit`; interrupted audit (answers 1–10 cached) resumes at answer 11 the next call.
- [ ] Implement. Endpoints follow `docs/results-schema.md` exactly. `vercel.json`: serve `frontend/` as static output, Python functions in `api/`.
- [ ] Verify `vercel dev`: each endpoint < 60 s. deployment-expert reviews `vercel.json` + function config. Commit.

### T11: Site (own session + worktree, after contract approval)

**Files:** Modify `frontend/index.html`, `frontend/script.js`; create `frontend/style.css`, `frontend/assets/*`. Reads only `frontend/demo/colson.json`.

Use the `design-taste-frontend` skill. Product name: pick one that is not "Nevisible" or confusable with it; propose it in the commit message for the owner.

- [ ] **Landing:** hero with the pitch ("correctness and evidence for industrial parts"), URL box + optional second start page, "How it works" (crawl → ask → check → evidence), a sample report preview from the demo JSON, FAQ (what's measured, what isn't: live rankings and sales; free-tier data note), footer with model names + prompt version.
- [ ] **Progress:** "Step X of Y" with step names; per-answer ticks.
- [ ] **Overview (layout A):** two headline scores (A and B), four metric tiles as `num / den`, one row per question showing "Overview a/b · Guide c/d" and paired result.
- [ ] **Evidence (layout B):** both runs side by side; SKU; claim table with status, `checked_by` badge (checked by code / AI-judged / not checked), reason, quoted passage with link; pages visited.
- [ ] **States:** couldn't read site; 0 SKUs; daily limit (shows demo below it); provider error; synthetic-data label.
- [ ] Reviewer: screenshots at 1280 px and 375 px of every state above; keyboard-only pass through form and rows; text contrast ≥ 4.5:1. Commit.

---

## Join

### T11b: Wire to real backend

**Files:** Modify `frontend/script.js`; regenerate `frontend/demo/colson.json` (`synthetic: false`, real cached Colson audit); create `frontend/demo/seeded-failure.json` (`synthetic: true`, one labeled wheel-vs-caster failure).

- [ ] Replace demo loading with the endpoint sequence from the contract; keep demo as fallback on 429.
- [ ] Reviewer repeats T11's screenshot set against `vercel dev` with a real Colson run. Commit.

### T12: README and deploy (owner gate)

**Files:** Create/modify `README.md`.

- [ ] README: pitch; how verdicts are decided (code first, separate judge); Colson baseline match rate from `docs/limits.md`; limits and caps; free-tier provider data note; "doesn't measure live search rankings or sales"; complementary to presence trackers (Peec AI, Profound); future work: live-assistant tracking, PDF reading; local run + test commands.
- [ ] **Owner:** add `GEMINI_API_KEY`, `GROQ_API_KEY`, KV env vars in Vercel; approve deploy; deployment-expert deploys; owner records the 60-second demo using `seeded-failure.json`. Commit README.

### T13: Final check (read-only)

- [ ] `code-review` at high on the branch.
- [ ] `verification-before-completion`: `.venv/bin/python -m pytest -q` all green; on the live site: Colson audit completes with real scores; a restaurant site → `"0 SKUs found, not auditable"`; `notarealdomain.xyz` → `"couldn't read this site"`; second audit same IP → `"daily free limit reached, try tomorrow"` with demo shown. Report each with evidence.
