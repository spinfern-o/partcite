"""Model adapter: one call, never raises, always returns the same dict shape."""
import json
import os
import re

GEMINI_MODEL = "gemini-3.1-flash-lite"  # answers/drafts
GROQ_MODEL = "openai/gpt-oss-120b"  # judge
REQUEST_BUDGET_S = 60  # hard limit for one serverless request
PROVIDER_TIMEOUT_S = 30  # one AI call; store.CALL_BUDGET_S + this must stay under REQUEST_BUDGET_S (tested)


def _make_client(provider):
    from dotenv import load_dotenv

    load_dotenv()  # finds the repo env file; keys never printed
    if provider == "gemini":
        from google import genai
        from google.genai import types

        # timeout is in milliseconds; keeps every request under the 60 s rule
        # one attempt: an SDK retry could exceed the 60 s rule; the browser backs off instead
        return genai.Client(http_options=types.HttpOptions(timeout=PROVIDER_TIMEOUT_S * 1000,
                                                           retry_options=types.HttpRetryOptions(attempts=1)))
    from groq import Groq

    return Groq(timeout=PROVIDER_TIMEOUT_S, max_retries=0)  # reads GROQ_API_KEY


def _call(provider, client, model, prompt):
    if provider == "gemini":
        return client.models.generate_content(model=model, contents=prompt).text
    if provider == "groq":
        r = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}])
        return r.choices[0].message.content
    raise ValueError(f"unknown provider {provider!r}")


def _redact(msg):
    for k, v in os.environ.items():
        if v and re.search(r"GEMINI|GOOGLE|GROQ", k) and k.endswith("KEY"):
            msg = msg.replace(v, "[redacted]")
    return msg


def ask(provider, model, prompt, prompt_version, client=None):
    out = {"raw": None, "parsed": None, "status": "ok", "error": None,
           "model": model, "prompt_version": prompt_version}
    try:
        client = client or _make_client(provider)
        out["raw"] = _call(provider, client, model, prompt)
    except Exception as e:
        out.update(status="api_error", error=_redact(f"{type(e).__name__}: {e}"))
        return out
    try:
        m = re.search(r"```(?:json)?\s*(.*?)```", out["raw"], re.S)
        parsed = json.loads(m.group(1) if m else out["raw"])
        if not isinstance(parsed, dict):
            raise ValueError("not a JSON object")
        out["parsed"] = parsed
    except Exception as e:  # also non-string raw, RecursionError
        out.update(status="parse_error", error=_redact(str(e)))
    return out
