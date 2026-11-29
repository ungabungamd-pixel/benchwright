"""LLM turn plumbing: §3.0 retry table, tool-call parsing, conversation shape, stuck/convergence/repeat detectors,
and drift guards that re-read HARNESS_DESIGN.md (tool JSON and prompts must stay verbatim)."""
from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from forge_interfaces import env
from forge_interfaces.cad import ChangeOp
from forge_interfaces.findings import CheckReport, Level

from cadforge.loop import prompts, tools
from cadforge.loop.llm import BackendDown, PolicyLLM, ScriptedLLM, ScriptExhausted, StepFailed, reply, tool_call, \
    tool_reply
from cadforge.loop.stuck import ConvergenceDetector, RepeatCallDetector, StuckDetector
from cadforge.loop.testing import build_report, finding, overlap
from cadforge.loop.turns import Conversation, TurnPolicy, extract_python, llm_turn, parse_reply

BUILDER = tools.tool_names(tools.builder_tools())


def design_text() -> str:
    p = env.local_harness() / "HARNESS_DESIGN.md"
    if not p.is_file():
        pytest.skip("HARNESS_DESIGN.md not found (set LOCAL_HARNESS)")
    return p.read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------- retry table
class Sleeps(list):
    def __call__(self, s):
        self.append(s)


def test_429_backs_off_then_fails():
    err = reply(finish_reason="error", error="HTTP Error 429: Too Many Requests")
    llm = ScriptedLLM([err] * 6)
    sl = Sleeps()
    with pytest.raises(StepFailed):
        llm_turn(llm, [{"role": "user", "content": "x"}], model="m", temperature=0, policy=TurnPolicy(sleep=sl))
    assert len(sl) == 5
    assert all(b <= s <= b * 1.25 for s, b in zip(sl, (2, 4, 8, 16, 32)))
    assert len(llm.requests) == 6


def test_429_then_success():
    llm = ScriptedLLM([reply(finish_reason="error", error="429"), tool_reply("submit_part", {"summary": "s"})])
    out = llm_turn(llm, [], model="m", temperature=0, policy=TurnPolicy(sleep=Sleeps()))
    assert out.result["tool_calls"] and "retried_429" in out.flags


def test_timeout_retried_once_then_step_failed():
    t = reply(finish_reason="error", error="timeout 900s")
    with pytest.raises(StepFailed):
        llm_turn(ScriptedLLM([t, t]), [], model="m", temperature=0)
    ok = llm_turn(ScriptedLLM([t, reply("fine")]), [], model="m", temperature=0)
    assert ok.result["content"] == "fine" and ok.flags == ["retried_timeout"]


def test_template_error_drops_oldest_reasoning_once():
    msgs = [{"role": "assistant", "content": "a", "reasoning_content": "old"},
            {"role": "assistant", "content": "b", "reasoning_content": "new"}]
    llm = ScriptedLLM([reply(finish_reason="error", error="HTTP 500: jinja template error"), reply("ok")])
    out = llm_turn(llm, msgs, model="m", temperature=0)
    assert out.flags == ["retried_template"]
    second = llm.requests[1]["messages"]
    assert "reasoning_content" not in second[0] and second[1]["reasoning_content"] == "new"


def test_length_doubles_max_tokens_then_flags_reasoning_loop():
    llm = ScriptedLLM([reply(finish_reason="length"), reply(finish_reason="length")])
    out = llm_turn(llm, [], model="m", temperature=0, policy=TurnPolicy(max_tokens=20000))
    assert [r["max_tokens"] for r in llm.requests] == [20000, 32768]       # x2, capped at 32768
    assert "reasoning_loop" in out.flags


def test_connection_refused_polls_health_then_backend_down():
    refused = urllib.error.URLError(ConnectionRefusedError(10061, "refused"))
    sl = Sleeps()
    with pytest.raises(BackendDown):
        llm_turn(ScriptedLLM([refused]), [], model="m", temperature=0,
                 policy=TurnPolicy(sleep=sl, health=lambda: False, poll_s=5, poll_max_s=300))
    assert sum(sl) == 300 and set(sl) == {5}
    healthy = iter([False, False, True])
    out = llm_turn(ScriptedLLM([ConnectionResetError("reset"), reply("back")]), [], model="m", temperature=0,
                   policy=TurnPolicy(sleep=Sleeps(), health=lambda: next(healthy)))
    assert out.result["content"] == "back" and "retried_connection" in out.flags
    with pytest.raises(BackendDown):            # second failure after the one retry
        llm_turn(ScriptedLLM([ConnectionResetError("a"), ConnectionResetError("b")]), [], model="m", temperature=0,
                 policy=TurnPolicy(sleep=Sleeps(), health=lambda: True))


def test_non_connection_exceptions_propagate():
    with pytest.raises(ValueError):
        llm_turn(ScriptedLLM([ValueError("bug")]), [], model="m", temperature=0)


def test_scripted_llm_exhaustion_is_loud():
    llm = ScriptedLLM([])
    with pytest.raises(ScriptExhausted):
        llm.chat([], model="m")


def test_policy_llm_detects_roles():
    seen = []
    llm = PolicyLLM(lambda role, m, kw: seen.append(role) or reply("x"))
    for sysmsg, role in ((prompts.builder_system("{}", {}), "builder"), (prompts.integrator_system(), "integrator"),
                         (prompts.planner_system(), "planner"), (prompts.interface_designer_system(),
                                                                 "interface_designer"),
                         (prompts.intake_system(), "intake"), (prompts.report_system(), "report")):
        llm.chat([{"role": "system", "content": sysmsg}], model="m")
    assert seen == ["builder", "integrator", "planner", "interface_designer", "intake", "report"]


# --------------------------------------------------------------------------------------------- parsing
def test_parse_tool_call_ok_and_extras_ignored():
    r = reply(tool_calls=[tool_call("build_part", {"code": "x"}), tool_call("submit_part", {"summary": "s"})])
    c = parse_reply(r, BUILDER)
    assert c.ok and c.name == "build_part" and c.args == {"code": "x"} and len(c.ignored) == 1


def test_parse_invalid_json_and_unknown_tool():
    c = parse_reply(reply(tool_calls=[tool_call("build_part", '{"code": "x"')]), BUILDER)
    assert c.name == "build_part" and c.error.startswith("invalid JSON arguments")
    c = parse_reply(tool_reply("rm_rf", {}), BUILDER)
    assert c.error.startswith("unknown tool")
    c = parse_reply(reply(tool_calls=[tool_call("build_part", "[1,2]")]), BUILDER)
    assert "expected an object" in c.error


def test_parse_text_embedded_tool_call_forms():
    t = '<think>hmm</think>\n<tool_call>\n{"name": "submit_part", "arguments": {"summary": "done"}}\n</tool_call>'
    c = parse_reply(reply(t), BUILDER)
    assert c.ok and c.name == "submit_part" and c.source == "text" and c.tc["id"].startswith("harness_")
    c = parse_reply(reply('{"name": "inspect_part", "arguments": {"what": "faces"}}'), BUILDER)
    assert c.ok and c.args == {"what": "faces"}


def test_code_block_coercion_only_for_builder():
    text = "Here you go:\n```python\nresult = cq.Workplane().box(1, 1, 1)\n```\n"
    c = parse_reply(reply(text), BUILDER, coerce_code_to="build_part")
    assert c.ok and c.name == "build_part" and c.source == "code_block" and "box(1, 1, 1)" in c.args["code"]
    assert parse_reply(reply(text), tools.tool_names(tools.integrator_tools())).source == "none"
    assert parse_reply(reply("just prose, no code"), BUILDER, coerce_code_to="build_part").source == "none"
    assert extract_python("```bash\nls\n```\n```python\nx = 1\n```") == "x = 1"


def test_conversation_pairs_every_tool_call():
    conv = Conversation("sys", "go")
    r1 = reply(tool_calls=[tool_call("build_part", {"code": "a"}), tool_call("inspect_part", {"what": "faces"})])
    c1 = parse_reply(r1, BUILDER)
    conv.add_assistant(r1, c1)
    conv.add_tool_result(c1, {"ok": 1})
    r2 = reply("```python\nresult = 1\n```")
    c2 = parse_reply(r2, BUILDER, coerce_code_to="build_part")
    conv.add_assistant(r2, c2)
    conv.add_tool_result(c2, {"ok": 2})
    ids = [tc["id"] for m in conv.messages if m["role"] == "assistant" for tc in m.get("tool_calls", [])]
    answered = [m["tool_call_id"] for m in conv.messages if m["role"] == "tool"]
    assert sorted(ids) == sorted(answered) and len(ids) == 3
    assert conv.messages[-2]["content"] == ""          # coerced code lives in the synthetic call, not the content


# --------------------------------------------------------------------------------------------- detectors
def test_stuck_detector_raise_then_force_and_resets():
    d = StuckDetector()
    same = build_report("p", 1, [finding("FDM-OVH-01", at=(1.2, 3.4, 10.4))])
    assert [d.observe(same) for _ in range(5)] == [None, None, "raise_effort", None, "force_contract_issue"]
    d = StuckDetector()
    moved = build_report("p", 1, [finding("FDM-OVH-01", at=(1.2, 3.4, 12.0))])
    assert [d.observe(r) for r in (same, same, moved, same)] == [None, None, None, None]
    d = StuckDetector()
    clean = build_report("p", 1)
    assert [d.observe(r) for r in (same, same, clean, same, same)] == [None] * 5


def test_stuck_detector_distinguishes_exec_errors():
    from forge_interfaces.findings import Severity

    def ex(msg, line):
        f = finding("PART-EXEC-01", at=None, severity=Severity.ERROR, line=line)
        return build_report("p", 1, [f.model_copy(update={"msg": msg})])
    d = StuckDetector()
    seq = [ex("TypeError: chamfer()", 11), ex("TypeError: Add()", 11), ex("ModuleNotFoundError: torch", 1),
           ex("TypeError: Add()", 8), ex("TypeError: Add()", 8)]
    assert [d.observe(r) for r in seq] == [None] * 5              # the live E1 sequence: not one stuck failure
    d = StuckDetector()
    assert [d.observe(ex("TypeError: Add()", 8)) for _ in range(3)] == [None, None, "raise_effort"]


def test_convergence_detector():
    d = ConvergenceDetector()
    r = CheckReport(subject="n", level=Level.asm, findings=[overlap("a", "b", 10.0)])
    # constant failure: round 3 is the 3rd same fingerprint AND the 2nd round without improvement -> escalate;
    # after escalating, 2 more rounds without improvement -> needs_owner
    assert [d.observe(r) for _ in range(5)] == [None, None, "escalate", None, "needs_owner"]
    d = ConvergenceDetector(same_rounds=99)        # strictly decreasing signature: never stuck
    seq = [overlap("a", "b", v) for v in (10.0, 8.0, 6.0, 4.0)]
    assert all(d.observe(CheckReport(subject="n", level=Level.asm, findings=[f])) is None for f in seq)
    d = ConvergenceDetector(same_rounds=99)        # improvement, then a 2-round plateau
    res = [d.observe(CheckReport(subject="n", level=Level.asm, findings=[overlap("a", "b", v)]))
           for v in (10.0, 5.0, 5.0, 5.0)]
    assert res == [None, None, None, "escalate"]


def test_convergence_same_fingerprint_three_rounds_even_if_magnitude_improves():
    d = ConvergenceDetector(same_rounds=3, no_improve_rounds=99)
    res = [d.observe(CheckReport(subject="n", level=Level.asm, findings=[overlap("a", "b", v)]))
           for v in (10.0, 9.0, 8.0)]
    assert res == [None, None, "escalate"]


def test_repeat_call_detector():
    d = RepeatCallDetector()
    assert [d.observe("build_part", {"code": "x"}) for _ in range(4)] == [None, None, "nudge", "stop"]
    d = RepeatCallDetector()
    assert d.observe("a", '{"x": 1, "y": 2}') is None and d.observe("a", {"y": 2, "x": 1}) is None
    assert d.observe("a", {"y": 2, "x": 1}) == "nudge"          # key order does not matter
    assert d.observe("b", {}) is None


# --------------------------------------------------------------------------------------------- drift guards
def _json_after(text: str, anchor: str, nth_heading: str) -> list:
    i = text.index(nth_heading)
    i = text.index(anchor, i)
    j = text.index("```json", i)
    k = text.index("```", j + 7)
    return json.loads(text[j + 7:k])


def test_builder_and_integrator_tools_are_verbatim_from_design():
    d = design_text()
    assert tools.builder_tools() == _json_after(d, "**Tools**", "#### 3.3.6")
    assert tools.integrator_tools() == _json_after(d, "**Tools**", "#### 3.3.7")
    ops = tools.integrator_tools()[4]["function"]["parameters"]["properties"]["orders"]["items"]["properties"]["op"]
    assert ops["enum"] == [o.value for o in ChangeOp]


def test_planner_and_interface_tool_names_match_design():
    d = design_text()
    i = d.index("**Planner tools**")
    seg = d[i:d.index("**PLANNER prompt**")]
    for n in tools.tool_names(tools.planner_tools()):
        assert f"`{n}" in seg
    for n in tools.tool_names(tools.interface_designer_tools()):
        assert f"`{n}" in seg


def _block(d: str, start: str) -> str:
    i = d.index(start)
    j = d.index("```", i)
    k = d.index("\n", j)
    return d[k + 1:d.index("```", k)].rstrip("\n")


def _quoted(d: str, anchor: str) -> str:
    i = d.index(anchor)
    j = d.index('\n\n"', i)
    return d[j + 3:d.index('"\n', j + 3)]


def test_prompts_are_verbatim_from_design():
    d = design_text()
    i = d.index("#### 3.3.6")
    assert prompts.BUILDER_SYSTEM_TEMPLATE == _block(d[i:], "**System prompt**")
    assert prompts.INTEGRATOR_SYSTEM == _block(d, "**Integrator system prompt**")
    for anchor, text in (("**PLANNER prompt**", prompts.PLANNER_SYSTEM),
                         ("**INTERFACE DESIGNER prompt**", prompts.INTERFACE_DESIGNER_SYSTEM),
                         ("**INTAKE prompt**", prompts.INTAKE_SYSTEM), ("**VISION prompt**", prompts.VISION_SYSTEM),
                         ("**REPORT prompt**", prompts.REPORT_SYSTEM)):
        assert _quoted(d, anchor) == text, anchor


def test_builder_system_fills_contract_and_params():
    s = prompts.builder_system('{"part":"p"}', {"b": 2.0, "a": 1.0})
    assert 'Contract (read-only): {"part":"p"}. Params: {"a":1.0,"b":2.0}.' in s
    assert "{CONTRACT}" not in s and "{P}" not in s


def test_subset_thresholds_match_cad_rules():
    p = env.local_harness() / "CAD_RULES.md"
    if not p.is_file():
        pytest.skip("CAD_RULES.md not found")
    t = p.read_text(encoding="utf-8")
    from cadforge.loop import subset
    assert "t < 0.8 → ERROR · < 1.2 → WARN" in t and subset.LIMITS["wall_error"] == 0.8
    assert "n_z < −sin(45°)" in t and subset.DEFAULT_PROFILE["overhang_max_deg"] == 45
    assert "Ø < 2.0 → ERROR (drill after printing instead)" in t and subset.LIMITS["hole_min_d"] == 2.0
    assert "common volume > 1e-3 mm³ → ERROR" in t and subset.LIMITS["overlap_mm3"] == 1e-3
    assert "span > 5 → WARN · > 10 → ERROR" in t
    assert "bbox outside the envelope by > 0.05 → ERROR" in t and subset.LIMITS["envelope_tol"] == 0.05
    assert "clearance_static: 0.30" in t and subset.DEFAULT_PROFILE["clearance_static"] == 0.30
    for rule in subset.RULES:
        if rule != "PART-EXEC-01":
            assert f"| {rule} |" in t or f"| {rule} " in t, rule
    keys = set()
    for line in t.splitlines():
        if line.startswith("| `"):
            keys.add(line.split("`")[1])
    for rule, (src, _) in subset.RULES.items():
        assert set(src) <= keys, (rule, src)
