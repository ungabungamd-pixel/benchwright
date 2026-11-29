"""S0 intake (HARNESS_DESIGN §3.3.8): owner request -> DesignBrief via response_format json_schema
(DesignBrief.model_json_schema()). At most 3 open questions, only when an unknown has no default.

The reply is parsed as JSON (think blocks and code fences stripped) and validated against DesignBrief; on a parse
or schema error the model gets the error once more (2 retries), then IntakeFailed. Budget (§3.3.9): 1 call + <= 3
questions - the retries exist because response_format support on Ollama's OpenAI endpoint is UNVERIFIED."""
from __future__ import annotations

import json
import re

from pydantic import ValidationError

from forge_interfaces.cad import DesignBrief
from forge_interfaces.llm import LLMClient

from cadforge.loop.prompts import intake_system
from cadforge.loop.turns import TurnPolicy, llm_turn, strip_think


class IntakeFailed(RuntimeError):
    pass


def response_format() -> dict:
    return {"type": "json_schema", "json_schema": {"name": "DesignBrief", "schema": DesignBrief.model_json_schema()}}


def _json_obj(text: str):
    t = strip_think(text)
    m = re.search(r"```(?:json)?\s*\n(.*?)```", t, re.S)
    if m:
        t = m.group(1)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object in the reply")
    return json.loads(t[i:j + 1])


def run_intake(request: str, llm: LLMClient, model: str, *, retries: int = 2, max_tokens: int = 2048,
               temperature: float = 0.2, policy: TurnPolicy | None = None) -> DesignBrief:
    msgs = [{"role": "system", "content": intake_system()}, {"role": "user", "content": request}]
    pol = policy or TurnPolicy(max_tokens=max_tokens, health=getattr(llm, "healthy", None))
    last_err = None
    for _ in range(retries + 1):
        r = llm_turn(llm, msgs, model=model, temperature=temperature, response_format=response_format(),
                     policy=pol).result
        try:
            data = _json_obj(r.get("content") or "")
            return DesignBrief.model_validate(data)
        except (ValueError, ValidationError) as e:
            last_err = str(e).splitlines()[0][:400] if isinstance(e, ValueError) else \
                "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:8])
            msgs = msgs + [{"role": "assistant", "content": (r.get("content") or "")[:4000]},
                           {"role": "user", "content": f"That is not a valid DesignBrief: {last_err}. Reply with the "
                                                       f"corrected JSON only."}]
    raise IntakeFailed(f"no valid DesignBrief after {retries + 1} attempts: {last_err}")
