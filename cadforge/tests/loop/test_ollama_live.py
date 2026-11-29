"""LIVE plumbing against Ollama (HARNESS_DESIGN §6.1 P3). NOT a capability test: 8-9B models fail most parts.
The gate is that every E1 run TERMINATES CORRECTLY (terminal status, budgets respected, lettered options) with
0 false 'clean'. Budgets are reduced here so the suite finishes in minutes; the full-budget runs are recorded
separately (cadforge e1 <dir> --llm ollama). OPT-IN (they take ~40 min and share the GPU): set CADLOOP_LIVE=1;
otherwise every test here SKIPS with that reason. Also skips when Ollama is not reachable. Each E1 run writes its
evidence (state + verdict) to FORGE_HOME/regress/cadloop_live/<time>_<variant>.json."""
from __future__ import annotations

import json
import os
import time

import pytest

from forge_interfaces import env

from forge_interfaces.layout import ProjectLayout

from cadforge.loop import e1, pipeline
from cadforge.loop.engines import PlumbingAssemblyEngine, PlumbingPartEngine
from cadforge.loop.intake import IntakeFailed, run_intake
from cadforge.loop.llm import OllamaClient
from cadforge.loop.prompts import builder_system, user_builder_start
from cadforge.loop.tools import builder_tools, tool_names
from cadforge.loop.turns import parse_reply

MODEL = os.environ.get("CADLOOP_LIVE_MODEL", "huihui_ai/qwen3-abliterated:8b")
pytestmark = [pytest.mark.ollama, pytest.mark.slow,
              pytest.mark.skipif(os.environ.get("CADLOOP_LIVE") != "1",
                                 reason="live Ollama plumbing runs are opt-in: set CADLOOP_LIVE=1 (~40 min)")]


def test_live_builder_turn_parses(ollama_base):
    llm = OllamaClient(ollama_base)
    c = e1.contracts()["base"]
    msgs = [{"role": "system", "content": builder_system(c.model_dump_json(), {"base.t": 5.0})},
            {"role": "user", "content": user_builder_start("base", "none")}]
    r = llm.chat(msgs, model=MODEL, max_tokens=3000, tools=builder_tools(), timeout=600)
    assert r["finish_reason"] != "error", r.get("error")
    call = parse_reply(r, tool_names(builder_tools()), coerce_code_to="build_part")
    assert call.source in ("tool_calls", "text", "code_block", "none")


@pytest.mark.parametrize("variant", ["good", "neg"])
def test_live_e1_terminates_correctly(ollama_base, tmp_path, variant):
    layout = ProjectLayout(tmp_path / f"e1_{variant}")
    e1.seed_e1(layout, variant)
    models = {"resident": MODEL, "cad_planner": MODEL, "cad_builder": MODEL, "cad_integrator": MODEL}
    # ~90 s per turn for an 8B thinking model on the PC: small budgets keep this test to ~20 min per variant
    params = {"models": models, "max_tokens": 4096, "integrator_rounds": 1, "integrator_round_turns": 2,
              "builder_budget": {"builds": 2, "turns": 3, "wall_s": 600}, "report_llm": False}
    res = pipeline.run_pipeline(layout, OllamaClient(ollama_base), params,
                                engines=(PlumbingPartEngine(), PlumbingAssemblyEngine()))
    violations = e1.check_termination(layout, res, builds=2, turns=3, rounds=1)
    out = env.forge_home() / "regress" / "cadloop_live"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{time.strftime('%Y%m%d-%H%M%S')}_{variant}.json").write_text(json.dumps(
        {"model": MODEL, "variant": variant, "result": res, "violations": violations,
         "state": pipeline.load_state(layout)}, indent=1, default=str), encoding="utf-8")
    assert res["status"] != "clean"                                  # 0 false clean (plumbing subset)
    assert violations == []


def test_live_intake_terminates(ollama_base):
    try:
        b = run_intake(e1.E1_REQUEST, OllamaClient(ollama_base), "qwen3.5:9b")
        assert b.name and len(b.open_questions) <= 3
    except IntakeFailed:
        pass                                                         # a clean failure is a correct termination
