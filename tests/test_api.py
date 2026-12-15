import json

import pytest

from api import answer as A, catalog as C, grade as G, questions as Q, snapshot as SN
from backend.audit import store as S
from backend.audit.store import MemoryStore, answer_key, key, today

SITE, DATE = "x.test", today()
PAGES = [{"id": "page_001", "url": "https://x.test/", "title": "Home", "hash": "h", "passages": [{"id": "pa", "text": "ABC-100 swivel caster, 8 in wheel."}],
          "links": [{"to_url": "https://x.test/c", "anchor": "casters"}]},
         {"id": "page_002", "url": "https://x.test/c", "title": "Casters", "passages": [{"id": "pb", "text": "ABC-100 load 400 lb."}], "links": []}]
QS = [{"id": f"q_{i}", "text": "8 in caster?", "expected_response": "recommend", "acceptable_skus": ["ABC-100"],
       "constraints": [{"field": "wheel_diameter", "value": 8, "unit": "in", "op": "eq"}]} for i in range(1, 13)]
CAT = {"skus": [{"sku": "ABC-100", "product_type": "caster", "fields": {
    "part_number": {"value": "ABC-100", "unit": None, "page_id": "page_001", "passage_id": "pa"},
    "wheel_diameter": {"value": 8, "unit": "in", "page_id": "page_001", "passage_id": "pa"}}}]}
GOOD = {"response_type": "recommend", "sku": "ABC-100", "claims": [
    {"field": "wheel_diameter", "value": 8, "unit": "in", "page_id": "page_001", "passage_id": "pa", "quote": None}]}


@pytest.fixture
def st(monkeypatch):
    s = MemoryStore()
    for m in (A, C, G, Q, SN):
        monkeypatch.setattr(m, "STORE", s)
    return s


def post(mod, **body):
    rule = next(r.rule for r in mod.app.url_map.iter_rules() if r.rule.startswith("/api"))
    return mod.app.test_client().post(rule, json={"site": SITE, "date": DATE, **body})


def seed(st):
    st.put(key(SITE, DATE, "pages"), PAGES)
    st.put(key(SITE, DATE, "snapshot"), {"start_pages": {"A": {"url": "https://x.test/", "label": "Home"}, "B": None}})
    st.put(key(SITE, DATE, "catalog"), CAT)
    st.put(key(SITE, DATE, "questions"), QS)


def counting(parsed=GOOD, status="ok", error=None):
    def ask(provider, model, prompt, version):
        ask.n += 1
        return {"parsed": parsed, "status": status, "error": error}
    ask.n = 0
    return ask


def test_answer_cached_and_resume(st, monkeypatch):
    seed(st)
    ask = counting()
    monkeypatch.setattr(A, "ask", ask)
    for q in QS[:10]:
        assert post(A, question_id=q["id"], start="A").status_code == 200
    assert ask.n == 10  # interrupted here
    for q in QS:  # retry loop over every step
        r = post(A, question_id=q["id"], start="A")
        assert "status" not in r.json["run"]["claims"][0]  # ungraded (D24)
    assert ask.n == 12  # resumed at answer 11
    post(A, question_id="q_1", start="A")
    assert ask.n == 12


def test_answer_rate_limit_502_not_cached(st, monkeypatch):
    seed(st)
    monkeypatch.setattr(A, "ask", counting(None, "api_error", "429 RESOURCE_EXHAUSTED"))
    r = post(A, question_id="q_1", start="A")
    assert r.status_code == 502 and r.json["step"] == "answer" and r.json["retry_after"] > 0
    assert st.get(answer_key(SITE, DATE, "q_1", "A")) is None
    monkeypatch.setattr(A, "ask", counting(None, "api_error", "ReadTimeout: 503 overloaded"))
    r = post(A, question_id="q_1", start="A")  # any provider failure: retry, never a saved run
    assert r.status_code == 502 and r.json["step"] == "answer" and r.json["retry_after"] > 0
    assert st.get(answer_key(SITE, DATE, "q_1", "A")) is None
    monkeypatch.setattr(A, "ask", counting(None, "parse_error", "not JSON"))
    assert post(A, question_id="q_1", start="A").json["run"]["status"] == "parse_error"  # the model answered badly: a saved run
    assert st.get(answer_key(SITE, DATE, "q_1", "A"))["status"] == "parse_error"


def test_answer_start_page_missing_is_saved_not_retried(st, monkeypatch):
    seed(st)
    st.put(key(SITE, DATE, "snapshot"), {"start_pages": {"A": {"url": "https://x.test/gone", "label": "Gone"}, "B": None}})
    monkeypatch.setattr(A, "ask", lambda *a, **k: pytest.fail("asked"))
    r = post(A, question_id="q_1", start="A")
    assert r.status_code == 200 and r.json["run"]["status"] == "api_error"
    assert st.get(answer_key(SITE, DATE, "q_1", "A"))["status"] == "api_error"


def test_catalog_and_questions_cached(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog")); st.d.pop(key(SITE, DATE, "questions"))
    cat = {"skus": [{"sku": "ABC-100", "product_type": "caster", "fields": {
        "part_number": {"value": "ABC-100", "unit": None, "page_id": "page_001", "passage_id": "pa"},
        "wheel_diameter": {"value": 8, "unit": "in", "page_id": "page_001", "passage_id": "pa"}}}]}
    ask = counting(cat)
    monkeypatch.setattr(C, "ask", ask)
    assert post(C).json == {"skus_count": 1}
    n = ask.n
    assert n > 0 and post(C).json == {"skus_count": 1} and ask.n == n
    qask = counting(None, status="api_error", error="boom")
    monkeypatch.setattr(Q, "ask", qask)
    st.put(key(SITE, DATE, "catalog"), cat)
    r = post(Q)
    assert r.status_code == 502 and r.json["step"] == "questions" and st.get(key(SITE, DATE, "questions")) is None  # a failed call is never cached
    gask = counting({"questions": []})  # questions_v2: code builds the questions; no usable rewrite -> templates
    monkeypatch.setattr(Q, "ask", gask)
    q1 = post(Q).json
    assert len(q1["questions"]) >= 1 and post(Q).json == q1 and gask.n == 1


def test_catalog_zero_and_rate_limit(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    monkeypatch.setattr(C, "ask", counting({"skus": []}))
    assert post(C).json == {"skus_count": 0, "message": "0 SKUs found, not auditable"}
    st2 = MemoryStore(); monkeypatch.setattr(C, "STORE", st2); st2.put(key(SITE, DATE, "pages"), PAGES); st2.put(key(SITE, DATE, "snapshot"), {})
    monkeypatch.setattr(C, "ask", counting(None, "api_error", "rate limit"))
    r = post(C)
    assert r.status_code == 502 and r.json["step"] == "catalog" and st2.get(key(SITE, DATE, "catalog")) is None


def test_grade_needs_all_runs_then_caches(st, monkeypatch):
    seed(st)
    r = post(G)
    assert r.status_code == 400 and r.json["error"] == "run answer first" and len(r.json["missing"]) == 12
    monkeypatch.setattr(A, "ask", counting())
    for q in QS:
        post(A, question_id=q["id"], start="A")
    monkeypatch.setattr(G, "ask", counting())
    r = post(G)
    res = r.json["results"]
    assert r.status_code == 200 and len(res["questions"]) == 12 and res["summary"]["B"] is None
    monkeypatch.setattr(G, "ask", lambda *a, **k: pytest.fail("regraded"))
    assert post(G).json["results"] == res


QUOTED = {**GOOD, "claims": [{**GOOD["claims"][0], "quote": "text not on the page"}]}  # code can't settle: reaches the judge


def judge_setup(st, monkeypatch):
    st.put(key(SITE, DATE, "pages"), PAGES)
    st.put(key(SITE, DATE, "snapshot"), {"start_pages": {"A": {"url": "https://x.test/", "label": "Home"}, "B": None}})
    st.put(key(SITE, DATE, "catalog"), CAT)
    st.put(key(SITE, DATE, "questions"), QS[:2])
    monkeypatch.setattr(A, "ask", counting(QUOTED))
    for q in QS[:2]:
        post(A, question_id=q["id"], start="A")
    monkeypatch.setattr(S, "CALL_BUDGET_S", 0)


def test_grade_judge_rate_limit_is_502_and_resumes(st, monkeypatch):
    judge_setup(st, monkeypatch)
    verdict = {"verdict": "supported"}
    ok = counting(verdict)
    seq = iter(["ok", "429", "ok"])

    def ask(*a):
        if next(seq) == "429":
            ask.n += 1
            return {"status": "api_error", "error": "429 RESOURCE_EXHAUSTED", "parsed": None}
        return ok(*a)
    ask.n = 0
    monkeypatch.setattr(G, "ask", ask)
    assert post(G).json == {"pending": True, "step": "grade"}  # call 1 saved, budget spent
    r = post(G)
    assert r.status_code == 502 and r.json["step"] == "grade" and st.get(key(SITE, DATE, "grade")) is None
    r = post(G)  # call 1 replayed (not repeated), call 2 now ok
    assert r.json == {"results": r.json["results"]} and ok.n == 2
    judged = [c for q in r.json["results"]["questions"] for run in q["runs"]["A"] for c in run["claims"] if c["checked_by"] == "judge"]
    assert len(judged) == 2 and all(c["status"] == "supported" for c in judged)


def test_catalog_batches_resume_across_requests(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    big = [{"id": f"page_{i:03d}", "url": f"https://x.test/{i}", "title": "t", "links": [],
            "passages": [{"id": f"p{i}", "text": "ABC-100 caster " + "x" * 9000}]} for i in range(3)]  # 3 batches
    st.put(key(SITE, DATE, "pages"), big)
    monkeypatch.setattr(S, "CALL_BUDGET_S", 0)
    ask = counting({"skus": []})
    monkeypatch.setattr(C, "ask", ask)
    assert post(C).json == {"pending": True, "step": "catalog"} and post(C).json == {"pending": True, "step": "catalog"}
    assert post(C).json == {"skus_count": 0, "message": "0 SKUs found, not auditable"} and ask.n == 3
    post(C)
    assert ask.n == 3  # cached
    st.d.pop(key(SITE, DATE, "catalog")); st.d.pop(key(SITE, DATE, "catalog:call:2"))
    seq = iter(["429", "ok"])
    monkeypatch.setattr(C, "ask", lambda *a: ask.__setattr__("n", ask.n + 1) or
                        ({"status": "api_error", "error": "429", "parsed": None} if next(seq) == "429" else {"status": "ok", "parsed": {"skus": []}}))
    assert post(C).status_code == 502  # 429 at batch 3, nothing saved for it
    assert post(C).json["skus_count"] == 0 and ask.n == 5  # N + 1 calls in total


def test_unreadable_refunded_zero_sku_not(st, monkeypatch):
    c = SN.app.test_client()
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": [], "unreachable": [], "error": "couldn't read this site"})
    assert snap(c, "https://bad.test/", "7.7.7.7").status_code == 422
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": PAGES, "unreachable": [], "error": None})
    r = snap(c, "https://x.test/", "7.7.7.7")
    assert r.status_code == 200 and r.json["date"] == DATE and r.json["site"] == "x.test"  # refund: same IP, same day, now allowed
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    monkeypatch.setattr(C, "ask", counting({"skus": []}))
    assert post(C).json["skus_count"] == 0
    assert snap(c, "https://other.test/", "7.7.7.7").status_code == 429  # a 0-SKU audit stays counted


def test_given_start_urls_unreadable_fall_back(st, monkeypatch):
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": PAGES, "unreachable": [], "error": None})
    monkeypatch.setattr(SN, "pick_start_pages", lambda w, p: ["https://x.test/"])
    r = snap(SN.app.test_client(), "https://x.test/", "8.8.8.8", start_urls=["https://x.test/missing"])
    assert r.status_code == 200 and r.json["start_pages"]["A"]["url"] == "https://x.test/"


def test_home_unreadable_falls_back_to_first_read_page(st, monkeypatch):
    read = [{**PAGES[1], "links": [{"to_url": "https://x.test/d", "anchor": "Product catalog"}]},
            {"id": "page_003", "url": "https://x.test/d", "title": "Catalog", "passages": [{"id": "pc", "text": "d"}], "links": []}]
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {
        "pages": read, "unreachable": [{"url": "https://x.test/", "reason": 403}], "error": None})
    r = snap(SN.app.test_client(), "https://x.test/", "6.6.6.6")
    assert r.status_code == 200
    assert {s: p["url"] for s, p in r.json["start_pages"].items()} == {"A": "https://x.test/c", "B": "https://x.test/d"}


def test_later_steps_use_body_date_and_need_snapshot(st, monkeypatch):
    seed(st)
    assert A.app.test_client().post("/api/answer", json={"site": SITE, "date": "2020-01-01", "question_id": "q_1", "start": "A"}).json["error"] == "run snapshot first"
    assert post(C, date="bad").status_code == 400 and post(C, date="bad").json == {"error": "site and date required"}


def snap(client, website, ip, **extra):
    return client.post("/api/snapshot", json={"website": website, **extra}, headers={"x-real-ip": ip})


def test_snapshot_cache_quota_and_shape(st, monkeypatch):
    calls = []

    def fake_snapshot(urls, robots=None, max_seconds=None, backup=False, sitemap=None):
        calls.append((urls, max_seconds))
        return {"pages": PAGES, "unreachable": [{"url": "https://x.test/old", "reason": 403}], "error": None}
    monkeypatch.setattr(SN, "snapshot", fake_snapshot)
    monkeypatch.setattr(SN, "pick_start_pages", lambda w, p: ["https://x.test/", "https://x.test/c"])
    c = SN.app.test_client()
    r = snap(c, "https://x.test/", "9.9.9.9")
    assert r.status_code == 200 and r.json["start_pages"]["B"] == {"url": "https://x.test/c", "label": "Casters"}
    assert calls[0][1] == 45
    assert r.json["unreachable"] == [{"url": "https://x.test/old", "reason": "403"}]
    assert any(l["to_url"] == "https://x.test/c" for l in st.get(key(SITE, DATE, "pages"))[0]["links"])  # D15
    assert r.json["cached"] is False and "cached" not in st.get(key(SITE, DATE, "snapshot"))
    assert snap(c, "https://x.test/", "9.9.9.9").json == {**r.json, "cached": True} and len(calls) == 1  # cached, no quota
    r2 = snap(c, "https://y.test/", "9.9.9.9")
    assert (r2.status_code, r2.json) == (429, {"error": "daily free limit reached, try tomorrow", "scope": "visitor"})
    assert snap(c, "https://y.test/", "5.5.5.5").status_code == 200


def test_quota_not_bypassed_by_body_date_or_site(st, monkeypatch):
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": PAGES, "unreachable": [], "error": None})
    c = SN.app.test_client()
    assert snap(c, "https://x.test/", "1.1.1.1", date="2020-01-01", site="spoof1").status_code == 200
    assert st.get(key("x.test", DATE, "snapshot"))  # keyed by server date and host, not body values
    for i, extra in enumerate([{"date": "2020-01-02"}, {"site": "spoof2"}, {"date": "1999-01-01", "site": "spoof3"}]):
        r = snap(c, f"https://z{i}.test/", "1.1.1.1", **extra)
        assert (r.status_code, r.json["scope"]) == (429, "visitor")


def test_snapshot_global_cap_start_urls_unreadable_and_foreign(st, monkeypatch):
    monkeypatch.setattr(SN, "GLOBAL_CAP", 1)
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": PAGES, "unreachable": [], "error": None})
    c = SN.app.test_client()
    r = snap(c, "https://x.test/", "1.1.1.1", start_urls=["https://x.test/c"])
    assert r.json["start_pages"] == {"A": {"url": "https://x.test/c", "label": "Casters"}, "B": None}
    r = snap(c, "https://b.test/", "2.2.2.2")
    assert (r.status_code, r.json["scope"]) == (429, "global")
    monkeypatch.setattr(SN, "GLOBAL_CAP", 10)
    assert snap(c, "https://x.test/", "3.3.3.3", start_urls=["https://evil.test/"]).status_code == 400  # other host
    assert snap(c, "x" * 300, "3.3.3.3").status_code == 400
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": [], "unreachable": [], "error": "couldn't read this site"})
    r = snap(c, "https://c.test/", "4.4.4.4")
    assert (r.status_code, r.json) == (422, {"error": "couldn't read this site"})


def test_catalog_all_batches_failed_not_cached(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    monkeypatch.setattr(C, "ask", counting(None, "parse_error", "bad json"))
    r = post(C)
    assert r.status_code == 502 and r.json["step"] == "catalog" and st.get(key(SITE, DATE, "catalog")) is None


def test_input_validation_and_json_errors(st, monkeypatch):
    seed(st)
    assert post(A, question_id="q:1", start="A").status_code == 400
    assert post(A, question_id="q" * 300, start="A").status_code == 400
    assert A.app.test_client().post("/api/answer", json={"site": SITE, "question_id": "q_1", "start": "A", "pad": "x" * 70000}).json["step"] == "answer"
    st.d.pop(key(SITE, DATE, "pages"))
    assert post(A, question_id="q_1", start="A").status_code == 400  # pages missing: 400, not 500
    monkeypatch.setattr(A, "STORE", None)
    monkeypatch.setenv("VERCEL", "1")
    for k in ("UPSTASH_REDIS_REST_URL", "KV_REST_API_URL"):
        monkeypatch.delenv(k, raising=False)
    r = post(A, question_id="q_1", start="A")
    assert (r.status_code, r.json) == (500, {"error": "server error", "step": "answer"})


def test_crawl_crash_refunds_quota_and_returns_json_500(st, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(SN, "snapshot", boom)
    c = SN.app.test_client()
    r = snap(c, "https://x.test/", "6.6.6.6")
    assert (r.status_code, r.json) == (500, {"error": "server error", "step": "snapshot"})
    monkeypatch.setattr(SN, "snapshot", lambda urls, robots=None, max_seconds=None, backup=False, sitemap=None: {"pages": PAGES, "unreachable": [], "error": None})
    assert snap(c, "https://x.test/", "6.6.6.6").status_code == 200  # refunded


def test_catalog_all_batches_failed_redone_next_request(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    bad = counting(None, "api_error", "504 DEADLINE_EXCEEDED")
    monkeypatch.setattr(C, "ask", bad)
    r = post(C)
    assert r.status_code == 502 and r.json["error"] == "provider failed" and st.get(key(SITE, DATE, "catalog")) is None
    assert post(C).status_code == 502 and bad.n == 2  # the failed call was redone, not replayed
    good = counting({"skus": CAT["skus"]})
    monkeypatch.setattr(C, "ask", good)
    assert post(C).json == {"skus_count": 1} and good.n == 1


def test_catalog_failed_batch_redone_ok_batches_replayed(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    big = [{"id": f"page_{i:03d}", "url": f"https://x.test/{i}", "title": "t", "links": [],
            "passages": [{"id": "pa", "text": "ABC-100 swivel caster, 8 in wheel."}, {"id": f"pf{i}", "text": "x" * 9000}]} for i in range(3)]
    st.put(key(SITE, DATE, "pages"), big)
    replies = iter([{"status": "ok", "parsed": {"skus": []}}, {"status": "api_error", "error": "504", "parsed": None},
                    {"status": "ok", "parsed": {"skus": CAT["skus"]}}, {"status": "ok", "parsed": {"skus": []}}])
    n = [0]
    monkeypatch.setattr(C, "ask", lambda *a: n.__setitem__(0, n[0] + 1) or next(replies))
    r = post(C)
    assert r.status_code == 502 and "pending" not in r.json and n[0] == 2  # batch 3 not tried
    assert st.get(key(SITE, DATE, "catalog")) is None and st.get(key(SITE, DATE, "catalog:call:1")) is None
    assert post(C).json == {"skus_count": 1} and n[0] == 4  # batch 1 replayed


def test_grade_judge_failure_is_final_not_checked(st, monkeypatch):
    judge_setup(st, monkeypatch)
    ask = counting(None, "api_error", "503")
    monkeypatch.setattr(G, "ask", ask)
    assert post(G).json == {"pending": True, "step": "grade"}
    r = post(G)
    judged = [c for q in r.json["results"]["questions"] for run in q["runs"]["A"] for c in run["claims"] if c["status"] == "not_checked"]
    assert len(judged) == 2 and ask.n == 2 and st.get(key(SITE, DATE, "grade"))


def test_home_seed_is_backup_only_when_not_a_start_url(st, monkeypatch):
    seen = []
    def fake(urls, robots=None, max_seconds=None, backup=False, sitemap=None):
        seen.append(backup)
        return {"pages": PAGES, "unreachable": [], "error": None}
    monkeypatch.setattr(SN, "snapshot", fake)
    c = SN.app.test_client()
    snap(c, "https://x.test/", "1.1.1.1", start_urls=["https://x.test/c"])
    snap(c, "https://y.test/", "1.1.1.2", start_urls=["https://y.test/", "https://y.test/c"])
    snap(c, "https://z.test/", "1.1.1.3")
    assert seen == [True, False, False]  # home + [c]; home is the first start page; no start pages


def graded_site(st, monkeypatch):
    seed(st)
    monkeypatch.setattr(A, "ask", counting())
    for q in QS:
        post(A, question_id=q["id"], start="A")
    monkeypatch.setattr(G, "ask", counting())


def test_grade_writes_run_summary_once(st, monkeypatch):
    graded_site(st, monkeypatch)
    assert post(G).status_code == 200
    run = st.get(f"run:{SITE}:{DATE}")
    n = int(DATE.replace("-", ""))
    assert run["catalog_hash"] == S.catalog_hash(CAT) and run["start_pages"] == {"A": "https://x.test/", "B": None}
    assert len(run["questions"]) == 12 and isinstance(run["questions"][0]["A"], bool) and run["questions"][0]["B"] is None
    assert st.zrange(f"runs:{SITE}", 0, -1, withscores=True) == [[DATE, n]] and st.zrange("sites", 0, -1, withscores=True) == [[SITE, n]]
    post(G)  # cached grade: nothing more is written
    assert st.zrange(f"runs:{SITE}") == [DATE] and st.zrange("sites") == [SITE]


def test_grade_error_or_pending_writes_nothing(st, monkeypatch):
    seed(st)
    assert post(G).status_code == 400
    judge_setup(st, monkeypatch)
    monkeypatch.setattr(G, "ask", counting(None, "api_error", "rate limit"))
    post(G)
    assert not [k for k in st.d if k.startswith(("run:", "runs:", "sites"))]


def test_questions_reused_by_catalog_hash(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "questions"))
    ask = counting({"questions": []})
    monkeypatch.setattr(Q, "ask", ask)
    q1 = post(Q).json
    saved = st.get(f"questions:{SITE}")
    assert saved["catalog_hash"] == S.catalog_hash(CAT) and ask.n == 1
    st.d.pop(key(SITE, DATE, "questions"))  # a new day, same catalog
    monkeypatch.setattr(Q, "ask", lambda *a, **k: pytest.fail("redrafted"))
    assert post(Q).json == q1 and st.get(key(SITE, DATE, "questions")) == saved["questions"]
    cat2 = {"skus": [{**CAT["skus"][0], "sku": "ABC-200"}]}  # changed catalog: redraft and overwrite
    st.put(key(SITE, DATE, "catalog"), cat2); st.d.pop(key(SITE, DATE, "questions"))
    ask2 = counting({"questions": []}); monkeypatch.setattr(Q, "ask", ask2)
    post(Q)
    assert ask2.n == 1 and st.get(f"questions:{SITE}")["catalog_hash"] == S.catalog_hash(cat2)


def test_questions_parse_error_serves_and_caches_templates(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "questions"))
    monkeypatch.setattr(Q, "ask", counting(None, "parse_error", "not JSON"))
    r = post(Q)
    assert r.status_code == 200 and len(r.json["questions"]) >= 1
    assert st.get(key(SITE, DATE, "questions")) and st.get(f"questions:{SITE}")["catalog_hash"] == S.catalog_hash(CAT)


def test_keepalive_needs_cron_secret_when_set(monkeypatch):
    from api import keepalive as K
    s = MemoryStore(); monkeypatch.setattr(K, "STORE", s)
    monkeypatch.setenv("CRON_SECRET", "test-secret")
    c = K.app.test_client()
    assert c.get("/api/keepalive").status_code == 401
    assert c.get("/api/keepalive", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert "keepalive" not in s.d
    r = c.get("/api/keepalive", headers={"Authorization": "Bearer test-secret"})
    assert r.status_code == 200 and s.d["keepalive"] == 1


def test_keepalive(monkeypatch):
    from api import keepalive as K
    monkeypatch.delenv("CRON_SECRET", raising=False)
    s = MemoryStore(); monkeypatch.setattr(K, "STORE", s)
    r = K.app.test_client().get("/api/keepalive")
    assert r.status_code == 200 and r.json == {"ok": True} and s.d["keepalive"] == 1


def test_questions_zero_specs_is_200_not_auditable(st, monkeypatch):  # D40
    seed(st); st.d.pop(key(SITE, DATE, "questions"))
    rating_only = {"skus": [{"sku": "ABC-100", "product_type": "caster", "fields": {
        "part_number": {"value": "ABC-100", "unit": None, "page_id": "page_001", "passage_id": "pa"},
        "load_capacity": {"value": 400, "unit": "lb", "page_id": "page_002", "passage_id": "pb"}}}]}
    st.put(key(SITE, DATE, "catalog"), rating_only)
    ask = counting({"questions": []})
    monkeypatch.setattr(Q, "ask", ask)
    r = post(Q)
    assert r.status_code == 200 and r.json == {"questions": [], "message": "too few specs found, not auditable"}
    assert ask.n == 0 and st.get(key(SITE, DATE, "questions")) is None and st.get(f"questions:{SITE}") is None


BUSY_BODY = lambda step: {"error": "provider busy, retry shortly", "step": step, "retry_after": 60}  # noqa: E731


def test_answer_503_is_busy_and_counted(st, monkeypatch):  # D44, D45
    seed(st)
    monkeypatch.setattr(S, "utc_hour", lambda: "2026-12-12T07")
    monkeypatch.setattr(A, "ask", counting(None, "api_error", "ServerError: 503 UNAVAILABLE. The model is overloaded."))
    r = post(A, question_id="q_1", start="A")
    assert (r.status_code, r.json) == (502, BUSY_BODY("answer"))
    assert st.get(answer_key(SITE, DATE, "q_1", "A")) is None
    assert st.get("calls:2026-12-12T07:answer_v3:503") == 1
    monkeypatch.setattr(A, "ask", counting(None, "api_error", "504 DEADLINE_EXCEEDED"))
    r = post(A, question_id="q_1", start="A")
    assert (r.status_code, r.json) == (502, {"error": "provider failed", "step": "answer", "retry_after": 60})
    assert st.get("calls:2026-12-12T07:answer_v3:504") == 1
    monkeypatch.setattr(A, "ask", counting(None, "api_error", "429 RESOURCE_EXHAUSTED"))
    r = post(A, question_id="q_1", start="A")
    assert (r.status_code, r.json) == S.rate_limited("answer")[::-1] and st.get(answer_key(SITE, DATE, "q_1", "A")) is None


def test_catalog_503_busy_then_ok_batches_replayed(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "catalog"))
    big = [{"id": f"page_{i:03d}", "url": f"https://x.test/{i}", "title": "t", "links": [],
            "passages": [{"id": "pa", "text": "ABC-100 swivel caster, 8 in wheel."}, {"id": f"pf{i}", "text": "x" * 9000}]} for i in range(3)]
    st.put(key(SITE, DATE, "pages"), big)
    replies = iter([{"status": "ok", "parsed": {"skus": []}}, {"status": "api_error", "error": "503 UNAVAILABLE", "parsed": None},
                    {"status": "ok", "parsed": {"skus": CAT["skus"]}}, {"status": "ok", "parsed": {"skus": []}}])
    n = [0]
    monkeypatch.setattr(C, "ask", lambda *a: n.__setitem__(0, n[0] + 1) or next(replies))
    r = post(C)
    assert (r.status_code, r.json) == (502, BUSY_BODY("catalog")) and n[0] == 2
    assert st.get(key(SITE, DATE, "catalog")) is None and st.get(key(SITE, DATE, "catalog:call:1")) is None
    assert post(C).json == {"skus_count": 1} and n[0] == 4  # batch 1 replayed


def test_questions_503_is_busy_nothing_cached(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "questions"))
    monkeypatch.setattr(Q, "ask", counting(None, "api_error", "503 UNAVAILABLE"))
    r = post(Q)
    assert (r.status_code, r.json) == (502, BUSY_BODY("questions"))
    assert st.get(key(SITE, DATE, "questions")) is None and st.get(f"questions:{SITE}") is None


def test_grade_calls_are_counted(st, monkeypatch):  # judge 503 stays not_checked (D26); counting only
    judge_setup(st, monkeypatch)
    monkeypatch.setattr(S, "utc_hour", lambda: "2026-12-12T07")
    monkeypatch.setattr(G, "ask", counting(None, "api_error", "503"))
    post(G)
    assert st.get("calls:2026-12-12T07:judge_v1:503") == 1


def test_snapshot_reads_the_sitemap(st, monkeypatch):  # D53, D59
    seen = []
    def fake(urls, robots=None, max_seconds=None, backup=False, sitemap=None):
        seen.append(sitemap)
        return {"pages": PAGES, "unreachable": [], "error": None}
    monkeypatch.setattr(SN, "snapshot", fake)
    snap(SN.app.test_client(), "https://x.test/", "1.1.1.1")
    assert seen == [SN.sitemap_urls]


# D87: a saved question set is reused only while the part numbers the catalog left out are the same
def test_questions_redrafted_when_left_out_part_numbers_change(st, monkeypatch):
    seed(st); st.d.pop(key(SITE, DATE, "questions"))
    ask = counting({"questions": []}); monkeypatch.setattr(Q, "ask", ask)
    post(Q)
    assert ask.n == 1 and st.get(f"questions:{SITE}")["unlisted"] == []
    more = [PAGES[0], {**PAGES[1], "passages": PAGES[1]["passages"] + [{"id": "pc", "text": "ABC-200 caster, 10 in wheel."}]}]
    st.put(key(SITE, DATE, "pages"), more); st.d.pop(key(SITE, DATE, "questions"))  # same catalog, a part it left out
    ask2 = counting({"questions": []}); monkeypatch.setattr(Q, "ask", ask2)
    assert post(Q).status_code == 200
    assert ask2.n == 1 and st.get(f"questions:{SITE}")["unlisted"] == ["ABC-200"]
