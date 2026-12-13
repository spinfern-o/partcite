from types import SimpleNamespace as NS

from backend.audit.llm import ask


class FakeGemini:
    def __init__(self, text=None, exc=None):
        self.models = NS(generate_content=self._gen)
        self.text, self.exc = text, exc

    def _gen(self, model, contents):
        if self.exc:
            raise self.exc
        return NS(text=self.text)


class FakeGroq:
    def __init__(self, text=None, exc=None):
        self.chat = NS(completions=NS(create=self._create))
        self.text, self.exc = text, exc

    def _create(self, model, messages):
        if self.exc:
            raise self.exc
        return NS(choices=[NS(message=NS(content=self.text))])


def test_gemini_ok_with_fences():
    r = ask("gemini", "m1", "p", "v1", client=FakeGemini('```json\n{"a": 1}\n```'))
    assert r["status"] == "ok" and r["parsed"] == {"a": 1}
    assert r["model"] == "m1" and r["prompt_version"] == "v1" and r["error"] is None


def test_groq_ok():
    r = ask("groq", "m2", "p", "v1", client=FakeGroq('{"ok": true}'))
    assert r["status"] == "ok" and r["parsed"] == {"ok": True}


def test_parse_error_keeps_raw():
    r = ask("groq", "m2", "p", "v1", client=FakeGroq("not json"))
    assert r["status"] == "parse_error" and r["raw"] == "not json" and r["parsed"] is None


def test_api_error_never_raises():
    for p, c in (("gemini", FakeGemini(exc=RuntimeError("boom"))), ("groq", FakeGroq(exc=RuntimeError("boom")))):
        r = ask(p, "m", "p", "v1", client=c)
        assert r["status"] == "api_error" and "boom" in r["error"]


def test_unknown_provider_and_empty_text():
    assert ask("nope", "m", "p", "v1", client=object())["status"] == "api_error"
    assert ask("gemini", "m", "p", "v1", client=FakeGemini(None))["status"] == "parse_error"


def test_fence_inside_prose():
    r = ask("gemini", "m", "p", "v", client=FakeGemini('Sure!\n```json\n{"a": 2}\n```\nHope that helps.'))
    assert r["status"] == "ok" and r["parsed"] == {"a": 2}


def test_non_string_raw_is_parse_error():
    r = ask("gemini", "m", "p", "v", client=FakeGemini(123))
    assert r["status"] == "parse_error" and r["raw"] == 123


def test_key_redacted_from_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "sekrit-123")
    r = ask("groq", "m", "p", "v", client=FakeGroq(exc=RuntimeError("bad key sekrit-123")))
    assert "sekrit-123" not in r["error"] and "[redacted]" in r["error"]


def test_clients_have_timeouts(monkeypatch):
    from backend.audit.llm import _make_client

    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    g = _make_client("groq")
    assert g.timeout == 30 and g.max_retries == 0
    assert _make_client("gemini")._api_client._http_options.timeout == 30000


def test_non_object_json_is_parse_error():
    for raw in ("[1]", "3", "null"):
        r = ask("groq", "m", "p", "v", client=FakeGroq(raw))
        assert r["status"] == "parse_error" and r["error"] == "not a JSON object"
        assert r["parsed"] is None and r["raw"] == raw


def test_gemini_sdk_makes_one_attempt(monkeypatch):  # D44: an SDK retry could exceed the 60 s rule
    from backend.audit.llm import _make_client

    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    assert _make_client("gemini")._api_client._http_options.retry_options.attempts == 1
