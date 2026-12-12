# Tracking sites, question sets and score history in Upstash Redis

Research note, 2026-12-12. Tags: **[doc]** official page (checked 2026-12-12), **[meas]** measured or counted from this repo, **[op]** opinion.

## Summary

- **Do it in Upstash now, minimal version only.** One more Redis key family fits the free plan for at least a year at the 10/day cap. It adds no new vendor, no new env vars and no SQL layer. [op]
- **Keep summaries forever, full results only briefly.** Permanent per-run data should be a ~1-2 KB summary (score, per-question pass/fail, catalog hash). Full ~35 KB results keep the 7-day TTL, or only the latest run per site is kept. Keeping every full result forever (3,650 × 35 KB ≈ 128 MB/yr) uses half the 250 MB cap in year one. [meas + op]
- **Commands are not the constraint.** Today's pipeline is about 200 commands per audit, so 300 audits a month is about 60K of the 500K monthly allowance. Tracking adds about 6 per audit. [meas]
- **The real free-plan risk is deletion after about 30 days of inactivity** (Upstash takes a backup first). Mitigate with a daily keep-alive and a periodic export. [doc]
- **Redis fits as a log, not as an analytics database.** Trends are computed in app code from a per-site sorted set. If the owner later wants cross-site queries, move history to Neon Postgres. It is free, does not pause and has 1 GB per project. [doc + op]
- **Frozen questions need a catalog hash.** Store the hash with the question set. When the catalog changes, regenerate the questions and start a new trend series, so old and new scores are never compared. [op]

## 1. Upstash free plan (checked 2026-12-12)

| Item | Value | Tag |
|---|---|---|
| Data size | 250 MB (docs/limits.md saw "256 MB" in one table on 12-11) | [doc] |
| Commands | 500K per month; 10,000 commands per second | [doc] |
| Bandwidth | 10 GB per month | [doc] |
| Max request / max record | 10 MB / 100 MB | [doc] |
| Databases | 1 (history shares the audit DB) | [doc] |
| Persistence | Every write goes to memory and to block storage (for example EBS); data survives restarts. The free tier has **no replication**: "except for the free tier, all paid tier databases provide extra redundancy" | [doc] |
| Eviction | Off by default; at the size cap, writes are **rejected** | [doc] |
| Over the command limit | Further commands "return an exception" until the month resets; no forced upgrade | [doc] |
| Inactivity | Free DBs with no requests are "deleted after about 30 days of inactivity": warning email at day 15, another 7 days later, deletion about 8 days after that. A backup is taken first and can be restored to a new DB from the console | [doc] |
| Backups | Scheduled or daily backups exist, but the docs don't say which plans include them; assume none on free | [doc, plan eligibility unverified] |
| Paid | Pay as you go: $0.20 per 100K commands, $0.25 per GB storage, bandwidth free to 200 GB. Fixed 250 MB plan: $10/month | [doc] |

At Partcite's scale, pay as you go would cost under $1/month (about 100K commands, about 0.2 GB). [op]
Note: the Vercel Marketplace listing confirms a "Free" tier and native integration, but it gives no limits. The Upstash pages are the source of record. [doc]

## 2. Is Redis the right tool?

**Pros**
- Already wired in (`backend/audit/store.py` `KVStore` uses REST pipelines). No new dependency, credentials or cold-start cost. [meas]
- Durable on Upstash, unlike classic in-memory Redis. Writes go to disk; idle keys are evicted from memory only, not lost. [doc]
- The data is tiny and append-only, and is read one site at a time. That is a natural key-value shape. [op]
- Sorted sets (ZADD/ZRANGE), hashes and Streams (XADD/XRANGE) are in Upstash's command list. [doc]

**Cons**
- No SQL. "Average score per site per month", "sites whose score dropped" or "all sites" need a full read plus aggregation in Python. That is fine for hundreds of sites and awkward for many thousands. [op]
- No schema or migrations. Record shape drift has to be handled in code (keep a `v` field). [op]
- The free tier has no replication and is deleted after about 30 days idle. The history then becomes the one dataset the project can't regenerate. [doc]
- RedisJSON (JSON.SET) support on Upstash was not confirmed: the page returned 404. It isn't needed, because store.py already stores JSON strings. [unverified]

**Modelling patterns** [op]
- **Sorted set by timestamp**: `ZADD runs:{site} <epoch> <run_id>`. Range by date is cheap, and the trend is ZRANGE plus one MGET. Best fit.
- **Hash per run** (`run:{site}:{run_id}` with score, n_pass, hash): field reads are cheap, but Partcite always reads the whole record, so a JSON string is simpler.
- **Streams**: append-only with time IDs, which looks right. But XRANGE gives nothing a sorted set doesn't here, and trimming or deleting by site is clumsier. Skip.
- **Plain list** (`LPUSH` + `LTRIM`): fine for "last N runs". A sorted set is better because re-runs keyed by date stay idempotent.

**Alternatives (free on Vercel Hobby or the Marketplace)**

| Option | Free limits | Fits better when | Tag |
|---|---|---|---|
| Neon Postgres | 1 GB per project, 100 CU-hours; scales to zero after 5 min; "doesn't pause Free projects for inactivity"; over the limits, compute suspends or writes block, with no deletion | cross-site queries, SQL trends, long-term keeping. **Best migration target** | [doc] |
| Supabase Postgres | 500 MB DB, 2 active projects; **paused after 1 week of inactivity** | you also want auth or a dashboard; the pause rule is worse than Upstash's for a quiet site | [doc] |
| Turso (libSQL) | 5 GB, 500M row reads and 10M row writes per month, 100 DBs; no inactivity rule on the pricing page | SQL with a bigger free quota; new vendor and new driver | [doc] |
| Vercel Blob | Hobby: 1 GB, 10K simple and 2K advanced ops/month; over the limit, access is blocked for 30 days | an append-only JSON archive or export of full results; not for queries | [doc] |
| Edge Config (now "Global Config") | 1 MB store, 100 writes/month on Hobby | no: far too few writes. Only for a static featured-sites list | [doc] |

## 3. Data model in Upstash

| Key | Type | Content | TTL |
|---|---|---|---|
| `audit:{site}:{date}:*` | string | as today (pages, catalog, answers, results) | 7 days (unchanged) |
| `sites` | sorted set | member = site, score = last-run epoch | none |
| `questions:{site}` | string (JSON) | `{v, questions[], catalog_hash, created, n_runs}` | none |
| `runs:{site}` | sorted set | member = `{date}`, score = epoch | none |
| `run:{site}:{date}` | string (JSON) | `{v, score, n_q, per_q:[{id, pass}], catalog_hash, models, prompt_version}` ~1-2 KB | none |
| `last:{site}` | string | full ~35 KB results of the latest run (optional) | none, overwritten |

- The trend chart is `ZRANGE runs:{site} 0 -1`, then `MGET run:{site}:...`: two commands. Filter points to the current `catalog_hash` and `prompt_version`, so the line only joins comparable runs. [op]
- Re-runs read `questions:{site}`. If it is present and the hash matches, skip question generation (this also saves ~12 Gemini calls). [op]
- `site` is already sanitised by `site_of()` (no `:` can reach a key). [meas]

**TTL policy**: crawled pages, catalog, raw answers and the judge replay keep 7 days. Quota keys keep 2 days. The index, question sets and run summaries have no TTL. Full results: either keep only `last:{site}`, or give them a TTL of 90-365 days. [op]

**Storage math** (10 audits/day, all distinct; a worst case) [meas + op]
- Full results forever: 3,650 × 35 KB ≈ **128 MB/yr**, plus about 70 live audits × ~0.3 MB ≈ 21 MB of 7-day data, giving **~150 MB after year 1** and over 250 MB during year 2. Writes then fail.
- Summaries only: 3,650 × 2 KB ≈ **7 MB/yr**, plus questions (say 1,000 sites × 5 KB = 5 MB) and `last:` (1,000 × 35 KB = 35 MB). That is **under 70 MB**, which is fine for years.
- Compressing JSON (zlib + base64) would shrink this further. It isn't needed with the summaries-only plan.

**Command math** (counted from `api/*.py` call sites; assumes 12 questions × 2 starts = 24 answer runs, 8 catalog calls, 10 judge calls, and that each command in a pipeline counts once) [meas]
- snapshot ~7 (including 4 quota commands), catalog ~20, questions ~5, answers 24 × 5 = 120, grade ~50: **about 200 per audit**. Client retries and replays push it to about 300.
- Tracking adds about 6: ZADD sites, SET questions (first run), ZADD runs, SET run, SET last, GET questions.
- 10/day × 31 = 310 audits × ~300 ≈ **93K/month, 19% of 500K**. Trend-chart views cost 2 commands each, so 100K views/month would be the next limit to watch.
- Bandwidth: each answer step GETs ~200 KB of pages, so 24 × 0.2 MB ≈ 5 MB per audit, about 1.5 GB/month of the 10 GB. Fine, and the largest existing cost. [meas]

## 4. Privacy and legal (practical, not legal advice) [op]

- Site URLs of companies are not personal data in themselves. Keeping them indefinitely is low risk, but **publishing** a list of audited sites is different. The `sites` index is internal; show a site's history only to someone who enters that site.
- Never put the IP into history keys. Today it lives only in `quota:ip:{ip}:{date}` with a 2-day TTL; keep it that way. Hashing the IP (with a daily salt) would be an easy further step.
- FAQ text: "We keep the website address you audit, the questions we generated and the scores, so re-runs can be compared. We do not store your IP address beyond 2 days for rate limiting. To have a site's history deleted, email <owner address>." Deletion is `DEL questions:{site} runs:{site} last:{site}` plus the `run:` keys, and `ZREM sites`.
- GDPR/CCPA: a non-commercial portfolio site is probably below CCPA's business thresholds. GDPR applies to EU visitors' IPs, which the 2-day retention for abuse prevention (a legitimate interest) covers. Upstash is a processor; pick a US or EU region knowingly.

## 5. Risks

- **Stale frozen questions**: products are renamed or discontinued, so questions point at parts that no longer exist and scores drop for the wrong reason. Mitigation: store `catalog_hash` (a hash of the sorted SKU IDs from the catalog step). If it differs, regenerate the questions and bump `qset` so the trend starts a new series. Also force a refresh after N runs or 90 days, and give the owner a manual "reset questions" action. [op]
- **Cache poisoning and abuse**: a bad crawl (a site that is down, a captcha page) could freeze a junk question set forever. Write `questions:{site}` only after a successful audit, and never from a refunded (422) run. Keep `site_of()` as the only key source. The global cap of 10/day already bounds write volume. Someone could also audit a competitor's site to seed its history; this is harmless if histories aren't published. [op]
- **Vendor lock-in**: low. Plain GET/SET/ZADD over REST, behind the `Store` class. Any Redis or a Postgres table can replace it. [op]
- **Free-plan deletion**: after about 30 days without requests the DB is deleted (a backup is taken). Mitigation: a daily Vercel cron that runs one `GET`, plus a weekly export (SCAN + GET) to a repo or a Blob JSON file. [doc + op; Hobby cron frequency not re-checked]
- **Size cap with eviction off**: writes fail at 250 MB and audits break. Mitigation: the summaries-only plan, plus an alert or check on `DBSIZE` or the Upstash console usage. [doc + op]
- **Migration path**: `run:` records are flat JSON, so they map one-to-one to a Postgres `runs(site, date, score, catalog_hash, prompt_version, per_q jsonb)` table. A one-off script SCANs `run:*` and inserts the rows. [op]

## 6. Recommendation

Do it in Upstash now, in this order:
1. **v1**: write `run:{site}:{date}` (summary) + `ZADD runs:{site}` + `ZADD sites` at the end of grade. Draw the trend from those. About 20 lines in `store.py` and `api/grade.py`, plus a test against `MemoryStore` (which would need ZADD/ZRANGE support or a list-in-JSON fallback).
2. **v2**: `questions:{site}` with `catalog_hash`, reused on re-runs; regenerate when the hash changes.
3. Add the keep-alive cron and FAQ text before relying on the history.
4. Move history to Neon only when cross-site queries or more than 100 MB of history are needed.

## Sources (all accessed 2026-12-12)

- Upstash pricing: https://upstash.com/pricing/redis
- Upstash FAQ (inactivity, over-limit exception, persistence): https://upstash.com/docs/redis/help/faq
- Upstash durability: https://upstash.com/docs/redis/features/durability
- Upstash eviction: https://upstash.com/docs/redis/features/eviction
- Upstash backups: https://upstash.com/docs/redis/features/backup
- Upstash compatibility and commands: https://upstash.com/docs/redis/overall/rediscompatibility , https://upstash.com/docs/redis/sdks/py/commands/overview
- Vercel Marketplace, Upstash: https://vercel.com/marketplace/upstash
- Vercel Blob pricing (updated 2026-09-23): https://vercel.com/docs/vercel-blob/usage-and-pricing
- Vercel Edge/Global Config limits (updated 2026-07-29): https://vercel.com/docs/edge-config/edge-config-limits
- Neon pricing: https://neon.com/pricing ; Supabase pricing: https://supabase.com/pricing ; Turso pricing: https://turso.tech/pricing
- Repo: `backend/audit/store.py`, `api/{snapshot,catalog,questions,answer,grade}.py`, `docs/limits.md`
