import requests
from backend.audit.crawl import snapshot


def fake_ok(url):
    return "<html><head><title>Robotics Casters</title></head></html>"


def fake_403(url):
    response = requests.Response()
    response.status_code = 403
    raise requests.exceptions.HTTPError(response=response)


def fake_timeout(url):
    raise requests.exceptions.Timeout()

def test_403_goes_to_unreachable():
    result = snapshot(["colsongroup.com"], fetch=fake_403)
    assert result["unreachable"][0]["reason"] == 403
    assert result["error"] == "couldn't read this site"


def test_timeout_does_not_crash():
    result = snapshot(["colsongroup.com"], fetch=fake_timeout)
    assert result["unreachable"][0]["reason"] == "timeout or connection error"

def fake_site(url):
    # page n links to n+1, back to the home page, and off-site
    n = 0 if url.endswith("/") else int(url.rsplit("/", 1)[1])
    return f"""<html><body><p>page {n}</p>
    <a href="/{n + 1}">next</a><a href="/#top">home</a>
    <a href="https://other.com/x">away</a></body></html>"""


def test_follows_links_up_to_max_hops(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.audit.crawl.BASE_DIR", tmp_path)
    result = snapshot(["colsongroup.com"], fetch=fake_site)
    urls = [p["url"] for p in result["pages"]]
    assert urls == ["https://colsongroup.com/", "https://colsongroup.com/1",
                    "https://colsongroup.com/2", "https://colsongroup.com/3"]
    assert max(p["hop"] for p in result["pages"]) == 3


def test_never_more_than_max_pages(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.audit.crawl.BASE_DIR", tmp_path)
    result = snapshot(["colsongroup.com"], max_hops=100, fetch=fake_site)
    assert len(result["pages"]) == 40
    assert len({p["url"] for p in result["pages"]}) == 40
