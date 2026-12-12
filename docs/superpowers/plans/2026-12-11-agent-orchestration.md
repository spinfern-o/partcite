# Agent and orchestration proposal: SKU Visibility (v2, after critique)

Date: 2026-12-11
Spec: `docs/superpowers/specs/2026-12-08-sku-visibility-design.md` · Audit: `2026-12-11-plan-audit.md` · Task detail: `2026-12-08-sku-visibility.md` (rewritten as `2026-12-11-sku-visibility-agents.md` with these T-numbers before execution starts)

## Principles

1. **One orchestration layer:** `superpowers:subagent-driven-development`. Each task gets a fresh **implementer**, then a fresh **reviewer** who checks the diff against the task's named tests, file list and the spec, before the next task in that lane starts. No Workflow script unless the owner opts in (section 6).
2. **Strong models only where a wrong call is costly and tests can't fully catch it:** the results/API contract, the scorer, extraction prompts and the site's UX. Everything else uses sonnet.
3. **Owner gates agents never pass alone:** filling in the Colson baseline (ground truth), API keys and secrets, approving the contract, and the public deploy.
4. **Lanes run in parallel only when they share no files and their contract is frozen.**

## 0. Before any agent starts (owner)

- [ ] Commit your in-progress `crawl.py` / `test_crawl.py` work so agents start from a clean tree.
- [ ] Delete `api/venv/`; the project uses the root `.venv/`, and a venv inside `api/` would be bundled by Vercel. All test commands use **`.venv/bin/python -m pytest -q`**. There is no bare `python` on this machine.

## 1. Tasks, agents and reasons

| # | Old plan task | Deliverable (files) | Implementer | Reviewer | Why |
|-|-|-|-|-|-|
| **T0** | 0 | `docs/limits.md`: Gemini, Groq and Vercel Hobby limits with source links and dates; the **free key-value store pick** (e.g. Upstash Redis via Vercel Marketplace) with its free limits; daily audit cap; T8 call budget | general-purpose **sonnet**, web search | owner reads | Pure lookup; T8 and T10 depend on these numbers. |
| **T1** | 4 + audit fixes | `backend/audit/crawl.py`, `tests/test_crawl.py`, `api/snapshot.py` (calls the new `save_pages()`), `.gitignore` (pyc, .DS_Store, .pytest_cache, `.env`, `.venv/`, `backend/data/`), untrack committed `.pyc`/`.DS_Store` | general-purpose **sonnet** | general-purpose **sonnet** | Seven small test-pinned changes to existing code. Owns all `.gitignore` edits. |
| **T2** | new | `docs/results-schema.md` (results JSON **and** each endpoint's request/response: `/api/snapshot`, `/catalog`, `/questions`, `/answer`, `/grade`; error codes for quota hit, couldn't read site, 0 SKUs); `frontend/demo/colson.json` (synthetic, labeled) covering every verdict state | general-purpose **sonnet** | general-purpose **opus**, then **owner approves** | Writing it is routine; a wrong contract costs both lanes, so the strong model goes on the review before sign-off. |
| **T3** | 1 | `data/colson/pages.json` scaffolded by an agent from the **post-T1** crawl; empty `catalog.json` and `questions.json` templates with one worked example row | general-purpose **sonnet** | — | Agents only scaffold. **The owner fills in every SKU, field and question** (hard gate). If an LLM drafted it, T8's match rate would measure one LLM agreeing with another. |
| **T4** | 1 (validator) + 3 (units) | `backend/audit/validate.py`, `backend/audit/units.py`, `tests/test_validate.py`, `tests/test_units.py` | general-purpose **sonnet** | general-purpose **sonnet** | Deterministic and test-pinned. The test "real Colson files → no errors" waits for T3. |
| **T5** | 2 + 3 | `backend/audit/score.py`, `data/colson/example_answers.json`, `tests/test_score.py` | general-purpose **opus** | general-purpose **opus** + `ponytail-review` | The product's credibility. Subtle rules (series vs exact rating, quote must exist verbatim) are only partly pinned by tests. |
| **T6** | 5 | `backend/audit/retrieve.py`, `tests/test_retrieve.py` | general-purpose **sonnet** | general-purpose **sonnet** | Small deterministic algorithm. |
| **T7** | 6 | `backend/audit/llm.py`, `tests/test_llm.py` | general-purpose **sonnet** | general-purpose **sonnet** | Thin wrapper; tests use fakes. **Owner gate before it starts:** keys in `.env`. |
| **T8** | 7 | `backend/audit/extract.py`, `backend/audit/questions.py`, `prompts/extract_v1.txt`, `prompts/questions_v1.txt`, tests; match rate recorded in `docs/limits.md` | general-purpose **opus** | general-purpose **opus** | Prompt and extraction judgment, spending real quota. **No-inference rule:** a field the page doesn't state stays `null`; never inferred (tolerances, ratings, certifications). Tested. **Stop rules:** ≤5 tuning rounds; ≤ the call budget in `docs/limits.md`; tune on the 4 dev questions only; **stop and ask the owner if field match is below 80%.** |
| **T9** | 8 | `backend/audit/run.py`, `judge.py`, `summary.py`, `prompts/answer_v1.txt`, `prompts/judge_v1.txt`, tests, **`tests/test_contract.py`** (validates `summarize()` output against `docs/results-schema.md`) | general-purpose **sonnet** | general-purpose **sonnet** | The answer-key leak is pinned by named tests; the reviewer checks they exist and weren't weakened. |
| **T10** | 9 | `backend/audit/store.py`, `tests/test_store.py`, `api/{snapshot,catalog,questions,answer,grade}.py` (Flask, one app per file, keeping the current pattern), `vercel.json`, `requirements.txt` | general-purpose **sonnet** | general-purpose **sonnet**, plus **vercel:deployment-expert** reviewing only `vercel.json` and the function config | TDD Python with quota logic suits general-purpose; the Vercel specialist checks only the Vercel-specific files. Endpoint shapes must match T2. |
| **T11** | 10 (UI) | `frontend/index.html`, `frontend/style.css`, `frontend/script.js`, `frontend/assets/*`: landing page (hero + URL box, how it works, sample report, FAQ, pitch "correctness and evidence for industrial parts") → progress → overview (A) → evidence view (B) → all error states; **own name and styling**, Nevisible-like flow; reads `frontend/demo/colson.json` only | general-purpose **opus** + `design-taste-frontend` skill | general-purpose **sonnet** with browser tools: screenshots at 1280 px and 375 px of every state in the contract | Visual and UX judgment; the reviewer has to see it rendered. Runs in **its own session and worktree** (no shared files). |
| **T11b** | 10 (wiring) | `frontend/script.js` wired to the real endpoints; `frontend/demo/colson.json` regenerated from a **real** cached Colson audit; a labeled `frontend/demo/seeded-failure.json` | general-purpose **sonnet** | general-purpose **sonnet** with browser tools (same screenshot set, live) | Joins the two lanes. Needs T9, T10 and T11 merged. |
| **T12** | 11 | `README.md` (new pitch, how verdicts are decided, baseline match rate, limits, provider-data note, "can't measure live rankings or sales", future work: live-assistant tracking); deploy | general-purpose **sonnet** + **vercel:deployment-expert** for deploy config | **owner (hard gate)**: adds keys in Vercel, approves going public, records the 60-second demo video using the seeded-failure fixture | Agents never type secrets or publish. |
| **T13** | — | none (read-only) | `code-review` skill at **high** on the whole branch, then `superpowers:verification-before-completion` | — | A bug pass, then evidence: full test suite, a live Colson audit, a no-SKU site, a bad URL, and a quota-hit state, each matched to the contract's expected message. |

## 2. Order and lanes

```
T0 ───────────────────────────────────────────────┐ (feeds T8 budget, T10 store)
T1 ──→ T3 (scaffold) ──→ OWNER fills baseline ──┐ │
T2 ──→ OWNER approves contract ─┬──────────────┐│ │
                                │              ││ │
Lane B: T4 → T5 → T6 → T7 → T8 → T9 → T10 ─────┼┼─┼─┐
        (T4 last test, all of T5, T8 wait for baseline)
Lane F:                         └→ T11 ────────┘    ├→ T11b → T12 (owner) → T13
```

- **Wave 1 (3 agents):** T0, T1, T2.
- **Wave 2:** T3 (after T1), T4 (after T1, minus its baseline test).
- **T5 waits for the owner's filled baseline.** If the baseline isn't ready, Lane B does T6 and T7 first, since neither needs it.
- T11 starts once the contract is approved, in its own worktree, alongside Lane B.
- Never more than **3 agents at once.**

## 3. Done criteria the orchestrator checks per task

- `.venv/bin/python -m pytest -q` passes, and the task's named tests exist.
- The diff touches only the task's listed files. The reviewer rejects anything else.
- Signatures match `2026-12-11-sku-visibility-agents.md`. No test was weakened or skipped.
- Extras: T8 records its match rate and calls spent. T10 shows `vercel dev` timings under 60 s per request. T11 and T11b attach screenshots of every contract state. T9 passes `test_contract.py`.
- **Stop and ask the owner** on: a spec conflict; a limit that breaks the design; a test that can't be written as specified; T8 below 80% match or over budget; any secret or deploy step.

## 4. Model budget

- **opus:** T5 (implement and review), T8 (implement and review), T11 (implement), T2 (review).
- **sonnet:** everything else.
- Live AI calls only in T7 (one smoke call per provider), T8 (capped), and T11b/T13 (one real Colson audit each).

## 5. Decisions made here (owner may override)

- Keep **Flask** in `api/*.py`, one app per file, matching the current code.
- Key-value store: whatever T0 finds free and Vercel-compatible. Upstash Redis via the Marketplace is the default guess.
- Seeded-failure demo = the fixture `frontend/demo/seeded-failure.json` plus a video the owner records.

## 6. Optional: Workflow orchestration

A Workflow script could run the waves automatically. It costs more and removes the human checks between tasks, and Lane B is a strict chain, so it gains little. Recommendation: don't use it. Opt in later by saying "use a workflow".
