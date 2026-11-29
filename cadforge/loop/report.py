"""S8 owner report (HARNESS_DESIGN §3.3.8 REPORT prompt): <= 10 lines in the owner's language, numbers ONLY from
the job JSON (the report text may contain model output, so it never goes into wake text).

Status, numbers, files, warnings and options are copied from the job JSON by code; the LLM only writes the prose.
The prose is checked: more than 10 lines, or any number that does not appear in the job JSON, rejects it and the
deterministic summary is used instead (result.degraded stays False; meta note in warnings). Numbers are every digit
run, also inside tokens (M3x40 -> 3 and 40, M4x5.7 -> 4 and 5.7, 2x -> 2), plus number words (six, twelve,
twenty-four, a dozen)."""
from __future__ import annotations

import json
import re

from forge_interfaces.jobs import JobResult, ResultStatus
from forge_interfaces.llm import LLMClient

from cadforge.loop.prompts import report_system
from cadforge.loop.turns import TurnPolicy, llm_turn, strip_think

_NUM = re.compile(r"(?<![\d.])-?\d+(?:\.\d+)?")
_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                     "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}
_WORDNUM = re.compile(r"\b(" + "|".join(sorted(_TENS, key=len, reverse=True)) + r")(?:[\s-]+(" +
                      "|".join(w for w in _UNITS if 0 < _UNITS[w] < 10) + r"))?\b|\b(" +
                      "|".join(sorted(_UNITS, key=len, reverse=True)) + r"|dozen|hundred|thousand)\b", re.I)


def _word_numbers(text: str) -> list[str]:
    out = []
    for m in _WORDNUM.finditer(text):
        if m.group(1):
            out.append(str(_TENS[m.group(1).lower()] + (_UNITS[m.group(2).lower()] if m.group(2) else 0)))
        else:
            w = m.group(3).lower()
            out.append({"dozen": "12", "hundred": "100", "thousand": "1000"}.get(w, str(_UNITS.get(w, ""))))
    return [x for x in out if x]


def _numbers_in(obj) -> set[str]:
    out: set[str] = set()

    def walk(v):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            for s in {repr(v), str(v), f"{v:g}", str(round(v, 1)), str(round(v, 2)), str(int(v))
                      if float(v).is_integer() else repr(v)}:
                out.add(s.rstrip("0").rstrip(".") if "." in s else s)
        elif isinstance(v, str):
            for m in _NUM.findall(v):
                out.add(m.rstrip("0").rstrip(".") if "." in m else m)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(k)
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
    walk(obj)
    return out


def check_prose(text: str, job_json: dict) -> list[str]:
    problems = []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) > 10:
        problems.append(f"{len(lines)} lines > 10")
    allowed = _numbers_in(job_json)
    for m in _NUM.findall(text):
        n = m.rstrip("0").rstrip(".") if "." in m else m
        if n not in allowed and n.lstrip("-") not in allowed:
            problems.append(f"number {m} is not in the job JSON")
    for n in _word_numbers(text):
        if n not in allowed:
            problems.append(f"number word for {n} is not in the job JSON")
    return problems


def deterministic_summary(job: dict) -> str:
    lines = [f"{job.get('project', 'project')}: status {job.get('status')}."]
    if job.get("parts") is not None:
        acc = sum(1 for p in job["parts"].values() if p.get("status") == "accepted")
        lines.append(f"Parts: {len(job['parts'])} ({acc} accepted by their builder).")
    for n, v in (job.get("nodes") or {}).items():
        lines.append(f"Node {n}: {v.get('status')} after {v.get('rounds')} rounds.")
    if job.get("engine") and not job.get("engine_complete"):
        lines.append("Checked with the Phase-1 plumbing SUBSET only: not certified clean.")
    for o in (job.get("options") or [])[:3]:
        lines.append(o)
    return "\n".join(lines[:10])


def run_report(job_json: dict, llm: LLMClient | None, model: str, lang: str = "en", *,
               max_tokens: int = 1024, policy: TurnPolicy | None = None) -> JobResult:
    status = ResultStatus(job_json.get("status", "failed"))
    warnings = [str(w) for w in job_json.get("warnings", [])]
    summary = deterministic_summary(job_json)
    if llm is not None:
        msgs = [{"role": "system", "content": report_system()},
                {"role": "user", "content": f"Owner language: {lang}. Job JSON:\n" + json.dumps(job_json, default=str)
                                            [:12000]}]
        try:
            r = llm_turn(llm, msgs, model=model, temperature=0.3,
                         policy=policy or TurnPolicy(max_tokens=max_tokens,
                                            health=getattr(llm, "healthy", None))).result
            prose = strip_think(r.get("content") or "")
            problems = check_prose(prose, job_json) if prose else ["empty reply"]
            if problems:
                warnings.append("report prose rejected (" + "; ".join(problems[:3]) + "); deterministic summary used")
            else:
                summary = prose
        except Exception as e:   # noqa: BLE001 - the report never blocks the job result
            warnings.append(f"report LLM failed ({type(e).__name__}); deterministic summary used")
    return JobResult(status=status, summary=summary, numbers=job_json.get("numbers", {}),
                     files=[str(f) for f in job_json.get("files", [])], warnings=warnings,
                     options=list(job_json.get("options", [])), degraded=bool(job_json.get("degraded", False)),
                     model=model if llm is not None else None)
