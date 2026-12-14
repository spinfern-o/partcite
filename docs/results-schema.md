# Results and API contract

Shared by backend and frontend. Field names, statuses and error strings are exact. Fixtures: `frontend/demo/colson.json` (a recorded live audit) and `frontend/demo/seeded-failure.json` (synthetic).

## Conventions

- All endpoints are `POST`, JSON in, JSON out. Every request body includes `site` (string, the website entered) and `date` (`YYYY-MM-DD`). Examples below omit them except the first. The exception is `/api/quote`, the quote form, which takes form fields (below).
- `/api/snapshot` ignores the request's `date`; the server sets it to today in America/Los_Angeles (when the free quotas reset) and returns it as `date` (and the server-derived `site`). Later steps send that `site` and `date`.
- Every metric is `{num, den}`. Starting pages `A` and `B` are scored separately; there is no combined score.
- A value the page does not state is `null`, never inferred.
- `synthetic: true|false` appears on the results object and on every run.
- Default audit: up to 12 questions (fewer when the verified catalog settles fewer, D85), 1 repeat per start page. `runs.A` and `runs.B` may hold 1 or 2 runs.

## Endpoints

### POST /api/snapshot

```json
{"site": "colson.example", "date": "2026-12-11", "website": "https://colson.example/", "start_urls": ["https://colson.example/", "https://colson.example/casters/"]}
```

`start_urls` is optional, 1 to 2 URLs. When given it overrides automatic picking of starting pages. Response 200:

```json
{"date": "2026-12-11", "site": "colson.example", "pages_count": 31, "start_pages": {"A": {"url": "https://colson.example/", "label": "Overview"}, "B": {"url": "https://colson.example/casters/", "label": "Casters guide"}}, "unreachable": [{"url": "https://colson.example/specs.pdf", "reason": "pdf (no text)"}, {"url": "https://colson.example/private", "reason": "robots.txt"}, {"url": "https://colson.example/old", "reason": "403"}], "error": null}
```

`cached` (boolean, not shown above) is `true` when the response is the site's same-day snapshot served from the cache, whose start pages may differ from the `start_urls` sent; `false` for a fresh crawl.

`start_pages` is `{A:{url,label}, B:{url,label}|null}`. When no second starting page is found, `B` is `null`; only A is audited and scored (no B runs, `summary.B` is `null`, `paired` is all zeros).

`unreachable` is `[{url, reason}]`. `reason` is `"pdf (too large)"` (over 2 MB), `"pdf (no text)"` (scanned, no text layer) or `"pdf (unreadable)"` (damaged or encrypted) for a PDF the crawl could not read (D47; readable PDFs are pages), `"robots.txt"` for a robots-disallowed page, or the HTTP status as a string such as `"403"`.

A `start_urls` entry the crawl could not read is dropped and listed in `unreachable`; the rest keep their order, so a readable second entry becomes `A`. If none can be read, starting pages are picked automatically.

### POST /api/catalog

```json
{"skus_count": 9}
```

With no SKUs, HTTP 200:

```json
{"skus_count": 0, "message": "0 SKUs found, not auditable"}
```

`/api/catalog` and `/api/grade` may return HTTP 200 `{"pending": true, "step": "catalog"}` (or `"grade"`) when the work doesn't fit one request. Send the same request again until the response has no `pending`; each request continues where the last one stopped.

### POST /api/questions

```json
{"questions": [{"id": "q1", "text": "I need a swivel caster with an 8 in wheel that holds at least 400 lb."}]}
```

When the verified catalog gives no question to ask (for example every SKU states only a part number, product type or rating), HTTP 200 with no AI call and nothing cached:

```json
{"questions": [], "message": "too few specs found, not auditable"}
```

### POST /api/answer

Request `{question_id, start}` where `start` is `"A"` or `"B"`. Response `{run}`, ungraded: Run fields as below (including `answer_text`), but each claim is the answer model's raw claim (`field`, `value`, `unit`, `page_id`, `passage_id`, `quote`) with no `status`. Clients read only `status` and `error` from it. Only `/api/grade` returns contract claims, and it grades only ungraded runs; a graded run is never graded again.

```json
{"question_id": "q1", "start": "A"}
```

### POST /api/grade

Response `{results}`, the Results object below (shortened here).

`/api/grade` needs every planned answer run (each question × each start page in `start_pages`); otherwise it returns 400 `run answer first` with `missing`.

```json
{"results": {"site": "colson.example", "date": "2026-12-11", "synthetic": false, "questions": []}}
```

### POST /api/quote

The quote form (D82), not an audit step. It takes form fields (`multipart/form-data` or urlencoded), with no `site` or `date`: `name` (1-100 characters), `company` (1-100), `website` (1-200, a web address), `email` (1-254, the HTML email rule with a dot in the domain), `note` (optional, up to 1,000 once CRLF counts as one line break) and `fax` (a honeypot, empty). Only `note` may hold line breaks, and no field may hold other control characters. The `Origin` header must be the page's own host.

| HTTP | Body | When |
|-|-|-|
| 200 | `{"ok": true}` | the request was emailed to the owner and kept 90 days, or the honeypot was filled (nothing sent or kept) |
| 400 | `{"error": "name, company, website and email required", "step": "quote"}` | a field missing, too long or malformed |
| 403 | `{"error": "cross-site request", "step": "quote"}` | no `Origin`, or another site's |
| 429 | `{"error": "quote request limit reached, try tomorrow", "scope": "visitor" or "global"}` | 3 a visitor a day, or 20 a day site-wide |
| 503 | `{"error": "quote requests are unavailable, try later", "step": "quote"}` | no `RESEND_API_KEY`, Resend refused or failed (an unverified domain is a 403 there), or Redis is down; nothing was sent, and a refused send gives the day's count back |

## Errors

| HTTP | Body | When |
|-|-|-|
| 429 | `{"error": "daily free limit reached, try tomorrow", "scope": "visitor" or "global"}` | quota |
| 422 | `{"error": "couldn't read this site"}` | the crawl read no page (403, timeout, JS-only, robots-disallowed, or a mistyped address) |
| 400 | `{"error": "site and date required"}` | `site` or `date` missing or invalid (`/api/snapshot` also returns it when `website` is missing or invalid); `/api/snapshot` returns `{"error": "start_urls must be on the same site as website"}` for an off-site start URL |
| 400 | `{"error": "site, date, question_id and start (A or B) required"}` or `{"error": "unknown question or start page"}` | `/api/answer` is missing a field, or names a question or start page this audit doesn't have |
| 400 | `{"error": "run snapshot first"}`, `{"error": "run catalog first"}`, `{"error": "run snapshot, catalog and questions first"}` or `{"error": "run answer first", "missing": ["<question_id>:<A|B>"]}` | a step called before the step it needs (`run catalog first` also when the catalog has 0 SKUs) |
| 502 | `{"error": "provider rate limit, retry shortly", "step": "<catalog|questions|answer|grade>", "retry_after": 60}` | a provider rate limit; `retry_after` is whole seconds, currently always 60. Finished AI calls of the step are kept; send the same request again after `retry_after` |
| 502 | `{"error": "provider busy, retry shortly", "step": "<catalog|questions|answer>", "retry_after": 60}` | AI provider overloaded (HTTP 503); nothing new is cached, finished AI calls of the step are kept. Send the same request again after `retry_after` (clients may wait longer). A judge 503 in `/api/grade` stays `not_checked` |
| 200 | body with `"message": "0 SKUs found, not auditable"` | no SKUs |
| 200 | body with `"message": "too few specs found, not auditable"` | SKUs found, but no question can be built from their specs |
| 502 | `{"error": "<provider message>", "step": "<snapshot|catalog|questions|answer|grade>"}` | provider failure |
| 502 | `{"error": "provider failed", "step": "catalog", "retry_after": 60}` | a catalog batch failed (timeout, server error or unreadable reply); nothing is cached for the step (finished catalog batches are kept), send the same request again after `retry_after` |

Quota (1 new audit per visitor per day, plus a global daily cap) is counted at `/api/snapshot`. A 422 gives it back, so an unreadable or mistyped site doesn't use up the day. An audit that got past the crawl counts, including one with 0 SKUs or too few specs.

```json
{"error": "daily free limit reached, try tomorrow", "scope": "visitor"}
```

```json
{"error": "couldn't read this site"}
```

```json
{"error": "answer provider unavailable", "step": "answer"}
```

## Results object

Fields: `synthetic`, `site`, `date`, `models{answer, judge}`, `prompt_version`, `start_pages{A{url,label}, B{url,label}|null}`, `summary{A, B}` (`B` is `null` when `start_pages.B` is `null`), `paired{wins, ties, losses}`, `questions[]`.

Each question: `id`, `text`, `expected_response` (`recommend | clarify | no_match`), `acceptable_skus` (list of SKUs, computed by code from the verified catalog, not by the AI; empty for `clarify` and `no_match`), `acceptable_sku_pages` (`[{sku, url}]`, one per `acceptable_skus` entry in the same order, computed by code; `url` is the snapshot page where code verified the part number, `null` when the SKU or page is unknown; `[]` when `acceptable_skus` is empty), `constraints` (`[{field, value, unit, op}]`, computed by code; `op` is `eq | gte | lte`, missing means `eq`; `gte` holds when the SKU's value is at least `value`, compared after unit conversion), `runs{A:[run], B:[run]}`.

### Grading states

Graded results (from `/api/grade`) never contain a `needs_judge` claim. `needs_judge` is an in-progress state before grading. Every claim in a graded result is `supported`, `contradicted`, `insufficient` or `not_checked`. `not_checked` means the judge was unavailable. A judge rate limit is not `not_checked`: `/api/grade` returns 502 and grades nothing.

### Metrics

`summary.A` and `summary.B` each hold four `{num, den}` metrics plus one count:

| Key | num / den |
|-|-|
| `correct_cited` | correct runs / runs for questions with `expected_response` `recommend` (answerable), excluding not-checked runs |
| `correct_clarify_or_nomatch` | runs with `status` `ok` and `response_type` equal to `expected_response` / runs for questions expecting `clarify` or `no_match` (matching) |
| `unsupported` | `ok` recommend runs, excluding not-checked runs, where any claim is not `supported` or there are zero claims; includes `ok` `recommend` runs on questions whose `expected_response` is `clarify` or `no_match` / all `ok` recommend runs, excluding not-checked runs |
| `errors` | runs with `status` other than `ok` / planned runs (all runs) |
| `not_checked_runs` | plain integer: runs with at least one `not_checked` claim |

A run is **correct** (for `recommend` questions) only when all hold: `status` is `ok`, `response_type` is `recommend`, `sku` is in the question's `acceptable_skus`, there is at least one claim, and every claim is `supported`.

A run with any `not_checked` claim is **not-checked**: excluded from both num and den of `correct_cited` and `unsupported`, and counted in `not_checked_runs` so the exclusion is visible. Errored runs stay in `correct_cited`'s den and count as not correct.

`paired` compares A and B per question, from A's side: count the correct runs on A and on B; more on A is a win, equal is a tie, fewer is a loss. For `clarify` and `no_match` questions a run is correct when it matches `expected_response`. Questions where either side has a not-checked run are left out of `paired`, so the three numbers can sum to less than the question count.

```json
{
  "synthetic": true,
  "site": "colson.example",
  "date": "2026-12-11",
  "models": {"answer": "synthetic-answer-model", "judge": "synthetic-judge-model"},
  "prompt_version": "synthetic-v0",
  "start_pages": {"A": {"url": "https://colson.example/", "label": "Overview"}, "B": {"url": "https://colson.example/casters/", "label": "Casters guide"}},
  "summary": {
    "A": {"correct_cited": {"num": 2, "den": 4}, "correct_clarify_or_nomatch": {"num": 2, "den": 2}, "unsupported": {"num": 1, "den": 3}, "errors": {"num": 1, "den": 6}, "not_checked_runs": 0},
    "B": {"correct_cited": {"num": 1, "den": 3}, "correct_clarify_or_nomatch": {"num": 1, "den": 2}, "unsupported": {"num": 2, "den": 3}, "errors": {"num": 1, "den": 6}, "not_checked_runs": 1}
  },
  "paired": {"wins": 2, "ties": 2, "losses": 1},
  "questions": [
    {"id": "q1", "text": "I need a swivel caster with an 8 in wheel that holds at least 400 lb.", "expected_response": "recommend", "acceptable_skus": ["SYN-CST-0820"], "acceptable_sku_pages": [{"sku": "SYN-CST-0820", "url": "https://colson.example/casters/syn-cst-0820"}], "constraints": [{"field": "wheel_diameter", "value": 8, "unit": "in"}, {"field": "load_capacity", "value": 400, "unit": "lb", "op": "gte"}], "runs": {"A": [], "B": []}}
  ]
}
```

## Run

Fields: `synthetic`, `question_id`, `start` (`"A"` or `"B"`), `repeat` (int, 1-based), `status` (`ok | parse_error | api_error`), `error` (string, or `null` when `status` is `ok`), `response_type` (`recommend | clarify | no_match`, `null` when `status` is not `ok`), `sku` (string or `null`), `visited[]` (URLs), `claims[]`, `answer_text` (the answer model's own reply to the buyer: a string of at most 500 characters, stripped, a longer reply cut to its first 499 characters plus `…`; `null` when `status` is not `ok` or the reply has no non-empty `answer` string; present on every run).

Results, runs and same-day caches recorded before `answer_text` and `acceptable_sku_pages` existed lack them; clients treat a missing field as `null` / `[]`.

Claim fields: `field`, `value` (`null` if not stated), `unit` (`null` if none), `status` (`supported | contradicted | insufficient | needs_judge | not_checked`), `checked_by` (`"code"`, `"judge"`, or `null` for `needs_judge` and `not_checked`), `reason`, `passage{id, text, url}`. `passage` is `null` when no passage is cited (for example, a constraint the answer never states).

`field` takes a fixed set of values: `part_number`, `product_type`, plus the field names of the question's `constraints` (for example `wheel_diameter`, `load_capacity`, `max_temperature`). There is no `citation` claim; each claim carries its own `passage`.

Public output holds cited excerpts, links and the answer model's own reply (at most 500 characters), never full pages.

```json
{
  "synthetic": true,
  "question_id": "q1",
  "start": "A",
  "repeat": 1,
  "status": "ok",
  "error": null,
  "response_type": "recommend",
  "sku": "SYN-CST-0820",
  "visited": ["https://colson.example/casters/syn-cst-0820"],
  "claims": [
    {"field": "load_capacity", "value": 450, "unit": "lb", "status": "supported", "checked_by": "code", "reason": "450 lb >= 400 lb", "passage": {"id": "p-001", "text": "SYN-CST-0820 swivel caster, 8 in wheel, 450 lb capacity per caster.", "url": "https://colson.example/casters/syn-cst-0820"}}
  ],
  "answer_text": "I recommend SYN-CST-0820, a swivel caster with an 8 in wheel that holds 450 lb."
}
```

Errored run (`parse_error` or `api_error`):

```json
{"synthetic": true, "question_id": "q3", "start": "A", "repeat": 1, "status": "parse_error", "error": "answer was not valid JSON", "response_type": null, "sku": null, "visited": [], "claims": [], "answer_text": null}
```

In-progress run (inside `/api/grade`, after code checks and before the judge; no endpoint returns it):

```json
{"synthetic": true, "question_id": "q2", "start": "B", "repeat": 1, "status": "ok", "error": null, "response_type": "recommend", "sku": "SYN-CST-0820", "visited": ["https://colson.example/casters/syn-cst-0820"], "claims": [{"field": "max_temperature", "value": 150, "unit": "F", "status": "needs_judge", "checked_by": null, "reason": "code cannot settle; waiting for judge", "passage": {"id": "p-001", "text": "SYN-CST-0820 operating range -20 to 180 F.", "url": "https://colson.example/casters/syn-cst-0820"}}], "answer_text": null}
```

The fixture holds one such run under the top-level `in_progress_example` key (not part of any score).
