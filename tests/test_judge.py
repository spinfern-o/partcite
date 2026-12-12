from backend.audit.judge import judge_claim

CLAIM = {"field": "max_temperature", "value": 150, "unit": "F", "status": "needs_judge"}


def fake(parsed, status="ok"):
    seen = []

    def ask(provider, model, prompt, version):
        seen.append((provider, model, prompt))
        return {"parsed": parsed, "status": status, "error": None}
    ask.seen = seen
    return ask


def test_verdicts():
    for v in ("supported", "contradicted", "insufficient"):
        assert judge_claim(CLAIM, "range -20 to 180 F", ask=fake({"verdict": v})) == v


def test_prompt_has_only_claim_and_passage():
    a = fake({"verdict": "supported"})
    judge_claim({**CLAIM, "reason": "SECRET-REASON", "passage": {"url": "SECRET-URL"}}, "PASSAGE-TEXT", ask=a)
    provider, model, prompt = a.seen[0]
    assert provider == "groq" and model == "openai/gpt-oss-120b"
    assert "max_temperature" in prompt and "150" in prompt and "PASSAGE-TEXT" in prompt
    assert "SECRET" not in prompt and "needs_judge" not in prompt


def test_unavailable_is_not_checked():
    assert judge_claim(CLAIM, "x", ask=fake(None, "api_error")) == "not_checked"
    assert judge_claim(CLAIM, "x", ask=fake(None, "parse_error")) == "not_checked"
    assert judge_claim(CLAIM, "x", ask=fake({"verdict": "maybe"})) == "not_checked"
