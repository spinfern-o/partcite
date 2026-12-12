"""LLM judge: sees one claim and one passage, nothing else."""
from pathlib import Path

from backend.audit.llm import GROQ_MODEL, ask

PROMPT_VERSION = "judge_v1"
PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.txt").read_text()
VERDICTS = {"supported", "contradicted", "insufficient"}


def judge_claim(claim: dict, passage_text: str, ask=ask) -> str:
    unit = f" {claim['unit']}" if claim.get("unit") else ""
    prompt = (PROMPT.replace("{field}", str(claim.get("field"))).replace("{value}", str(claim.get("value")))
              .replace("{unit}", unit).replace("{passage}", passage_text))
    out = ask("groq", GROQ_MODEL, prompt, PROMPT_VERSION)
    verdict = (out.get("parsed") or {}).get("verdict")
    return verdict if out.get("status") == "ok" and verdict in VERDICTS else "not_checked"
