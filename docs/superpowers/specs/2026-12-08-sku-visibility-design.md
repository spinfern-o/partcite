# SKU Visibility — design

Date: 2026-12-08
Builds on: `~/Downloads/2026-12-08-colson-sku-audit.md` (the "Colson plan"). Its scoring rules, retrieval rules and metrics still apply unless this doc changes them. This doc replaces the plan's hand-built answer key and offline-only demo with a public, automated tool.

## Intent and why

A portfolio piece: a public website where a manufacturer enters **their own website** and gets an audit. It looks and feels like an AI-visibility dashboard (Nevisible-style), and works the way FinDash (findash.tech) does: open the page, enter your input, get a dashboard, no account. It measures something visibility tools don't: **when an AI recommends one of the company's products, is it the exact right SKU for the buyer's constraints, and can the buyer verify that from the citation?**

Colson Robotics is the first site and reference example.

**Pitch (owner's decision, 2026-12-11):** *correctness and evidence for industrial parts.* Presence/SKU-tracking tools (Peec AI, Profound, AthenaHQ, etc.) already report whether products are mentioned; this project checks whether the recommended part meets the buyer's constraints and whether the cited source proves it. README and site copy lead with that, not with "Nevisible for SKUs." See `docs/superpowers/plans/2026-12-11-plan-audit.md`.

**Build mode (owner's decision, 2026-12-11):** implemented by coding agents from `docs/superpowers/plans/2026-12-11-sku-visibility-agents.md`. The finished site should feel like an AI-visibility SaaS such as Nevisible (landing page with URL box → live progress → scored dashboard → evidence drill-down) with its own name, copy and styling, never Nevisible's branding.

## Scope: what "any site" means (owner's decision)

Industrial parts catalogs, or any manufacturing site listing multiple SKUs with factual spec sources. Catalog schema stays close to the Colson model: exact part number, product type, measurable attributes with units and rating conditions. A site with no SKUs (e.g. a restaurant site) returns "no SKUs found" with a score of 0. *Claude's suggestion, owner may override: label it "0 SKUs found, not auditable" so it doesn't read as the AI failing.*

## Goals

- Visitor enters a site URL (and optionally two starting pages) and gets a full audit with no account and no install.
- Dashboard: overview + evidence view (below); every verdict traceable to an exact source passage.
- Cost to the owner ≈ $0: Vercel Hobby hosting, free AI tiers.

## Non-goals

- Tracking live brand mentions/share of voice in ChatGPT, Perplexity, etc.
- Accounts, login, payments, saved history beyond the cache, scheduling, alerts.
- Non-SKU sites (restaurants, services, software plans).

## Anti-goals (fails even if it "works")

- The same AI writes the answer and grades it. Grading is plain code first, then a *different* model with no shared context.
- A verdict with no source passage behind it.
- One visitor can break the tool for everyone (quota exhaustion).

## Constraints

- Vercel Hobby: free, can't buy overage, server functions stop at 5 minutes, 2 GB memory.
- AI on free tiers with per-minute and per-day limits. One audit ≈ 48 answer calls (12 held-out questions × 2 starting pages × 2 repeats, from the Colson plan) plus drafting and judging calls.
- Free-tier terms: inputs may be used by the provider to improve its products. Acceptable for public product pages; mention it on the site.
- Browsers can't fetch other sites' pages directly (CORS), so crawling must run server-side.
- Existing repo: `frontend/index.html` (a form that echoes input), empty `frontend/script.js`, empty `backend/app.py`.

## Approaches considered

| | Approach | Trade-off |
|-|-|-|
| A | Owner runs audits locally; static site replays saved results; owner reviews every key | Cheapest and most trustworthy, but visitors can't audit their own site. **Replaced** by owner's decision. |
| B | A plus local live mode on owner's laptop | Same limitation for visitors. Dropped. |
| **C (chosen)** | Public live tool on Vercel; automated review | What the owner wants the product to be. Risks handled below: quota (caching + per-visitor limit), 5-min function limit (one call per request), self-grading (separate judge). |

## What the owner decided

- Public website on Vercel where a visitor enters their own site; runs without an account.
- AI calls go through the server using the owner's **Gemini free-tier key** (no bill can be run up).
- **No manual review.** Grading is automated by a **second AI with zero context**: it sees only one claim and the cited passage, never the first AI's reasoning, prompts or the answer key.
- Dashboard layout = **A + B from the mockups**:
  - **Overview:** site input, headline scores, four stat tiles, one row per buyer question.
  - **Evidence view (click a row):** each starting page's runs, recommended SKU, claim-by-claim check (part exists, product type, each constraint, citation support), the quoted source passage, and pages visited.

## Claude's calls (owner may override)

- **Audit pipeline, one server request per step** so none hits the 5-minute limit; the browser drives the steps and shows progress:
  1. **Snapshot:** bounded crawl from the two starting pages (Colson plan limits: ≤4 extra pages, ≤2 hops). Default starting pages if the visitor gives none: the URL they entered plus its best-matching product/catalog link.
  2. **Catalog draft:** Gemini extracts SKU records from the snapshot. Each field is kept only if plain code finds its value in the page text (part number verbatim, number + unit present). This replaces the owner's manual answer-key review.
  3. **Questions:** Gemini drafts 16 buyer questions from the *verified* catalog, with expected acceptable SKUs computed by code from the catalog, not by the AI.
  4. **Runs:** 48 answer calls (Gemini), one per request; cached and resumable; errors kept as errors.
  5. **Grading:** deterministic checks first (part exists in catalog, product type, units/thresholds, quoted passage exists on cited page). Only claims code can't settle go to the judge.
  6. **Judge:** a different model family than Gemini, given only the claim + passage. A Llama model on Groq's free tier (owner confirmed Groq has a free tier; exact limits to check first when building). Verdicts: supported / contradicted / insufficient evidence.
  7. **Dashboard:** scored in the browser from the results JSON.
- **Score roll-up:** starting pages kept separate everywhere (Colson plan rule). Headline shows two numbers, one per starting page: evidence-backed correct recommendations ÷ answerable trials. Each row shows both pages' results across repeats (e.g. "Overview 2/2 · Guide 1/2") plus paired win/tie/loss.
- **Quota protection:** cache each finished audit by site + date (re-auditing the same site that day costs nothing and returns the cached result); limit each visitor to ~1 new audit per day by IP; show a clear "daily free limit reached, try tomorrow" message rather than failing.
- **Snapshot vs per-question budget:** the snapshot crawls a bigger same-domain graph (up to ~40 pages, 3 hops, from both starting pages); the Colson plan's ≤4 extra pages / ≤2 hops limit applies **per question** during retrieval, so link ranking and the two starting pages actually differ.
- **Global quota cap:** besides the per-visitor limit, a global daily cap of new audits sized from the free-tier limits (checked first thing when building). When hit, visitors see the cached Colson demo plus "daily free limit reached, try tomorrow". Default to **1 repeat** (24 answer calls per audit, as the Colson plan allows); repeatability is reported only on the Colson reference audit.
- **No judge available:** if no free non-Gemini judge fits, claims code can't settle are shown as "not checked" and left out of the score. Gemini never judges its own answers.
- **Prompts tuned once:** the 4 development questions are used once, on Colson, to tune and pin prompts. Every audit then drafts and runs 12 questions with the pinned prompts; the prompt version is shown in results.
- **Labels:** results from the judge model are labeled as AI-judged; deterministic verdicts labeled as checked.
- **Public content:** the dashboard shows only cited excerpts plus links to originals; full snapshots aren't stored publicly.
- **Stack:** plain HTML/CSS/JS frontend (replaces the current form); Python server functions on Vercel (reuse `backend/`).
- **Colson baseline (owner's decision):** the owner hand-checks Colson once (~8–12 SKUs, their fields and source passages, plus the question answer key), following the Colson plan's Week 1. This frozen baseline is a test fixture, not a product step: the automated catalog extraction and question drafting are tested against it, and the scorer's tests and seeded failures use it.
- **Order:** Colson end to end first (including the Colson plan's tests and seeded failures), then open it to other sites.

## Left to the builder

- Exact JSON schemas, file/module layout, tests (Colson plan's files are a good start).
- Crawling library, HTML text extraction, where the cache lives (e.g. Vercel Blob/KV within free limits).
- Which Gemini and judge models, prompt wording (pin both per run and show them in the results).
- Visual styling, matching the A + B mockups.
