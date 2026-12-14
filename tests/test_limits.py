"""Numbers the page shows must match the backend that enforces them; the budget rule must hold."""
import inspect
import json
import re
from pathlib import Path

from api.snapshot import GLOBAL_CAP
from backend.audit import crawl, llm, store
from backend.audit.questions import draft_questions

ROOT = Path(__file__).resolve().parents[1]


def _limits():
    js = (ROOT / "frontend/script.js").read_text()
    body = re.search(r"const LIMITS = (\{.*?\});", js).group(1)
    return json.loads(re.sub(r"(\w+):", r'"\1":', body))


def test_frontend_limits_match_backend():
    L = _limits()
    assert L["questions"] == inspect.signature(draft_questions).parameters["n"].default
    assert L["answerCalls"] == 2 * L["questions"]  # each question from two starting pages
    assert L["dailyGlobal"] == GLOBAL_CAP
    assert L["perVisitor"] == store.PER_IP_DAILY
    assert L["cacheDays"] * 86400 == store.TTL_S
    assert L["ipDays"] * 86400 == store.DAY_S
    assert L["crawlSeconds"] == crawl.CRAWL_SECONDS
    sig = inspect.signature(crawl.snapshot).parameters
    assert (L["pages"], L["hops"]) == (sig["max_pages"].default, sig["max_hops"].default)


def test_html_fallback_text_matches_limits():
    L = _limits()
    html = (ROOT / "frontend/index.html").read_text()
    for key, text in re.findall(r'data-limit="(\w+)">([^<]*)<', html):
        assert text == str(L[key]), key


def test_request_budget():
    assert store.CALL_BUDGET_S + llm.PROVIDER_TIMEOUT_S < llm.REQUEST_BUDGET_S
    assert crawl.CRAWL_SECONDS < llm.REQUEST_BUDGET_S


def test_site_url_single_source():
    html = (ROOT / "frontend/index.html").read_text()
    assert f'<link rel="canonical" href="{crawl.SITE_URL}/">' in html
    assert f'<meta property="og:url" content="{crawl.SITE_URL}/">' in html
    assert crawl.SITE_URL in crawl.USER_AGENT


def test_request_budget_includes_counter_write():  # D45: the last AI call's counter write runs inside the request
    assert store.CALL_BUDGET_S + llm.PROVIDER_TIMEOUT_S + store.COUNTER_TIMEOUT_S < llm.REQUEST_BUDGET_S


def test_pdf_limits_match_backend():
    from backend.audit.pdf import PDF_PAGES
    L = _limits()
    assert L["pdfPages"] == PDF_PAGES and L["pdfMB"] * 1_000_000 == crawl.PAGE_BYTES


def test_sitemap_read_fits_before_first_page():  # D54: robots twice + one shared sitemap deadline still leave one page's worst case
    assert crawl.CRAWL_SECONDS - crawl.PAGE_S >= 2 * crawl.ROBOTS_S + crawl.FETCH_S


def test_legal_pages_match_backend():  # D86: privacy.html and terms.html load no script, so their numbers are the fallback text
    from api.quote import TTL_S as QUOTE_TTL_S
    L = _limits()
    want = {"privacy.html": {"pages", "cacheDays", "ipDays"}, "terms.html": {"pages", "questions", "perVisitor", "dailyGlobal"}}
    for page, keys in want.items():
        spans = re.findall(r'data-limit="(\w+)">([^<]*)<', (ROOT / "frontend" / page).read_text())
        assert {k for k, _ in spans} == keys, page
        assert all(text == str(L[k]) for k, text in spans), page
    assert f"keeps its own copy for {QUOTE_TTL_S // 86400} days, then deletes it" in (ROOT / "frontend/privacy.html").read_text()
