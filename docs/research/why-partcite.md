# Why Partcite exists: what was wrong, with sources

Research brief for a landing-page section. Compiled 2026-12-13. Every external page was opened on 2026-12-13 unless a row says otherwise.
Ratings: **STRONG** = primary source, 2024 or later, method stated. **OK** = primary but vendor-run, narrow sample or no method stated, or a reliable re-quote. **WEAK** = vendor marketing, re-quote only, unclear method, or old.
Tags: **[ext]** external evidence. **[own]** Partcite's own measurement (repo file:line). **[op]** our inference.

## 1. The answer in one paragraph

Business buyers now ask AI assistants before they visit a supplier: Forrester found 89% of B2B buyers had adopted genAI by 2024 and 94% by 2025, and 30% rated it a meaningful interaction at the final commit stage [ext]. Those assistants are often wrong about facts and sources: 45% of answers in the EBU/BBC study had at least one significant issue, and AI search engines got citations wrong on more than 60% of Tow Center queries [ext]. On product questions, a vendor benchmark found a repeatable conflict on 75% of factual or specification questions [ext, vendor]. The assistants can only be as right as what they can read. Most AI fetchers do not run JavaScript, live assistants send a median of one request per question, and manufacturers' specs sit in PDFs and in pages that disagree with each other [ext]. Partcite was built to check this on a real manufacturer's site with quoted evidence. A manufacturer cannot fix what the AI says, but it can fix what its own site says, and until now nobody showed it where.

## 2. The problem in four findings

### Finding 1. Buyers already ask AI before they ask the supplier

| Stat | Exact wording | Source | Rating |
|---|---|---|---|
| 89% (2024) | "In less than two years, 89% of B2B buyers have adopted generative AI (genAI), naming it one of the top sources of self-guided information in every phase of their buying process." | Forrester, *B2B Buyer Adoption Of Generative AI*, data overview, 2024-11-20, based on Buyers' Journey Survey 2024. Abstract only; report paywalled. Sample size not shown. | STRONG (primary abstract; n not visible) |
| 94% (2025) | "the proportion of buyers using AI only grew five percentage points, to 94%" | Forrester blog, John Buten, 2026-01-22. Implied source: Buyers' Journey Survey 2025. | OK (analyst blog; survey attribution implied) |
| 30% vs 17% | "In 2025, 30% of all buyers viewed genAI tools as a meaningful interaction type during the final commit stage ... compared to just 17% who said the same about interacting with product experts." | Forrester press release, 2026 B2B predictions, 2025-10-28 | OK (primary release; survey not named for this stat) |
| 1 in 4; ~2/3 | "Generative AI (GenAI) has overtaken traditional search for a quarter of B2B buyers", "nearly two-thirds using GenAI as much as or more than search when researching vendors" | Responsive, *Inside the Buyer's Mind*, 2025-10-15, 350 B2B buyers. Responsive sells AI software; method not stated. | OK/WEAK (vendor) |
| 28% non-tech | "more than half of tech buyers (56%) report using chatbots as a top source to discover new vendors", 28% in other industries | same Responsive release | WEAK for industrial use (vendor; tech-skewed) |
| 29% | "start research via platforms like ChatGPT more often than Google" | G2 *Buyer Behavior Report 2025*, 2025-05-14, online survey of 1,169 B2B decision-makers, April 2025. G2 is a review platform. Software buyers. | OK (vendor, method given) |
| Counterpoint: 70% | "70% of engineers rarely or never use AI to evaluate vendors"; trust in AI content "4.4 out of 10" | TREW Marketing / GlobalSpec, *2025 State of Marketing to Engineers*, blog 2025-03-04. Sample not shown on the page. | OK (industry-specific; agency research) |

Read: general B2B adoption is near universal, but engineers still check AI against trusted sources (the 2026 TREW/GlobalSpec edition says the same, with no numbers on its public page). That check lands on the manufacturer's own site, so the site has to be right [op].

### Finding 2. AI assistants get facts and sources wrong at high rates

| Stat | Exact wording | Source | Rating |
|---|---|---|---|
| 45% | "45% of all AI answers had at least one significant issue." | EBU and BBC, *News Integrity in AI Assistants*, press release 2025-10-22. More than 3,000 responses from ChatGPT, Copilot, Gemini and Perplexity; 22 public broadcasters, 18 countries. News, not products. | STRONG |
| 31% / 20% | "31% of responses showed serious sourcing problems – missing, misleading, or incorrect attributions." "20% contained major accuracy issues, including hallucinated details and outdated information." | same | STRONG |
| >60% | Chatbots "provided incorrect answers to more than 60 percent of queries" (Perplexity 37%, Grok 3 94%) | Jaźwińska and Chandrasekar, Tow Center / CJR, 2025-03-06. 1,600 queries, 8 AI search tools; task: identify the source of a quoted news excerpt. | STRONG (citation task, news domain) |
| 75% / 86% | "the 75% conflict rate for straightforward factual or specification questions"; "Eighty-six percent of the questions produced a repeatable factual conflict." Conflict = "a checkable disagreement — such as a different price, product model, or specification — that appeared in multiple responses." | Product.ai study, as reported by Business Insider (republished by DNYUZ, 2026-09-25). 220 shopping questions, free and paid ChatGPT, Claude, Gemini, Perplexity, 8,794 responses. Primary page (product.ai/research/ai-shopping-divergence-study) returned 403 to us. | WEAK (vendor; re-quote only; consumer products). Do not say "wrong 86% of the time": a conflict is disagreement across answers, not a checked error. |
| 17.76% | Best models reach "17.76% for GPT-5.2, 15.82% for Gemini-3-Pro" on multi-constraint product discovery | Tou et al., *ShoppingComp*, arXiv 2511.22978, v2 2026-02-08. 145 instances, 558 scenarios by 35 experts. | OK (preprint; consumer shopping) |
| 19% | "19% of buyers using these AI applications feel less confident in their purchasing decisions due to inaccurate or unreliable information provided by genAI." | Forrester release, 2025-10-28 | OK |

Gap: no study measures AI accuracy on **industrial part numbers or specs** specifically. Every number above is news, consumer shopping, or general B2B.

### Finding 3. Manufacturer product data is inconsistent, and that already costs sales

| Stat | Exact wording | Source | Rating |
|---|---|---|---|
| 99% | "99% of business leaders face at least one product information challenge" | Akeneo 2024 B2B Survey (by 3Gem), press release 2024-09-03, 650 leaders in US, UK, FR, DE. Akeneo sells PIM. | OK (vendor; method named) |
| 78% | Decision-makers rate as critically important "technical data sheets (78%)" | same | OK |
| 40% | "40% of organizations still manage product information manually" | same | OK |
| 41% | "41% said outdated documentation had led to delayed or missed sales opportunities" | Canvas GFX with Censuswide, press release 2022-02-22, 500+ manufacturing professionals. Canvas GFX sells documentation software. | OK/WEAK (vendor, 2022) |
| 97% | "97% of respondents said products or projects had been hit by errors or delays as a result of documentation being late, inaccurate or unclear" | same | OK/WEAK |
| $5B | distributors and manufacturers "lose over $5 billion in productivity" | NAED product-data map page (figure from its 2021 summary; method not shown) | WEAK (trade body; old; no method) |
| 5% | "5% of the records matched between the manufacturer and distributor on all fields." | IDEA study via Supply House Times, 2004-02-01; ~74,000 UPC records, 10 manufacturers, 8 distributors (electrical) | WEAK (2004), but the only record-level match rate we found |

Gaps: no study found that measures returns, wrong-part orders or downtime caused by wrong specs in industrial parts. Consumer figures exist (Akeneo 43%, Salsify 71% returns) but we only saw them re-quoted by a vendor blog; not used.

### Finding 4. Manufacturer sites are hard for AI to read

| Stat | Exact wording | Source | Rating |
|---|---|---|---|
| No JS | "none of the major AI crawlers currently render JavaScript"; "ChatGPT and Claude don't execute JavaScript." | Vercel / MERJ, *The rise of the AI crawler*, 2024-12-17. Vercel network + nextjs.org logs. Exceptions: Google (Gemini) and AppleBot render. | STRONG |
| 34.82% / 8.22% | ChatGPT 34.82% of fetches hit 404s; Claude 34.16%; Googlebot "only 8.22%" | same | STRONG |
| Claude docs | "The web fetch tool currently does not support websites dynamically rendered with JavaScript." | Anthropic, Web fetch tool docs, accessed 2026-12-13 | STRONG (vendor doc) |
| Median 1 | Table 2: median requests per question = 1 for ChatGPT-User and Claude-User; "OpenAI's and Anthropic's send one"; xAI a median of six | Chen, Qazi, Canini, Fahmy, *Fetch, Read, Reuse*, arXiv 2611.30546, 2026-11-23. Controlled test pages; runs 2026-09-15 to 11-10. | OK (preprint, recent, clear method) |
| JS-only | "no service reads JavaScript-only content" | same, abstract | OK |
| 0.5 MB | "xAI reads only the first 0.5 MB of a page"; "the rest of a long page never reaches the answer, and the user is not told." | same | OK |

Caution: the same paper says live fetchers **do** read PDFs ("OpenAI answered with all five requested values from HTML, plain-text, JSON, and PDF documents"), but it only tested files up to 2 MB. So the honest claim is "specs in very large or scanned PDFs may never reach the answer", not "AI can't read PDFs". Claude's API caps a request at 128 MB and 600 pages (100 under a 1M context); we found no published fetch limit for ChatGPT or Perplexity.

## 3. Partcite's own evidence [own]

All from the repo. Colson is one site; see caveats.

**Free audit, live run 4 (Colson, 2026-12-12)**, README.md:39-46: answer model `gemini-3.1-flash-lite`, 12 questions, two start pages.
- Correct-and-cited (right SKU, source supports the claims): **3/6** from both start page A and start page B (README.md:43-44).
- Correct clarify / no-match: 6/6 (A), 5/6 (B). Unsupported answers: 0/3 (A), 1/4 (B).
- README.md:48 warns: one snapshot; the same question can get a different answer on another run.

**Catalog extraction (Colson baseline)**, README.md:37 and docs/limits.md:96-97: 12/12 SKUs and 96/99 hand-checked fields (97.0%) after verification; the first prompt got 14/99 (14.1%). Tuned to casters and wheels; one site.

**Paid catalog-accuracy report:** client findings are confidential and are not kept in this repository.

## 4. Stats safe for public landing-page copy

Use these wordings as written (or tighter); keep the source line visible.

1. **"94% of B2B buyers now use AI in their buying process."** Source: Forrester, Jan 2026 (Buyers' Journey Survey 2025). If you want the report-backed figure instead: "89% of B2B buyers had adopted generative AI by 2024 (Forrester, Nov 2024)."
2. **"30% of buyers called genAI a meaningful interaction at the final purchase decision, against 17% for product experts."** Source: Forrester, Oct 2025.
3. **"In a 22-broadcaster study, 45% of AI assistant answers had at least one significant issue, and 31% had serious sourcing problems."** Source: EBU and BBC, Oct 2025. Must say it is news answers, not product answers.
4. **"ChatGPT and Claude's crawlers don't run JavaScript. Specs that load in the browser are invisible to them."** Source: Vercel, Dec 2024; Anthropic docs.
5. **"AI search tools gave wrong citations on more than 60% of test queries."** Source: Tow Center for Digital Journalism, Columbia, Mar 2025. News citations.

Do **not** use on the landing page: "AI shopping assistants are wrong 86% of the time" (misreads a vendor conflict rate), "no crawler can read a 106 MB catalog" (not measured), "$12.9M cost of bad data" (Gartner primary not found), the G2 "17% of shortlists" figure (not on the G2 page we read).

## 5. Sources

| # | Source | Publisher | Date | URL |
|---|---|---|---|---|
| 1 | B2B Buyer Adoption Of Generative AI (abstract) | Forrester | 2024-11-20 | https://www.forrester.com/report/b2b-buyer-adoption-of-generative-ai/RES181769 |
| 2 | B2B Buyers Make Zero-Click Number One (blog, J. Buten) | Forrester | 2026-01-22 | https://www.forrester.com/blogs/b2b_buyers_make_zero_click_buying_number_one/ |
| 3 | 2026 B2B Marketing, Sales and Product Predictions | Forrester | 2025-10-28 | https://www.forrester.com/press-newsroom/forrester-b2b-marketing-sales-product-2026-predictions/ |
| 4 | Inside the Buyer's Mind (release) | Responsive | 2025-10-15 | https://www.responsive.io/news/buyer-intelligence-2025 |
| 5 | Buyer Behavior in 2025 | G2 | 2025-05-14 | https://company.g2.com/news/buyer-behavior-in-2025 |
| 6 | 2025 State of Marketing to Engineers | TREW Marketing / GlobalSpec | 2025-03-04 | https://www.trewmarketing.com/blog/2025-state-of-marketing-to-engineers-research |
| 7 | 2026 State of Marketing to Engineers (coverage) | Elektor | 2026-03-30 | https://www.elektormagazine.com/news/2026-state-of-marketing-to-engineers-where-technical-buyers-turn-for-answers-and-who-they-trust |
| 8 | News Integrity in AI Assistants (release) | EBU / BBC | 2025-10-22 | https://www.ebu.ch/news/2025/10/ai-s-systemic-distortion-of-news-is-consistent-across-languages-and-territories-international-study-by-public-service-broadcaste |
| 9 | We compared eight AI search engines | Tow Center / CJR | 2025-03-06 | https://www.cjr.org/tow_center/we-compared-eight-ai-search-engines-theyre-all-bad-at-citing-news.php |
| 10 | Product.ai shopping study (Business Insider, republished) | DNYUZ | 2026-09-25 | https://dnyuz.com/2026/09/25/ai-cant-take-over-your-holiday-shopping-quite-yet-a-new-study-suggests/ |
| 11 | ShoppingComp | arXiv (Tou et al.) | 2026-02-08 (v2) | https://arxiv.org/abs/2511.22978 |
| 12 | Global 2024 B2B Survey release | Akeneo / 3Gem | 2024-09-03 | https://akeneo.com/wp-content/uploads/2024/09/Global-2024-B2B-Survey-Release.pdf |
| 13 | Manufacturing firms suffering missed sales... | Canvas GFX / Censuswide (PR Newswire) | 2022-02-22 | https://prnewswire.com/news-releases/manufacturing-firms-suffering-missed-sales-and-product-delays-due-to-poor-documentation-workflows-survey-reveals-301486534.html |
| 14 | Journey Map of Product Data | NAED | figures 2021/2023 | https://www.naed.org/journey-map-of-product-data |
| 15 | Data errors run rampant (IDEA study) | Supply House Times | 2004-02-01 | https://supplyht.com/articles/86876-editorial-data-errors-run-rampant |
| 16 | The rise of the AI crawler | Vercel / MERJ | 2024-12-17 | https://vercel.com/blog/the-rise-of-the-ai-crawler |
| 17 | Web fetch tool; PDF support | Anthropic docs | accessed 2026-12-13 | https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool |
| 18 | Fetch, Read, Reuse | arXiv (Chen et al.) | 2026-11-23 | https://arxiv.org/abs/2611.30546 |

Earlier repo notes with more sources: docs/research/manufacturer-report-needs.md, docs/research/ai-crawl-depth.md.

## 6. What we could not verify

- **"A 106 MB catalog no crawler reads"**: we only know it is over Partcite's limit. No study tests AI fetchers on files that large (Chen et al. stop at 2 MB; Claude's API allows requests up to 128 MB). Say "too large for us to read, and likely for AI assistants", or drop it.
- **Industrial-specific AI use**: no survey isolates industrial parts buyers. Magenta Associates' "66% of UK purchasing decision-makers" figure (300 respondents) was only seen in search summaries; FMJ and MediaPost returned 403.
- **Product.ai primary page**: returned 403; numbers come from Business Insider's write-up only.
- **Forrester sample sizes**: paywalled; 94% attribution to the 2025 survey is implied in the blog, not stated.
- **Cost of wrong specs** (returns, wrong-part orders, downtime) in industrial parts: no study found. Gartner's "$12.9M a year" bad-data cost is re-quoted everywhere but we did not find Gartner's own page.
- **inriver "1 in 3"**, **Thomas 2004 "52%"**, **Quality Magazine "60%"**: carried over from manufacturer-report-needs.md, not re-checked here.
