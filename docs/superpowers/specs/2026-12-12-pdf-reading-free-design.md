# PDF reading on the free plan — short design (approved 2026-12-12)

## Intent
Many caster and wheel makers put part numbers and spec tables only in PDF spec sheets (darnellrose.com: 23 PDFs, no part numbers in HTML). Today the crawl records them as "pdf (not read yet)" and such sites end as "0 SKUs found, not auditable". Browsing AI assistants sometimes read PDFs, so reading their text makes the audit more faithful.

## Goals / non-goals
- Goal: read text-layer PDF spec sheets found during the crawl, treat them as snapshot pages (catalog, questions, answers, grading, evidence all work unchanged).
- Goal: the Gemini quota math and published cap of 10 audits/day stay unchanged.
- Non-goal: OCR / scanned PDFs; PDFs over 2 MB; full catalogs (paid plan, see docs/research/pdf-sizing-paid.md); sitemap discovery (separate job).
- Anti-goal: one audit eating the day's quota because of a big PDF.

## Approaches (owner picked a)
- (a) Spec sheets only: <= 2 MB, first 10 pages, <= ~5,000 chars kept. Cheap, quota-neutral. **Picked for free plan.**
- (b) Bigger PDFs, keep only pages with part numbers / spec words. **Owner: paid plan**, sizing researched separately.
- (c) Per-audit PDF text budget. Rejected: arbitrary which pages get read.
Library: `pypdf` (BSD). PyMuPDF rejected for now: AGPL-3.0 or paid commercial license (owner, 2026-12-12); revisit for paid plan after research.

## Design (decided)
- In the crawl, a response with Content-Type application/pdf (or a .pdf URL) is read with pypdf when the body is <= PAGE_BYTES (2 MB, existing cap): text of the first 10 PDF pages, kept text capped at ~5,000 chars (about the average HTML page, so a PDF costs about one page of extraction) — name both as constants.
- It becomes a normal snapshot page: same record shape, `url` = the PDF URL, `title` = PDF metadata title or else the file name, `links` = [] (PDFs are not followed), passages = one per non-empty text line, ids `{page_id}_p{n}`, `hop` as found. It counts as one of the 40 pages and within CRAWL_SECONDS.
- Unread PDFs go to `unreachable` with reason `"pdf (too large)"`, `"pdf (no text)"` (scanned / no text layer) or `"pdf (unreadable)"` (parse error, encrypted). These replace `"pdf (not read yet)"` — a contract change in docs/results-schema.md, to be recorded as a decision in the orchestration plan §5.
- Not-auditable views: the PDF note counts unread PDFs by reason instead of "PDFs are not read yet".
- extract_v1 prompt unchanged (D18); verify rules unchanged (D17/D19/D39) — a PDF passage must still name the SKU.
- Dependency: add `pypdf` to requirements.txt (pinned).

## Left to the builder
- Exact char cap value (~5,000) and how to trim (stop at the line that crosses the cap).
- Test fixtures: tiny generated PDFs (text, no-text, oversized, broken) committed under tests/fixtures/.
- Whether parse time needs its own guard inside the page budget (PAGE_S).
- Live check: one real audit of darnellrose.com after deploy (owner gate for deploy).
