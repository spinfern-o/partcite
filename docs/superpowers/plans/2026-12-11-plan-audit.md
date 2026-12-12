# Plan audit and market check: SKU Visibility

Date: 2026-12-11
Audits: `docs/superpowers/plans/2026-12-08-sku-visibility.md` against the design doc, the code on `main` (`1d9e64a`), and the AI-visibility tool market.

## 1. Where the build stands

| Plan task | Status |
|-|-|
| Week 0: free-tier limits | Not done. No `docs/limits.md`, so the daily audit cap is still unknown. |
| Week 1: hand-checked Colson baseline | Not done. |
| Week 2: scorer | Not done. |
| Week 3, Task 4: crawl | **Mostly done.** BFS queue, 3 hops, 40 pages, same-domain only, redirect and content-type checks, passages, links, hash, saved JSON, 4 passing tests. |
| Week 3, Task 5 onward | Not started. |

Work so far has jumped to Week 3. That's fine for learning, but **the Colson baseline (Week 1) has to come before Gemini (Week 4)**. Without it, there's no way to tell whether extraction is right.

## 2. Problems in the plan and the code

Added to Task 4 as "Audit fixes" in the plan. In order of impact:

1. **Spec tables aren't captured.** Passages come from `p`, `h1–h3` and `li` only. On manufacturer sites, the diameter, load and material usually sit in `<table>` rows, so extraction would have little to read. This is the biggest risk to the whole pipeline.
2. **`snapshot()` writes files.** Vercel can't write there, and the tests have to work around it. Move the save to the caller.
3. **No total time budget.** The worst case is 40 pages × a 10 s timeout = 400 s, which is past Vercel's 300 s limit.
4. **PDF spec sheets are rejected.** Colson-style datasheets are often PDFs. Today they look the same as "page not found". At minimum, label them, so the report can say "evidence exists but wasn't read" instead of blaming the AI.
5. **No robots.txt or User-Agent.** Crawling strangers' sites from a public tool needs both.
6. **Repo hygiene.** `.pyc` and `.DS_Store` files are committed, and `backend/data/` (full page copies) isn't ignored. The design says full copies stay out of public view.
7. **Name drift.** The plan says `normalize_url` and the code says `normalize`. The plan is updated to match the code.

**What's left of the plan holds up:** spec coverage is complete apart from the items above, interfaces line up across tasks, and the five review-focus cases each still have an owning test.

## 3. Market: what exists

The "AI visibility" category raised over $300M between mid-2025 and spring 2026. These are entry prices as reported by third-party comparisons from Oct–Nov 2026, not checked on vendor pages:

| Tool | Entry price | SKU / product level? | What it measures |
|-|-|-|-|
| Otterly | $29/mo | Not stated | Brand mentions across engines |
| LLMrefs | $79/mo | Not stated | Mentions, many prompts |
| Peec AI | $95/mo | **Yes, on every plan** (catalog via Shopify/CSV) | Which SKUs AI recommends, rank, sentiment, sources |
| Scrunch | $250/mo | Enterprise only | Visibility + site audits |
| Nevisible | $450/mo | Not stated | Mentions, citations, AI traffic |
| Profound | Custom (self-serve dropped Sept 2026) | Yes (ChatGPT Shopping) | SKU citations, attribute descriptions |
| AthenaHQ, Goodie, Yotpo, Ranketta | Free to custom | Yes / product-level | Product recommendations; Ranketta also scores product data quality |

**What this changes:** "SKU-level AI visibility" is **no longer a gap**. Peec AI sells it for $95 a month. Pitching this project as "Nevisible, but for SKUs" would point at a crowded, funded space.

## 4. What is still different about this project

Every tool above measures **presence**: was the product named, how high, how often. In the sources checked, none claims to measure **correctness against the buyer's stated constraints**:

- Did the AI pick a part that actually meets "8 in, polyurethane, 600 lb at walking speed"?
- Is the cited passage real, and does it say what the AI claimed?
- Did a series-level maximum get passed off as an exact-SKU rating?
- Was the failure caused by missing site content, by retrieval, or by the model?

They also target **e-commerce/Shopify** catalogs. Spec-driven **B2B industrial** parts, where a wrong part number is a returned order or a failed machine, are the sector that would care most about correctness. Search results show industrial companies already worry about hallucinated part numbers and prices.

**Positioning to use:** *"An open, reproducible audit of whether AI recommends the right industrial part, with every verdict traced to the source passage."* Don't say "first SKU-level tool." Say correctness, evidence and failure diagnosis.

## 5. Marketability against your resources

| Question | Answer |
|-|-|
| **Portfolio piece?** | **Strong**, if it ships the evidence view and the Colson baseline accuracy number. Correctness checking with a separate judge model, reproducible traces and a hand-checked baseline show more engineering judgment than another mention tracker. |
| **Sellable product as planned?** | **No, not yet.** It doesn't query real assistants (ChatGPT, Perplexity), which is what buyers pay these tools for. Free-tier quotas allow only a few audits a day, and there's no catalog import. |
| **Could it become one?** | Possibly, as a niche add-on: correctness and evidence audits for industrial catalogs, sold as a one-off report rather than a dashboard subscription. Testing that means talking to 3–5 people who manage industrial catalogs. That's a separate experiment, not this build. |
| **Fits your time and money?** | Yes, for the portfolio version: about 6 weeks part-time at $0. The biggest schedule risk is Week 4 extraction on table-heavy pages (audit fix 1). |

## 6. Recommendations

1. Do the Task 4 audit fixes next, starting with table rows.
2. Then do Week 0 (limits) and Week 1 (Colson baseline) before any Gemini work.
3. Rewrite the pitch in the README and the site header around **correctness + evidence for industrial parts**, and name Peec/Profound as the presence trackers you complement.
4. Keep live-assistant tracking out of scope. Mention it as "future work" so reviewers see you know the gap.
5. Optional, high value for the portfolio: **one** small manual comparison. Ask real ChatGPT/Perplexity 3 of your Colson questions by hand and score their answers with your scorer. That shows the problem exists in the wild without building live tracking.

*Market data comes from third-party comparison articles found by web search (Mentionova, Ranketta, Surmado, Justin McKelvey, Shortlist, Industry-Lens), not vendors' own pricing pages. Prices change often, so re-check before quoting them publicly.*
