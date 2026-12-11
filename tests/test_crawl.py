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


def test_good_page_is_saved():
    result = snapshot(["colsongroup.com"], fetch=fake_ok)
    assert result["pages"] == [{"url": "https://colsongroup.com", "title": "Robotics Casters"}]
    assert result["error"] is None


def test_403_goes_to_unreachable():
    result = snapshot(["colsongroup.com"], fetch=fake_403)
    assert result["unreachable"][0]["reason"] == 403
    assert result["error"] == "couldn't read this site"


def test_timeout_does_not_crash():
    result = snapshot(["colsongroup.com"], fetch=fake_timeout)
    assert result["unreachable"][0]["reason"] == "timeout or connection error"