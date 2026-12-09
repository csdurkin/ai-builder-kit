#STRUCTURED.PY
#Purpose: Turn a model's reply into a validated Pydantic object. Models wrap JSON in prose or code fences, add
#   trailing commas or Python literals; parse_json tolerates that, generate() validates and retries once with the
#   validation error, and flag_fields() lists fields a person should check.
#Primary Components: parse_json, generate, flag_fields, schema_prompt
#Authorship: drafted by Claude; reviewed by Connor.

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from .plugin import Context
    from .providers import LLMResult

T = TypeVar("T", bound=BaseModel)


# PARSE JSON
# SOURCE: ADAPTED FROM csdurkin/AIEngineering_PythonAzureOpenAI_DockerK8s_LLMEvalHarness@0f20eeb
#         src/llm_eval/metrics.py, parse_judge_score(), lines 137-144 ("tolerant: ignores any text around the JSON")
# CHANGES: returns the whole object, not one score; strips code fences; repairs trailing commas and
#          Python-style True/False/None before json.loads
def parse_json(text: str) -> dict:
    t = re.sub(r"```(?:json)?", "", text).strip()
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"No JSON object in model reply: {text[:120]!r}")
    body = t[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        repaired = re.sub(r",\s*([}\]])", r"\1", body)                       # trailing commas
        repaired = re.sub(r"\bTrue\b", "true", repaired)
        repaired = re.sub(r"\bFalse\b", "false", repaired)
        repaired = re.sub(r"\bNone\b", "null", repaired)
        return json.loads(repaired)


# SCHEMA PROMPT
# SOURCE: NEW (kit)
def schema_prompt(model: type[BaseModel]) -> str:
    """The instruction appended to a system prompt so the model knows the exact shape to return."""
    return ("Reply with one JSON object only, no prose, matching this JSON Schema:\n"
            + json.dumps(model.model_json_schema(), separators=(",", ":")))


# GENERATE
# SOURCE: NEW (kit). Validation-and-retry loop around Context.complete().
def generate(ctx: "Context", system: str, user: str, model: type[T], retries: int = 1,
             max_tokens: int = 1500) -> tuple[T, "LLMResult"]:
    prompt = f"{system}\n\n{schema_prompt(model)}"
    last_error = ""
    for attempt in range(retries + 1):
        ask = user if not last_error else f"{user}\n\nYour last reply was invalid: {last_error}\nReturn corrected JSON only."
        result = ctx.complete(prompt, ask, max_tokens=max_tokens)
        try:
            return model.model_validate(parse_json(result.text)), result
        except (ValueError, ValidationError) as exc:
            last_error = str(exc)[:400]
    raise ValueError(f"Model reply did not validate after {retries + 1} attempts: {last_error}")


# FLAG FIELDS
# SOURCE: PATTERN FROM csdurkin/WebProgramming_NodeExpressMongo_ApartmentHunter@b043614 (team project)
#         routes/moderator_routes.js, accept route lines 17-34 (items wait for a person to accept or reject)
# CHANGES: a field joins the review list when its confidence is below the threshold
def flag_fields(confidence: dict[str, float], threshold: float) -> list[str]:
    return sorted(name for name, c in confidence.items() if c is None or c < threshold)
