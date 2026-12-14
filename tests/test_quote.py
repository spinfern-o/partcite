import re
from pathlib import Path

import pytest
import requests

from api import quote as QT
from backend.audit.store import MemoryStore, today

# D82: the quote form's endpoint. Resend is never called: requests.post is replaced in every test.
GOOD = {"name": "Ada Buyer", "company": "Acme Casters", "website": "acme.example", "email": "ada@acme.example", "note": "300 pages\r\nand 40 PDFs", "fax": ""}
SAME = {"Origin": "http://localhost"}  # the test client's host is localhost


class Sent:
    def __init__(self, status=200):
        self.calls, self.status = [], status

    def __call__(self, url, **kw):
        self.calls.append({"url": url, **kw})
        r = requests.Response()
        r.status_code, r._content, r.url = self.status, b'{"id": "e1"}', url
        return r


@pytest.fixture
def env(monkeypatch):
    st, sent = MemoryStore(), Sent()
    monkeypatch.setattr(QT, "STORE", st)
    monkeypatch.setattr(QT.requests, "post", sent)
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    return st, sent


def post(form=None, headers=SAME, ip="1.2.3.4", **over):
    return QT.app.test_client().post("/api/quote", data={**(form or GOOD), **over}, headers={**headers, "X-Real-IP": ip})


def stored(st):
    return {k: st.get(k) for k in st.d if k.startswith("quote:req:")}


def test_sends_one_plain_email_to_the_owner_and_stores_the_request(env, monkeypatch):
    st, sent = env
    puts = []
    monkeypatch.setattr(st, "put", lambda k, v, ttl_s=None: puts.append(ttl_s) or MemoryStore.put(st, k, v))
    r = post()
    assert r.status_code == 200 and r.json == {"ok": True}
    [c] = sent.calls
    assert c["url"] == "https://api.resend.com/emails" and c["headers"] == {"Authorization": "Bearer re_test"}
    j = c["json"]
    assert set(j) == {"from", "to", "reply_to", "subject", "text"}  # plain text only: no html, no headers from the visitor
    assert j["from"] == "Partcite <quotes@partcite.dev>" and j["to"] == ["larrywzh@umich.edu"] and j["reply_to"] == "ada@acme.example"
    assert j["subject"] == "Quote request: Acme Casters (acme.example)"
    for s in ("Name: Ada Buyer", "Company: Acme Casters", "Website: acme.example", "Email: ada@acme.example", "300 pages\nand 40 PDFs"):
        assert s in j["text"]
    [(k, rec)] = stored(st).items()
    assert re.fullmatch(r"quote:req:\d{8}T\d{6}Z:[0-9a-f]{8}", k) and k in j["text"] and puts == [90 * 86400]
    assert rec == {"at": rec["at"], "name": "Ada Buyer", "company": "Acme Casters", "website": "acme.example", "site": "acme.example",
                   "email": "ada@acme.example", "note": "300 pages\nand 40 PDFs"}  # no IP address in the stored request


def test_limits_three_a_visitor_and_twenty_a_day(env):
    st, sent = env
    assert [post().status_code for _ in range(4)] == [200, 200, 200, 429]
    assert post().json == {"error": "quote request limit reached, try tomorrow", "scope": "visitor"}
    for i in range(17):
        assert post(ip=f"9.9.9.{i}").status_code == 200
    r = post(ip="8.8.8.8")
    assert r.status_code == 429 and r.json["scope"] == "global"
    assert len(sent.calls) == 20 and len(stored(st)) == 20
    assert st.get(f"quote:global:{today()}") == 21


@pytest.mark.parametrize("headers", [{}, {"Origin": "https://evil.example"}, {"Origin": "null"}])
def test_cross_site_posts_are_refused(env, headers):
    st, sent = env
    r = post(headers=headers)
    assert r.status_code == 403 and r.json == {"error": "cross-site request", "step": "quote"}
    assert sent.calls == [] and st.d == {}


@pytest.mark.parametrize("over", [{"name": ""}, {"company": "  "}, {"website": ""}, {"email": ""}, {"name": "x" * 101}, {"company": "x" * 101},
                                  {"website": "a" * 190 + ".example.com"}, {"email": "a" * 250 + "@b.co"}, {"note": "x" * 1001},
                                  {"email": "ada"}, {"email": "ada@acme"}, {"email": "ada@acme.example\r\nBcc: x@y.example"},
                                  {"email": "Ada <ada@acme.example>"}, {"name": "Ada\nBcc: x@y.example"}, {"company": "Acme\x00"},
                                  {"website": "http://"}, {"note": "ok\x1b[31m"}])
def test_bad_fields_are_400_and_nothing_is_sent_or_counted(env, over):
    st, sent = env
    r = post(**over)
    assert r.status_code == 400 and r.json == {"error": "name, company, website and email required", "step": "quote"}
    assert sent.calls == [] and st.d == {}


def test_a_note_of_1000_characters_after_line_breaks_is_kept(env):
    st, sent = env
    assert post(note="x\r\n" * 333 + "x").status_code == 200  # 1000 characters once CRLF reads as one break


def test_the_honeypot_answers_200_and_does_nothing(env):
    st, sent = env
    r = post(fax="+1 555 0100")
    assert r.status_code == 200 and r.json == {"ok": True}
    assert sent.calls == [] and st.d == {}


def test_closed_without_a_key(env, monkeypatch):
    st, sent = env
    monkeypatch.delenv("RESEND_API_KEY")
    r = post()
    assert r.status_code == 503 and r.json == {"error": "quote requests are unavailable, try later", "step": "quote"}
    assert sent.calls == [] and st.d == {}


@pytest.mark.parametrize("status", [403, 429, 500])
def test_a_resend_failure_is_503_gives_the_count_back_and_stores_nothing(env, monkeypatch, status):
    st, _ = env
    monkeypatch.setattr(QT.requests, "post", Sent(status))  # 403: partcite.dev not verified yet
    r = post()
    assert r.status_code == 503 and r.json == {"error": "quote requests are unavailable, try later", "step": "quote"}
    assert "re_test" not in r.get_data(as_text=True)
    assert stored(st) == {} and st.get(f"quote:ip:1.2.3.4:{today()}") == 0 and st.get(f"quote:global:{today()}") == 0


def test_a_resend_timeout_is_503(env, monkeypatch):
    def boom(*a, **k):
        raise requests.Timeout("slow")
    monkeypatch.setattr(QT.requests, "post", boom)
    assert post().status_code == 503


def test_redis_down_is_503_and_nothing_is_sent(env, monkeypatch):
    st, sent = env

    def down(*a, **k):
        raise requests.ConnectionError("redis down")
    monkeypatch.setattr(st, "incr", down)
    r = post()
    assert r.status_code == 503 and r.json["step"] == "quote" and sent.calls == []


def test_a_failed_store_after_the_email_is_still_200(env, monkeypatch):
    st, sent = env

    def fail(*a, **k):
        raise RuntimeError("store error")
    monkeypatch.setattr(st, "put", fail)
    assert post().status_code == 200 and len(sent.calls) == 1


def test_the_page_shows_the_public_address_and_never_the_owner_inbox():
    front = Path(__file__).resolve().parents[1] / "frontend"
    html = (front / "index.html").read_text()
    assert re.findall(r'href="mailto:([^"?]+)\?', html) == ["inquiries@partcite.dev"]  # D83: the public address, received in Resend
    assert QT.QUOTE_TO == "larrywzh@umich.edu"  # D83: quote emails go to the owner's readable inbox
    assert [f for f in ("index.html", "script.js", "style.css") if QT.QUOTE_TO in (front / f).read_text()] == []  # never on the site


def test_the_legal_pages_show_only_the_public_address():  # D86
    front = Path(__file__).resolve().parents[1] / "frontend"
    for page in ("privacy.html", "terms.html"):
        html = (front / page).read_text()
        assert set(re.findall(r'href="mailto:([^"]+)"', html)) == {"inquiries@partcite.dev"}, page
        assert QT.QUOTE_TO not in html, page
