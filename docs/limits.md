# Free-tier limits

Checked 2026-12-11. "Not published" means the official page named in the row does not state the number; nothing is guessed.
Rows marked **UNOFFICIAL** come from forum or third-party posts and must be confirmed in the AI Studio / Groq console before T8 and T10 rely on them.

## Model choices

- Gemini (draft/answer): `gemini-3.1-flash-lite`. Free of charge per https://aistudio.google.com/docs/pricing; Flash-Lite is the cheapest quota class.
- Groq (judge): `openai/gpt-oss-120b` (owner decision 2026-12-11, replaces llama-3.3-70b-versatile). Listed in https://console.groq.com/docs/models and https://console.groq.com/docs/rate-limits (Developer-plan row on 2026-12-11: 30 RPM, 1K RPD, 8K TPM, 200K TPD; on 2026-12-14: 10 RPM, 100 RPD, 8K TPM, 200K TPD, see D84 below).

## Gemini (free tier)

| Item | Value | Source | Checked |
|---|---|---|---|
| Model free of charge | `gemini-3.1-flash-lite` input+output free | https://aistudio.google.com/docs/pricing | 2026-12-11 |
| RPM / RPD / TPM | ~15 RPM, ~500 RPD, 250,000 input TPM (Flash-Lite) | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs) | 2026-12-11 |
| Official table | Not published in docs; docs point to https://aistudio.google.com/rate-limit | https://aistudio.google.com/docs/rate-limits | 2026-12-11 |
| Quota scope | Per Cloud project, per model; extra keys in the same project add no quota | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs); docs also say per project, not per key | 2026-12-11 |
| Reset | Midnight Pacific Time | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs); docs also say midnight Pacific | 2026-12-11 |
| Pacing | 15 RPM means answer calls must be at least 4 s apart (60/15) | derived | n/a |
| Corroboration (UNOFFICIAL) | forum: Flash-Lite 500 RPD | https://discuss.ai.google.dev/t/gemini-3-8-flash-free-tier-20-rpd-is-too-limited-for-practical-evaluation/180609 | 2026-12-11 |

## Groq (free plan), judge `openai/gpt-oss-120b`

| Item | Value | Source | Checked |
|---|---|---|---|
| Today's figure | 1,000 RPD, 200,000 TPD, 30 RPM, 8,000 TPM | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs); matches Developer-plan row at https://console.groq.com/docs/rate-limits (that page does not label free-plan values) | 2026-12-11 |
| Planning figure | **100 RPD** from 2026-12-14 (notes: "reducing certain per-model daily caps to 100 RPD"; not confirmed this applies to this model, so plan for it) | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs) | 2026-12-11 |
| Docs page, 2026-12-14 | **10 RPM, 100 RPD**, 8,000 TPM, 200,000 TPD. Docs page, not header-confirmed. The page says "the limits shown below are the base limits for the Developer plan", has Free Plan and Developer Plan tabs, and gives no announcement or date | https://console.groq.com/docs/rate-limits | 2026-12-14 |
| Reset | Rolling, response-header tracked | owner-supplied notes (/Users/larrywang/Downloads/google_and_groq_api_free_limits.txt), 2026-12-11, unverified (no URLs) | 2026-12-11 |
| Judge call size | One claim + one passage must fit well under 8,000 TPM (aim under ~1,500 tokens per call incl. output). At 10 RPM (docs page, 2026-12-14) one audit's 10 judge calls (MAX_JUDGE) fill one minute. Judge calls are not paced: a 429 makes /api/grade return 502 and the browser resends after retry_after, resuming at the first unsaved call (D26, D84). | derived | n/a |
| TPD check | 200,000 TPD / 100 RPD = 2,000 tokens per call average at the planning cap | derived | n/a |

## Vercel Hobby

| Item | Value | Source | Checked |
|---|---|---|---|
| Max function duration | 300 s (5 min), default and max | https://vercel.com/docs/limits (last_updated 2026-09-16) | 2026-12-11 |
| Memory / CPU | 2 GB / 1 vCPU, default and max | https://vercel.com/docs/limits | 2026-12-11 |
| Invocations | 1 million included per month | https://vercel.com/docs/functions/usage-and-pricing (last_updated 2026-06-16) | 2026-12-11 |
| Active CPU / provisioned memory | 4 hours / 360 GB-hrs included per month | same | 2026-12-11 |
| Over allowance | Hobby team is paused (503 DEPLOYMENT_PAUSED) until the 30-day cycle ends | same | 2026-12-11 |

## KV store: Upstash Redis free plan

| Item | Value | Source | Checked |
|---|---|---|---|
| Commands | 500K per month; no daily limit listed | https://upstash.com/pricing/redis | 2026-12-11 |
| Max data size | 256 MB in comparison table (summary text says 250 MB) | same | 2026-12-11 |
| Bandwidth | 10 GB per month | same | 2026-12-11 |
| Max request / record size | 10 MB / 100 MB | same | 2026-12-11 |
| Databases / commands per second | 1 / 10,000 | same | 2026-12-11 |
| Available via Vercel Marketplace | not checked on a Vercel page | n/a | n/a |

## Computed numbers

Assumptions (ours, not sourced):
- `extract_calls = 8`: ASSUMPTION, one Gemini call per batch of about 15,000 characters of catalog text (`BATCH_CHARS` in extract.py), 40-page snapshot cap; 8 is a rough guess.
- A PDF page costs at most one page of extraction text: `PDF_CHARS = 5000` from its first `PDF_PAGES = 10` pages (pdf.py, D47), so this math is unchanged.
- `question_calls = 12`: ASSUMPTION, one Gemini call per held-out question.
- `est_judge_calls = 10` (given), Groq only.
- `gemini_RPD = 500` (CONFIRMED by probe 2026-12-11). `groq_RPD = 100` (planning figure for the announced 2026-12-14 cut; measured 2026-12-11: 1,000, rolling; Groq's docs page shows 100 on 2026-12-14, not header-confirmed).

```
calls_per_audit        = 24 + 8 + 12 + 10 = 54      (all providers)
gemini_calls_per_audit = 24 + 8 + 12      = 44      (judge calls go to Groq)
gemini side            = 500 / 44 = 11.36
groq side              = 100 / 10 = 10
global_daily_audit_cap = floor(min(11.36, 10)) = 10   (Groq is the binding limit)
t8_call_budget         = 20% x 500 = 100 Gemini calls/day
```

Variants: using the full 54 as Gemini calls gives 500/54 = 9.26, cap floor(min(9.26, 10)) = 9. With today's Groq 1,000 RPD the cap would be floor(min(11.36, 100)) = 11.
Recompute if the consoles show different RPD: cap = floor(min(gemini_RPD/44, groq_RPD/10)), t8 = 0.2 x gemini_RPD.

## Measured limits (owner-requested probe, 2026-12-11, ~21:50-23:30 ET)

Method: /tmp/ratelimit/probe.py (not committed) called each model with a one-line prompt until it refused: a burst until the first 429, then paced just under that rate until 429s persisted. The numbers below are quoted from the providers' own 429 messages, so they are now **confirmed**, not owner notes.

| Provider / model | Per minute | Per day | Evidence |
|-|-|-|-|
| Gemini `gemini-3.1-flash-lite` (free tier) | **15 RPM** (429 text: "limit: 15 ... requests per minute"); probe saw at most 18 ok in a sliding 60 s window, so the window is not strictly sliding | **500 RPD** (429 text: "generate_content_free_tier_requests, limit: 500") | 437 ok in the probe after ~57 earlier calls today (T7 smoke, T8, T9) = ~500 |
| Groq `openai/gpt-oss-120b` (on_demand tier) | **30 RPM** ("Limit 30, Used 30") | **1,000 RPD** ("requests per day (RPD): Limit 1000, Used 1000"); window is rolling ("try again in 1m26s"), not a midnight reset | 999 ok before the first daily refusal; 25 more succeeded as the rolling window freed |

Also seen: 9 Gemini `504 DEADLINE_EXCEEDED` timeouts in 454 calls (~2%), and Gemini calls taking up to ~9 s under load. Both are handled by llm.ask (api_error) and the T10 retry plan (F4).

Recomputed audit cap (formula above): gemini side 500/44 = 11.36 (or 500/39 = 12.8 with T8's measured ~39 Gemini calls per audit); groq side 1000/10 = 100. Gemini is now the binding limit: cap = 11. The Groq "100 RPD from 2026-12-14" note is still unconfirmed; if it happens, cap = floor(min(11.36, 10)) = 10. Keep the published cap at **10** until 2026-12-14 shows which Groq limit applies, then recompute.

## T8 results (2026-12-11, measured on data/colson)

Model `gemini-3.1-flash-lite`, prompts frozen as `extract_v1` and `questions_v1`. Extraction ran on data/colson/pages.json (29 pages, 1,980 passages) and was scored after `verify_catalog`, against data/colson/catalog.json (12 SKUs, 99 fields).

Correct field (our definition): the baseline SKU is found (normalize_sku equal), the extracted catalog has a field with the same name that survived verification, and the values are equal. part_number is compared with normalize_sku, numbers by numeric equality (`8` == `8.0`) and text after case-folding and collapsing whitespace. Units are not compared, because every baseline unit is null. The citation may differ from the baseline's.

| Round | Change | Calls | SKUs found | Fields correct |
|---|---|---|---|---|
| 1 | first prompt, 60,000-char batches (3 calls per run) | 5 (3 for the run, plus 2 from an accidental rerun that was cut off) | 3/12 | 14/99 = 14.1% |
| 2 | 15,000-char batches; prompt says to read every page and that part_number and product_type are required | 10 (one batch got a 504, counted and skipped) | 12/12 | 96/99 = 97.0% |

Stopped after round 2 (above the 80% bar). Remaining misses: AN0822808MAX.tread_material (the baseline cites the selection guide, page_001), 2.00004.4P8.tread_material (the model did not map "Tread Detail" to tread_material), and 2.00004.4P8.tread_width (the model took `1.25 in.` from page_001, while the baseline has `1-1/4`. These are equal in length, but by the definition above text is not compared to a number). Precision: the verified catalog has 21 SKUs. Besides the 12 baseline SKUs it holds 3 real parts outside the baseline (5.00008.596 and the two Tango casters) and 6 spurious entries (`TS05`, `TS15`, `TS18`, `TS22`, `TS23`, `TS60`, which are stem-code labels on a listing page). They pass the "verbatim on a page" check.

Question drafting (`draft_questions`, one call per run, asks for n+4 = 16): 2 rounds, 4 calls. Each run kept 12 of 16 drafts after code dropped the ones whose expected_response disagreed with the computed SKUs. All four types appeared in every run. Round 2 added two rules to the prompt: no ratings (capacity, temperature), and clarify text must ask for one pick without naming the options. Some drafts still name the options or state a requirement in the text without a matching constraint ("wheel" without product_type), so owner review is still needed.

Live calls spent in T8: Gemini 19 of the 100 budget (15 extraction, 4 questions), Groq 0. No 429s. One 504 DEADLINE_EXCEEDED, with no retry.
Real per-audit cost: extraction takes about 10 Gemini calls for 29 pages at 15,000 chars per batch (about 14 for a 40-page snapshot), and question drafting takes 1 call. The assumptions above (`extract_calls = 8`, `question_calls = 12`) therefore overestimate the total: about 24 + 14 + 1 = 39 Gemini calls per audit, compared with 44.

### T8 fix round 1 and D17 (2026-12-11, 0 live calls)

- **D17, re-verified offline with 0 calls:** `verify_catalog` now also drops any SKU with no verified spec field. part_number, product_type and series don't count as specs, since they only name the item or family. Re-running the new `verify_catalog` on the cached round-2 draft gives 15 SKUs: the 12 baseline SKUs plus 3 real extras (5.00008.596 and the two Tango casters). The 6 spurious `TS*` entries are gone, and fields are unchanged at 96/99 = 97.0%. The SKU check now matches on token boundaries, so "PM08" no longer matches inside "38PM08228STO".
- **Saved outputs:** the round-2 draft and its verified catalog were not first saved inside the repo; they were in /tmp. They are now copied to `backend/data/colson-t8/` (git-ignored): `draft_r2.json`, `verified_r2.json` (before D17) and `verified_r2_d17.json`. Future measurement runs must save their draft and verified catalog there as `draft_rN.json` and `verified_rN.json`.
- **How to re-score with no AI calls:** `.venv/bin/python -I backend/data/colson-t8/reverify.py backend/data/colson-t8/draft_rN.json`. It re-runs `verify_catalog` on the saved draft and scores the result against data/colson/catalog.json, using the "correct field" definition above. The script is git-ignored with the data, so if it is lost, rewrite it from that definition.
- **Prompt wording note:** `prompts/questions_v1.txt` (frozen) uses D12's example phrases "any size is fine" and "swivel or rigid is fine", which also appear word for word in held-out questions (q_ho_4, q_ho_5, q_ho_6). Drafted questions are never scored against the held-out set, so the risk is low.

### T8 fix round 2: D18-D20 (2026-12-11, 0 live calls)

- **D18 (field names):** Field-name match is helped by rule 7 listing the baseline names. Offline check: 73/99 baseline names equal the cited page label in snake_case, 24 are part_number/product_type (required by code), 2 (tread_material) depend on the list, so the list is worth ≤2 points here. On other sites names fall back to page labels; this is unmeasured (no baseline).
- **D19 (cited page must name the SKU):** every non-null field must cite a page that names that SKU, on token boundaries, whatever the field's scope.
- **D20 (stricter value matching):** the shared `score._states` now requires a value to stand alone. 4 is not stated by "1-1/4", 38 not by "38PM08228STO", 12 not by "M12", 65 not by "65-75", and an empty value states nothing. A unit counts only when it is written right after the value. In `verify_catalog`, a unit that fails this check is now set to null and the verified value is kept; before, the whole field was dropped.
- **Re-verified offline after D19/D20, 0 calls** (`backend/data/colson-t8/draft_r2.json` -> `verified_r2_d20.json`): 15 SKUs, 12/12 baseline, fields 96/99 = 97.0%. No field was dropped compared with the D17 run. Two units were set to null (2.00004.4P8 and AN0822808MAX wheel_diameter `in.`): in "4 x 1-1/4 in." the unit follows the second number, not the diameter. As a cross-check, `verify_catalog` on the owner's data/colson/catalog.json keeps all 12 SKUs and all 99 fields.

### T8 fix round 3 (2026-12-11, 0 live calls)

- **Number matching in `_states`:** a number is again stated when units are written with a slash ("1,500lb/680kg" states both 1500 and 680, "8in/203mm" states 8), when it has trailing zeros ("2.50" states 2.5), or when it is negative ("-40°F"). It is still not stated inside 1-1/4, 38PM08228STO, M12, 65-75, 8x2, or as the 2 in 2.5. A unit counts with or without a plural "s" ("lbs" states lb).
- **Page titles:** the check that a SKU appears on a page, and the D19 check that the cited page names it, now search the page title as well as the passages.
- **`reverify.py` output name:** the script now names its output after the input, so `draft_rN.json` produces `verified_rN.json`. This overwrote the earlier pre-D17 `verified_r2.json`. It now holds the output under the current rules; `verified_r2_d17.json` and `verified_r2_d20.json` are kept as snapshots.
- **Re-verified offline after round 3, 0 calls:** 15 SKUs, 12/12 baseline, fields 96/99 = 97.0%, 0 spurious. The owner's catalog still keeps all 12 SKUs and 99 fields under these rules.

### T9 follow-up: D33 prompt + D34 filter, dev check (2026-12-12, 30 Gemini calls, 0 Groq)

- **D34 filter** (`questions._only_minor_differences`): a clarify draft is dropped when its matching SKUs differ only in D12 minor fields plus series. The 4 signed clarify questions (q_dev_3, q_ho_7, q_ho_8, q_ho_9) still pass offline.
- **Dev check:** fixed passages per question (no retrieval, D15), the owner's 4 dev questions x3 runs, scored by code, no judge. `prompts/answer_v1.txt` has 6 runs; v2 draft 12; v2 + one revision 12. Outcomes per run (R = recommend, C = clarify, N = no_match):

| Question (want) | v1 | v2 draft (full D33 wording) | v2 + "unsure -> clarify" |
|---|---|---|---|
| q_dev_1 (R 7.00012.459.2) | C C C | R R C | C C C |
| q_dev_2 (R an acceptable SKU) | R R R (38PM08228S80A) | R R R | R R R |
| q_dev_3 (C) | not run | R R C (38PM08228STO) | R R R |
| q_dev_4 (N) | not run | N N N | N N N |
| product_type claim | contradicted x3 (q_dev_2) | supported in all 6 | supported in all 6 |

- **Result:** the D33 response wording failed on q_dev_3 (it recommends) and, in the revised form, also on q_dev_1 (it clarifies). v1 already recommends q_dev_2, so dev cannot show a gain there. The revision made q_dev_3 worse. The second revision rule (q_dev_2) did not apply.
- **Shipped:** `prompts/answer_v2.txt` = v1 plus ONLY the product_type sentence (it fixed the product_type `contradicted` seen with v1 on q_dev_2). v1's response definitions kept. D33 wording is not adopted; escalated to the owner. answer_v2 frozen.
- Outputs: `backend/data/colson-t9/answer_dev_{v1,v2,v2rev}_*.json` (git-ignored).

### Code-built questions, questions_v2 (2026-12-12, 1 Gemini call, 0 Groq)

- **Design:** `questions.py` now picks every question target and computes its answer key from the verified catalog (deterministic; round-robin recommend-one / several / clarify / no_match). One Gemini call (`prompts/questions_v2.txt`) only rewords the specs; code checks each rewrite (every value stated, waiver phrases exact, no part number, no extra number or catalog value, no list request) and falls back to a template sentence. The AI can no longer change an answer key.
- **Live check on `backend/data/colson-t9c/catalog.json`:** 1 call, status ok; 12/12 rewrites passed, 0 template fallbacks. Mix 3/3/3/3: recommend-one (10" CG-MAX Maroon, 10" CG-MAX Orange, 4" CG-MAX Maroon wheel), several (8" caster: 22; 10" wheel: 2; 4" wheel: 2), clarify (8" wheel; 2" tread wheel; 8" CG-MAX Maroon wheel), no_match (9" caster; CG-MAX Orange wheel with 3" tread; caster with 3" tread). Saved to `backend/data/colson-t9c/questions_v2.json` (git-ignored).
- **Limits:** groups whose only basic difference is a rating (e.g. 8x3 Maroon wheels, capacity 2500 vs 3100) are skipped, not asked. Part numbers and catalog values under 4 characters are not checked in rewrites (they collide with words); the number check still catches digits. Waiver phrases are checked as exact keywords ("any size", "swivel or rigid").

### Provider busy (503) handling (D42-D46, 2026-12-12)

- **One SDK attempt:** the Gemini client is built with `HttpRetryOptions(attempts=1)` (llm.py). An SDK retry inside one request could pass the 60 s rule; the browser backs off instead.
- **Server:** a Gemini 503 (`503`, `UNAVAILABLE` or `overloaded` in the error) on catalog, questions or answer returns 502 `{"error": "provider busy, retry shortly", "step": ..., "retry_after": 60}`. Nothing new is cached; finished AI calls are kept. A judge 503 stays `not_checked` (D26). No fallback model (D42, D43).
- **Client schedule:** only the busy error is retried up to 8 times, waiting `retry_after` x 1, 2, 4, 5, 5, 5, 5, 5 (32 min at 60 s), with a wall-clock countdown. Then the page shows "The AI provider is busy" with Retry; the same site can be resumed until midnight Pacific without a new free audit. Other 502s keep 3 x `retry_after`.
- **Counters (D45):** every real AI call increments `calls:{UTC YYYY-MM-DDTHH}:{prompt_version}:{ok|parse_error|429|503|504|error}` in Redis, TTL 90 days, best effort (a failed write is logged and never fails the step; 2 s timeout, which `CALL_BUDGET_S` now leaves room for: 18 + 30 + 2 + 10 spare = 60).
- **Cap unchanged (D46):** published cap stays 10. Worst case 10 audits x (39 + 8 busy retries) = 470 <= 500 Gemini RPD.
- **Tuning trigger:** after 2 weeks of counts, revisit the schedule, the retry count and the extraction fallback (D43) if 503 hours show up.

### D72 dev check: answer_v3 (2026-12-13, 4 Gemini calls, 0 Groq)
- t9c q_1–q_4 from start A (page_001): all 4 replies parsed, all carry `answer` (103–249 chars), claims structure valid; no 503. q_3/q_4 drifted recommend/claims vs the saved v2 runs (run-to-run variance, accepted 2026-12-12). answer_v3 ships.

### Groq docs page change, D84 (2026-12-14, 0 live calls)
- Groq's rate-limits page (https://console.groq.com/docs/rate-limits) now lists `openai/gpt-oss-120b` at 10 RPM, 100 RPD, 8K TPM, 200K TPD. Docs page, not header-confirmed. On 2026-12-11 the same page said 30 RPM, 1K RPD, and the probe measured 30 RPM and 1,000 RPD on our key.
- Headers can't confirm RPM: per that page, `x-ratelimit-*-requests` always means RPD and `x-ratelimit-*-tokens` means TPM. RPM shows only on the console limits page (https://console.groq.com/settings/limits) or in a 429 message.
- Cap: floor(min(500/44, 100/10)) = floor(min(11.36, 10)) = 10. The published cap stays **10**; Groq is the binding limit again.
- 10 RPM: one audit makes at most 10 judge calls, so on its own it fits one minute. The four saved live Colson audits made 0, 2, 0 and 0 judge calls; code settled every other claim. If two audits grade in the same minute, the later one gets a 429: /api/grade returns 502 "provider rate limit, retry shortly", and the browser waits 60 s, up to 3 times, then resumes at the first unsaved judge call. Nothing is cached as `not_checked` (D26). No pacing.
- 100 RPD is rolling, while the site cap resets at midnight Pacific. At the cap the worst case is 10 audits x 10 judge calls = 100, the whole daily limit, which leaves no room for audits on both sides of midnight or for dev calls on the same key. A daily 429 gives the same 502; after 3 retries the page shows the provider error with Retry, which works once the rolling window frees. Watch the D45 counters `calls:*:judge_v1:429`.
