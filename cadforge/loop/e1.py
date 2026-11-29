"""E1 standoff stack (HARNESS_DESIGN §7.3 C3): base 60x40x5 + 4x M3x10 standoffs + top plate; plate at z = 15;
8 ISO 4762 M3 screws (4 down through the plate, 4 up through the base), seat mates.
Negative control: a standoff 2 mm low -> ASM-INT-01 46.73 mm3 = pi(3^2 - 1.25^2) * 2.

seed_e1() writes the files S0-S2 would produce (brief.json, project.yaml, locked node.yaml, contracts) and marks
s0..s2 done, so a run starts at S3 (the builder). Standoffs 2-4 are instances of standoff_1 (contract
meta.instance_of): built once, placed four times. variant='neg' sets mate m_s1 offset -2 (standoff 1 sinks 2 mm
into the base; the top plate then sinks into standoffs 2-4): that job must NEVER end clean.

REFERENCE_BODIES are hand-written known-good CadQuery bodies (the mock-LLM policy submits them). The standoff body
includes its 2.5 mm bore so the plumbing engine (no feature stamping) reproduces the documented 46.73 mm3.

The standoffs are bought-in steel M3x10 female-female standoffs (process cnc, material steel), as in the core
reference (cadforge/assembly/refs.py write_e1). standoffs='petg' keeps the older FDM variant: it is NOT buildable
under CAD_RULES - FAST-ENG-01 needs 2.0 d = 6 mm self-tap engagement per screw, AF-2 then picks M3x10 from the
3 mm plate and M3x12 from the 5 mm base, and both tips meet inside the 10 mm standoff (ASM-INT-01 4 x 19.635 mm3:
the core is right to refuse it). It is kept as a negative control for screw-collision detection."""
from __future__ import annotations

from forge_interfaces.cad import Contract, DesignBrief, NodeSpec, ProjectTree
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import save_model

from cadforge.loop import project as prj

PATTERN = [(1, 25.0, 15.0), (2, -25.0, 15.0), (3, -25.0, -15.0), (4, 25.0, -15.0)]

E1_REQUEST = ("Make a standoff stack: a 60 x 40 x 5 mm base plate, four bought-in steel M3 x 10 mm round standoffs "
              "(6 mm OD) at the corners of a 50 x 30 mm pattern, and a 60 x 40 x 3 mm top plate on top of them, "
              "screwed with M3. Plates in PETG, FDM.")

# standoffs= choice -> (process, material, dfma). Steel: a different material is the reason it is its own part.
STANDOFFS = {"steel": ("cnc", "steel", {"moves_relative": False, "different_material": True,
                                        "separate_for_service": False}),
             "petg": ("fdm", "PETG", {"moves_relative": False, "different_material": False,
                                      "separate_for_service": True})}

REFERENCE_BODIES = {
    "base": "result = cq.Workplane('XY').box(60, 40, P['base.t'], centered=(True, True, False))\n",
    "standoff_1": ("result = (cq.Workplane('XY').circle(P['standoff.d'] / 2).circle(1.25)\n"
                   "          .extrude(P['standoff.h']))\n"),
    "top_plate": "result = cq.Workplane('XY').box(60, 40, P['plate.t'], centered=(True, True, False))\n",
}

# A body that fails a check the plumbing subset evaluates (PART-SPEC-01: 70 mm wide in a 60 mm envelope).
BAD_BODY_BASE = "result = cq.Workplane('XY').box(70, 40, 5, centered=(True, True, False))\n"


def _face(o, z):
    return {"type": "face", "origin": list(o), "z": list(z), "x": [1, 0, 0]}


def brief() -> DesignBrief:
    return DesignBrief(name="e1_stack", purpose="standoff stack (E1 eval)", process="fdm", material="PETG",
                       fixed_refs=[], fasteners_available=["ISO4762-M3"],
                       must_have=["base 60x40x5", "4x M3x10 steel standoffs (bought in)",
                                  "top plate 60x40x3 at z=15"],
                       open_questions=[])


def tree(standoffs: str = "steel") -> ProjectTree:
    so_process, so_material, so_dfma = STANDOFFS[standoffs]
    members = ["base", "standoff_1", "standoff_2", "standoff_3", "standoff_4", "top_plate"]
    budgets = {"base": {"min": [-30, -20, 0], "max": [30, 20, 5]},
               "top_plate": {"min": [-30, -20, 15], "max": [30, 20, 18]}}
    parts = {"base": {"envelope": {"min": [-30, -20, 0], "max": [30, 20, 5]}, "function": "base plate",
                      "dfma": {"moves_relative": False, "different_material": False, "separate_for_service": True}},
             "top_plate": {"envelope": {"min": [-30, -20, 0], "max": [30, 20, 3]}, "function": "top plate",
                           "dfma": {"moves_relative": False, "different_material": False,
                                    "separate_for_service": True}}}
    for i, x, y in PATTERN:
        budgets[f"standoff_{i}"] = {"min": [x - 3, y - 3, 5], "max": [x + 3, y + 3, 15]}
        parts[f"standoff_{i}"] = {"envelope": {"min": [-3, -3, 0], "max": [3, 3, 10]}, "function": "M3x10 standoff",
                                  "process": so_process, "material": so_material, "dfma": dict(so_dfma)}
    adj = [{"a": "base", "b": f"standoff_{i}", "intent": "screwed"} for i, _, _ in PATTERN]
    adj += [{"a": f"standoff_{i}", "b": "top_plate", "intent": "screwed"} for i, _, _ in PATTERN]
    return ProjectTree.model_validate({"project": "e1_stack", "root": "stack", "parts": parts,
                                       "nodes": {"stack": {"ground": "base", "members": members, "budgets": budgets,
                                                           "adjacencies": adj}},
                                       "rationale": "E1 reference tree"})


def contracts(standoffs: str = "steel") -> dict[str, Contract]:
    so_process, so_material, so_dfma = STANDOFFS[standoffs]
    base_ports = {"top": _face([0, 0, 5], [0, 0, 1]), "bottom": _face([0, 0, 0], [0, 0, -1])}
    plate_ports = {"top": _face([0, 0, 3], [0, 0, 1])}
    for i, x, y in PATTERN:
        base_ports[f"s{i}"] = _face([x, y, 5], [0, 0, 1])
        base_ports[f"h{i}"] = {"type": "hole_clear", "thread": "M3", "series": "medium", "origin": [x, y, 0],
                               "z": [0, 0, -1], "x": [1, 0, 0]}             # screw head under the base
        plate_ports[f"s{i}"] = _face([x, y, 0], [0, 0, -1])
        plate_ports[f"h{i}"] = {"type": "hole_clear", "thread": "M3", "series": "medium", "origin": [x, y, 3],
                                "z": [0, 0, 1], "x": [1, 0, 0]}
    so_ports = {"bottom": _face([0, 0, 0], [0, 0, -1]), "top": _face([0, 0, 10], [0, 0, 1]),
                "bore": {"type": "hole_tap", "thread": "M3", "origin": [0, 0, 10], "z": [0, 0, 1], "x": [1, 0, 0]},
                "bore_b": {"type": "hole_tap", "thread": "M3", "origin": [0, 0, 0], "z": [0, 0, -1], "x": [1, 0, 0]}}
    dfma = {"moves_relative": False, "different_material": False, "separate_for_service": True}
    out = {"base": Contract.model_validate({"part": "base", "envelope": {"min": [-30, -20, 0], "max": [30, 20, 5]},
                                            "function": "base plate", "params": ["base.t"], "ports": base_ports,
                                            "dfma": dfma}),
           "top_plate": Contract.model_validate({"part": "top_plate",
                                                 "envelope": {"min": [-30, -20, 0], "max": [30, 20, 3]},
                                                 "function": "top plate", "params": ["plate.t"],
                                                 "ports": plate_ports, "dfma": dfma})}
    for i, _, _ in PATTERN:
        meta = {} if i == 1 else {"instance_of": "standoff_1"}
        out[f"standoff_{i}"] = Contract.model_validate({
            "part": f"standoff_{i}", "process": so_process, "material": so_material,
            "envelope": {"min": [-3, -3, 0], "max": [3, 3, 10]},
            "function": "M3x10 standoff, round 6 mm OD", "params": ["standoff.d", "standoff.h"],
            "ports": so_ports, "dfma": dict(so_dfma), "meta": meta})
    return out


def node(variant: str = "good") -> NodeSpec:
    mates, fasteners = [], []
    for i, _, _ in PATTERN:
        off = -2.0 if (variant == "neg" and i == 1) else 0.0
        mates.append({"id": f"m_s{i}", "type": "seat", "a": f"base.s{i}", "b": f"standoff_{i}.bottom",
                      "offset": off})
    for i, _, _ in PATTERN:
        mates.append({"id": f"m_p{i}", "type": "seat", "a": f"standoff_{i}.top", "b": f"top_plate.s{i}"})
        fasteners.append({"id": f"f{i}", "spec": "ISO4762-M3", "head_on": f"top_plate.h{i}",
                          "thread_in": f"standoff_{i}.bore"})
        fasteners.append({"id": f"f{i + 4}", "spec": "ISO4762-M3", "head_on": f"base.h{i}",
                          "thread_in": f"standoff_{i}.bore_b"})
    params = {"base.t": {"value": 5.0, "min": 3.0, "max": 5.0, "owner": "stack"},
              "plate.t": {"value": 3.0, "min": 2.0, "max": 3.0, "owner": "stack"},
              "standoff.d": {"value": 6.0, "min": 5.0, "max": 6.0, "owner": "stack"},
              "standoff.h": {"value": 10.0, "min": 9.0, "max": 10.0, "owner": "stack"}}
    return NodeSpec.model_validate({
        "project": "e1_stack", "params": params,
        "parts": ["base", "standoff_1", "standoff_2", "standoff_3", "standoff_4", "top_plate"],
        "assembly": {"ground": "base", "mates": mates, "fasteners": fasteners,
                     "order": ["base", "standoff_1", "standoff_2", "standoff_3", "standoff_4", "top_plate",
                               "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8"],
                     "insertion_axes": {f"standoff_{i}": [0, 0, -1] for i, _, _ in PATTERN} |
                                       {"top_plate": [0, 0, -1]}},
        "locked": True, "meta": {"variant": variant}})


def seed_e1(layout: ProjectLayout, variant: str = "good", mark_stages: bool = True, *,
            standoffs: str = "steel") -> None:
    from cadforge.loop import pipeline
    save_model(layout.brief, brief())
    save_model(layout.project_yaml, tree(standoffs))
    prj.save_node(layout, "stack", node(variant))
    for c in contracts(standoffs).values():
        prj.save_contract(layout, c)
    if mark_stages:
        for s in ("s0_intake", "s1_plan", "s2_interfaces"):
            pipeline.mark(layout, s, "done", output={"seeded": f"e1 {variant}"})


def mock_policy(bodies: dict[str, str] | None = None, standoffs: str = "steel"):
    """Deterministic 'perfect' LLM for E1 (mock-LLM mode): builder -> build_part(reference body) then submit_part;
    integrator -> assemble, then finish(needs_owner) with options when the report is not clean, else
    finish(clean). Planner / interface designer / intake / report are answered from the E1 fixture."""
    import json

    from cadforge.loop.llm import reply, tool_reply
    from forge_interfaces.yamlio import dump_model
    bodies = {**REFERENCE_BODIES, **(bodies or {})}

    def last_tool_payload(messages):
        for m in reversed(messages):
            if m.get("role") == "tool":
                try:
                    return json.loads(m["content"])
                except (TypeError, ValueError):
                    return {}
        return None

    def body_for(part: str, messages) -> str:
        if part in bodies:
            return bodies[part]
        sys_txt = messages[0]["content"]                 # "... Contract (read-only): {json}. Params: ..."
        cj = json.loads(sys_txt.split("Contract (read-only): ", 1)[1].split(". Params: ", 1)[0])
        lo, hi = cj["envelope"]["min"], cj["envelope"]["max"]
        return (f"result = cq.Workplane('XY').box({hi[0] - lo[0]}, {hi[1] - lo[1]}, {hi[2] - lo[2]}, "
                f"centered=False).translate(({lo[0]}, {lo[1]}, {lo[2]}))\n")

    def policy(role, messages, kw):
        if role == "builder":
            first_user = next(m["content"] for m in messages if m["role"] == "user")
            part = first_user.split("`")[1]
            last = last_tool_payload(messages)
            if last is None or "hard_failures" not in last:
                return tool_reply("build_part", {"code": body_for(part, messages)})
            if not last["hard_failures"] and not last.get("check_fail") and not last.get("exec_error"):
                return tool_reply("submit_part", {"summary": "reference body"})
            return tool_reply("build_part", {"code": body_for(part, messages)})
        if role == "integrator":
            last = last_tool_payload(messages)
            if last is None:
                return tool_reply("assemble", {})
            return tool_reply("finish", {"status": "needs_owner", "summary": "mock integrator cannot fix this",
                                         "options": ["A) re-plan", "B) relax the contract"]})
        if role == "planner":
            last = last_tool_payload(messages)
            if last and last.get("ok"):
                return tool_reply("finalize_tree", {"rationale": "E1 reference"})
            import yaml
            return tool_reply("propose_tree", {"yaml": yaml.safe_dump(dump_model(tree(standoffs)), sort_keys=False)})
        if role == "interface_designer":
            last = last_tool_payload(messages)
            if last and last.get("ok"):
                return tool_reply("finalize_interfaces", {"node": "stack"})
            import yaml
            data = {"node": dump_model(node()),
                    "contracts": {p: dump_model(c) for p, c in contracts(standoffs).items()}}
            return tool_reply("propose_interfaces", {"node": "stack", "yaml": yaml.safe_dump(data, sort_keys=False)})
        if role == "intake":
            return reply(json.dumps(dump_model(brief())))
        if role == "report":
            return reply("E1 standoff stack (mock-LLM report).")
        return reply("")
    return policy


def check_termination(layout: ProjectLayout, res: dict, builds: int = 8, turns: int = 14,
                      rounds: int = 6) -> list[str]:
    """The P3 gate (HARNESS_DESIGN §6.1): did this run terminate CORRECTLY? Returns the violations (empty = ok).
    Correct = a terminal status; never 'clean' unless the engine is complete and every node froze; needs_owner
    comes with 2-3 lettered options; every part/node stayed inside its budget; the report and state files exist."""
    from cadforge.loop import pipeline
    v: list[str] = []
    st = pipeline.load_state(layout)
    status = res.get("status")
    if status not in ("clean", "clean-no-fcstd", "needs_owner", "failed", "paused_backend"):
        v.append(f"non-terminal status {status!r}")
    eng = st.get("engine", {})
    if status in ("clean", "clean-no-fcstd"):
        if not eng.get("complete"):
            v.append("FALSE CLEAN: clean reported by an incomplete engine")
        if any(n.get("status") != "frozen" or not n.get("complete") for n in st.get("nodes", {}).values()):
            v.append("FALSE CLEAN: a node is not frozen/complete")
        if any(p.get("status") != "accepted" for p in st.get("parts", {}).values()):
            v.append("FALSE CLEAN: a part was not accepted")
    if status == "needs_owner":
        opts = res.get("options") or []
        if not 1 <= len(opts) <= 3 or any(not (len(o) > 3 and o[0].isalpha() and o[1:3] == ") ") for o in opts):
            v.append(f"needs_owner options not lettered 1-3: {opts}")
    for p, r in st.get("parts", {}).items():
        if r.get("instance_of"):
            continue
        if (r.get("builds") or 0) > builds or (r.get("turns") or 0) > turns:
            v.append(f"part {p} over budget: builds {r.get('builds')}, turns {r.get('turns')}")
        if r.get("status") not in ("accepted", "needs_integrator", "contract_issue"):
            v.append(f"part {p} ended in non-terminal status {r.get('status')}")
    for n, r in st.get("nodes", {}).items():
        if (r.get("rounds") or 0) > rounds:
            v.append(f"node {n} over budget: {r.get('rounds')} rounds")
    if status != "paused_backend" and not (layout.out_dir / "report.md").is_file():
        v.append("no out/report.md")
    return v
