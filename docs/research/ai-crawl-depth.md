# How deep do AI crawlers and AI assistants go on a site?

Research for Partcite's retrieval budget (start page + at most 4 more pages, at most 3 link hops). Compiled 2026-12-12.
Labels: **[D]** documented (official docs), **[M]** measured (study or logs), **[O]** opinion or anecdote. Undated vendor docs are marked "accessed 2026-12-12".

## Summary

- **Live assistants mostly don't crawl.** They search, then fetch the few URLs the search returned. A controlled study (Nov 2026) measured a median of **1 request per question** for ChatGPT-User and Claude-User [M]. No vendor publishes a page or hop budget for its consumer assistant. That number is **unknown**.
- **Following links is possible but expensive.** Claude's fetch tool may only open URLs already in the conversation, including links from a fetched page, and every fetch uses up a `max_uses` slot [D]. Browser agents (ChatGPT agent) do click through sites [D], but nobody has measured their depth.
- **No AI fetcher runs your JavaScript**, except Google's (Gemini uses Googlebot rendering) and AppleBot [M][D]. Specs that load client-side are invisible to ChatGPT, Claude and Perplexity.
- **AI index crawlers are less efficient than Googlebot.** About 34% of GPTBot and ClaudeBot fetches hit 404s, against 8% for Googlebot (Vercel, Dec 2024) [M]. No published crawl-depth figures exist for any AI crawler.
- **Classic SEO says depth matters, but there's no hard cutoff.** Google says pages one click from the homepage look more important (2018) [O, Google staff]. Botify recommends a depth of 5 or less (2019) [O]. The "3-click rule" for humans was tested in 2003 and not supported [M].
- **GEO guidance is about how content reads on the page more than how the site is built.** Google says AI Overviews need no special markup or llms.txt; normal indexing and snippet eligibility are enough [D]. Bing says schema helps Copilot's LLMs (2025) [O, Microsoft staff]. Nobody has published a study that links site depth to AI citation.
- **Partcite's ≤4 pages / ≤3 hops budget is defensible, and probably generous.** Present it as a "generous upper bound on what a live assistant will do", not as a measured crawler limit.

## 1. AI assistants that browse live

| Assistant | What it fetches | Follows links? | JS | robots.txt |
|---|---|---|---|---|
| ChatGPT search | Search index built by OAI-SearchBot; ChatGPT-User fetches pages on demand [D] (OpenAI bots, accessed 2026-12-12) | ChatGPT-User median 1 request per question [M] (Chen et al., Nov 2026) | Doesn't read JS-only content [M] (Chen et al.) | ChatGPT-User: "robots.txt rules may not apply" [D]. Measured as not honoring it [M] (Chen et al.) |
| ChatGPT agent | Visual and text browser; "clicking, filtering" [D] (OpenAI, 2025-07-17) | Yes; depth not published | Visual browser renders pages | n/a |
| Claude (web search + web fetch) | Can fetch only URLs from the user, or from earlier search or fetch results; `max_uses` caps fetches per turn, with no default [D] (Anthropic docs, accessed 2026-12-12) | Allowed when the link came from an earlier fetch, so each hop costs one fetch. Claude-User median 1 request per question [M] | "does not support websites dynamically rendered with JavaScript" [D] | Blocked by robots.txt (`url_not_allowed`) [D] |
| Perplexity | PerplexityBot index plus Perplexity-User on demand [D] (Perplexity docs, accessed 2026-12-12) | Unknown | Not rendered [M] (Vercel 2024) | Perplexity-User "generally ignores robots.txt rules" [D]. Cloudflare reported stealth crawling of blocked sites [M] (2025-08-04) |
| Google AI Overviews / AI Mode | Google Search index; "query fan-out" runs many related searches [D] (Google Search Central, accessed 2026-12-12) | Uses the existing index; doesn't browse live | Full rendering via Googlebot [D/M] | Googlebot rules; Google-Extended doesn't affect Search [D] |
| Gemini API URL context | Up to 20 URLs per request; fetches from an index cache, not always live [D] (Vertex AI docs, accessed 2026-12-12) | Only the URLs given | Googlebot index | n/a |
| Copilot | Bing index [O] | Unknown | Unknown | Bingbot rules |

Timeouts: no vendor publishes fetch timeouts for its consumer assistant (**unknown**). Chen et al. found that services read less than the server sent (xAI reads only the first 0.5 MB) and that OpenAI, Anthropic and xAI reuse cached pages for 30 minutes to a day or more [M].

Takeaway: the usual pattern is search, open 1 to a few result URLs, answer. If the search engine returns your hub page and not the product page, the assistant has to spend extra fetches on hops, and the measured median says it usually doesn't.

## 2. AI training and index crawlers

- **OpenAI** [D]: GPTBot (training), OAI-SearchBot (ChatGPT search index) and ChatGPT-User (user-triggered) are controlled separately in robots.txt. Changes take about 24 hours to apply to search. Crawl depth and JS are not documented (OpenAI bots, accessed 2026-12-12).
- **Anthropic** [D]: ClaudeBot (training), Claude-SearchBot (search indexing) and Claude-User (user queries). The doc also covers Crawl-delay (support article 8896518, updated about 2026-02; reported by SERoundtable 2026-02-25).
- **Perplexity** [D]: PerplexityBot indexes for search and is "not used to crawl content for AI foundation models" (accessed 2026-12-12).
- **Google-Extended** [D]: a robots.txt token, not a separate crawler, so crawling uses the normal Google user agents. It controls use in Gemini Apps and Vertex AI grounding and "does not impact a site's inclusion or ranking in Google Search" (Google crawler docs, accessed 2026-12-12; SEJ 2024).
- **Bing / Copilot** [O]: Microsoft's Fabrice Canel said at SMX Munich (March 2025) that schema helps its LLMs, and recommended IndexNow for keeping content fresh.
- **Volume and quality** [M] (Vercel/MERJ, 2024-12-17), from one month on Vercel's network:

| Crawler | Requests | 404 rate | Other finding |
|---|---|---|---|
| Googlebot | 4.5B | 8.22% | Renders JS |
| GPTBot | 569M | 34.82% | 14.36% of fetches are redirects; fetches JS files (11.5%) but doesn't run them |
| Claude | 370M | 34.16% | Fetches JS files (23.8%) but doesn't run them; images are 35% of fetches |
| PerplexityBot | 24.4M | not reported | Doesn't render JS |

- **Purpose mix** [M] (Cloudflare, 2025-08-29): 80% of AI crawling is for training, 18% for search and 2% for user actions. Crawl-to-referral ratios for July 2025: Anthropic about 38,000:1, OpenAI about 1,100:1, Perplexity about 195:1.
- **Depth** [O]: vendor log write-ups (DigitalApplied, 2026-04-26) say GPTBot crawls breadth-first and ClaudeBot depth-first. The sample is small and not peer-reviewed. **No published measurement of AI-crawler click depth or sitemap use was found.**

## 3. Classic SEO: click depth and crawl budget

- **Google, links** [D]: "Every page you care about should have a link from at least one other page on your site." Links must be `<a href>` elements to be reliably extracted (Search Central, accessed 2026-12-12).
- **Google, crawl budget** [D]: crawl budget matters mainly for sites with 1M+ pages, or 10k+ pages that change daily. Smaller sites should keep their sitemap current with `<lastmod>`. The doc says nothing about click depth (accessed 2026-12-12). Most manufacturer catalogs are below these sizes, so for Google, depth is a **priority signal** more than a reason pages go unindexed.
- **Google, Mueller** [O, Google staff]: "What does matter for us a little bit is how easy it is to actually find the content". Something one click from the homepage is "probably pretty relevant" (SEJ, 2018-06-09). He also said in 2021 that you don't need to link every page from the homepage (SERoundtable, 2021).
- **Botify** [O, vendor]: "the deeper the page, the less likely Google will crawl it." It recommends a depth of 5 or less for strategic pages, with the right number varying by site (2019-09-12). The article gives no per-depth figures.
- **The 3-click rule** [M]: Porter's UIE analysis (44 users, 620 tasks, 2003-04) found no link between click count and success or quitting. NN/g calls the rule arbitrary. It is a UX myth and should not be cited as a crawler limit.
- **Does this carry over to AI?** Partly. AI Overviews inherit Google's index directly. Assistants that search and then fetch inherit whichever search index they use, so pages that are buried, rarely crawled or weakly linked are less likely to be the result they open. Live hop budgets are **much tighter** than Googlebot's (see section 1), so the depth penalty should be harsher for AI. That last step is inference, not measurement [O].

## 4. GEO guidance and studies

- **GEO paper** [M] (Aggarwal et al., KDD 2024, arXiv 2311.09735, v3 2024-06-28): content edits such as adding citations, quotations and statistics raised visibility in generative-engine answers by up to 40% on GEO-bench. It is about content, not site structure.
- **Google** [D] (AI features page, accessed 2026-12-12): eligibility means indexed plus snippet-eligible. "Structured data isn't required for generative AI search." No llms.txt or Markdown is needed, and "Google Search ignores" llms.txt (wording added June 2026; SERoundtable 2026-06-16).
- **llms.txt** [D for the spec, O for its value]: proposed by Jeremy Howard on 2024-09-03 as a curated Markdown index of a site's pages. Google rejects it. No major AI vendor has announced support (SEJ, 2025). It is cheap to add, but it has no proven effect.
- **Schema / Product markup** [O]: Microsoft says it helps Copilot (2025-03). Google calls it optional for AI. Server-rendered HTML is still what non-Google fetchers read, so a spec table in the HTML matters more than JSON-LD [M, via the JS findings].
- **Server-side rendering and URL hygiene** [M+O]: Vercel recommends server-rendering main content, metadata and navigation, keeping redirects and sitemaps current, and keeping URLs consistent, to cut the 404s and redirects that waste AI crawl budget (2024-12-17).
- **Thin evidence**: no study links click depth or a flat site structure to AI citation rate. "Flat architecture helps GEO" is a reasonable extension of SEO practice, not a measured result.

## 5. Implications for Partcite

**Is "≤4 extra pages, ≤3 hops" defensible?** Yes, as a **generous** simulation, for these reasons:
- The measured median for ChatGPT-User and Claude-User is 1 fetch per question [M]. A 5-page, 3-hop budget is several times what a typical live assistant spends, so a part that Partcite can't find is very unlikely to be found by a real assistant either.
- Claude's documented behaviour (it follows only URLs seen in earlier results, and each fetch costs one use) matches Partcite's link-following model [D].
- Caveats to state in the report: (a) real assistants usually *start from a search result*, not your chosen start page, so a part can be reached by search despite poor linking; (b) browser agents can go deeper, but nobody has measured how much; (c) Partcite should **not render JS**, to match ChatGPT, Claude and Perplexity fetchers. If the spec only appears after JS runs, report that as its own finding.
- Don't claim the budget mirrors a documented vendor limit. None is published.

**How to word a "not found within budget" finding** (factual, with the path, and a fix):
> **Not reachable within an AI's browsing budget.** Starting from `/robotics`, Partcite followed 5 pages over 3 link hops and did not reach a page stating the 10-inch CG-MAX's bore and stroke. Shortest path found: `/robotics` → `/grippers` → `/grippers/cg-series` → `/cg-max` (a 3rd-hop listing page, where the specs are not yet visible). Live assistants typically open 1 page per question (Chen et al., 2026), so an assistant answering "which gripper for a 10-inch part?" from this hub would probably not see this product.
> **Fix:** link `/cg-max-10` directly from `/robotics` (or from a "grippers by size" table on it), and put the spec table in server-rendered HTML.

Report fields to include: start page, pages visited with hop number, where the trail went cold (no link to the product, link only in JS, 404 or redirect, spec in a PDF or image), and the shortest real path if one exists beyond the budget.

**Fixes a manufacturer can make** (in priority order, all backed by the evidence above):
1. Link each SKU or size variant **from every application hub that it serves**: at most 1–2 clicks, with descriptive anchor text such as "CG-MAX 10-inch gripper" rather than "Learn more".
2. Put spec tables, model numbers and fitment in **server-rendered HTML**, not in JS widgets, PDFs or images.
3. Give each variant its **own URL** instead of hiding variants behind a configurator or `?variant=` state.
4. Keep the XML sitemap with `<lastmod>` current; fix 404s and redirect chains; use IndexNow for Bing/Copilot.
5. Add `Product` schema with `sku`, `mpn` and key specs (helps Bing; optional for Google).
6. Optional: llms.txt listing hubs and SKU pages. It costs little, but there's no evidence it helps.

## Sources

- OpenAI, Overview of OpenAI Crawlers, https://developers.openai.com/api/docs/bots (accessed 2026-12-12)
- OpenAI, Introducing ChatGPT agent, https://openai.com/index/introducing-chatgpt-agent/ (2025-07-17)
- Anthropic, Web fetch tool, https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool (accessed 2026-12-12)
- Anthropic, crawler support article, https://support.claude.com/en/articles/8896518 (updated about 2026-02); SERoundtable, https://www.seroundtable.com/anthropic-updates-its-crawler-docs-40978.html (2026-02-25)
- Perplexity, Perplexity crawlers, https://docs.perplexity.ai/docs/resources/perplexity-crawlers.md (accessed 2026-12-12)
- Google, AI features and your website, https://developers.google.com/search/docs/appearance/ai-features (accessed 2026-12-12)
- Google, Crawl budget, https://developers.google.com/crawling/docs/crawl-budget (accessed 2026-12-12)
- Google, Crawlable links, https://developers.google.com/search/docs/crawling-indexing/links-crawlable (accessed 2026-12-12)
- Google, Common crawlers (Google-Extended), https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers (accessed 2026-12-12); SEJ, https://www.searchenginejournal.com/google-updates-gemini-vertex-ai-user-agent-documentation/545409/ (2024)
- Google Cloud, URL context, https://cloud.google.com/vertex-ai/generative-ai/docs/url-context (accessed 2026-12-12)
- Chen, Qazi, Canini, Fahmy, "Fetch, Read, Reuse: How AI Search Agents Bend the Web's Rules", https://arxiv.org/abs/2611.30546 (2026-11-23)
- Vercel / MERJ, The rise of the AI crawler, https://vercel.com/blog/the-rise-of-the-ai-crawler (2024-12-17)
- Cloudflare, The crawl-to-click gap, https://blog.cloudflare.com/crawlers-click-ai-bots-training/ (2025-08-29)
- Cloudflare, Perplexity stealth crawlers, https://blog.cloudflare.com/perplexity-is-using-stealth-undeclared-crawlers-to-evade-website-no-crawl-directives/ (2025-08-04)
- DigitalApplied, agentic crawler 30-day log study, https://www.digitalapplied.com/blog/agentic-crawler-behavior-30-day-site-log-study (2026-04-26)
- SEJ, Mueller on click depth, https://www.searchenginejournal.com/google-click-depth-matters-more-than-url-structure-for-seo/256779/ (2018-06-09)
- SERoundtable, Don't need to link all pages from home page, https://www.seroundtable.com/google-link-all-pages-home-page-30739.html (2021)
- Botify, Page click depth, https://www.botify.com/blog/page-click-depth-ranking-factor (2019-09-12)
- Porter, Testing the Three-Click Rule, UIE, https://articlesdev.uie.com/?p=17 (2003-04); NN/g, https://www.nngroup.com/articles/3-click-rule/
- Aggarwal et al., GEO: Generative Engine Optimization, KDD 2024, https://arxiv.org/abs/2311.09735 (v3 2024-06-28)
- Howard, llms.txt proposal, https://llmstxt.org/ (2024-09-03)
- SERoundtable, Google: llms.txt won't help or hurt, https://seroundtable.com/google-llms-txt-files-hurt-help-41512.html (2026-06-16)
- SEJ, Google says llms.txt comparable to keywords meta tag, https://www.searchenginejournal.com/google-says-llms-txt-comparable-to-keywords-meta-tag/544804/ (2025)
- Search Engine Land, Microsoft Bing Copilot use schema for its LLMs, https://searchengineland.com/microsoft-bing-copilot-use-schema-for-its-llms-453455 (2025-03)
