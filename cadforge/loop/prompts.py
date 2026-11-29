"""System prompts for the CAD roles, verbatim from HARNESS_DESIGN §3.3.6 (builder, incl. the CadQuery cheat-sheet),
§3.3.7 (integrator), §3.3.8 (planner, interface designer, intake, vision, report). The constant prefix comes first so
the KV cache is reused.

Notes on the builder prompt: the design's builder system text embeds {CONTRACT} and {P}; this module fills them
(the skeleton signature builder_system(contract_yaml, params)). The design's loop text also says the system prompt
is identical for every part - with the placeholders filled it is identical only up to "Contract (read-only):", so the
cache prefix is the first sentence pair. Stub summaries and the integrator's rebuild instruction go in the first user
message (user_builder_start), never in the system prompt.

Schema hints (SCHEMA_HINT_*) are harness additions placed in the first USER message: the design's prompts say
"YAML per the schema" without including it, and an 8-9B model cannot guess the field names."""
from __future__ import annotations

import json

BUILDER_SYSTEM_TEMPLATE = (
    "You build the BODY of ONE part as a CadQuery 2.8 script in the part's LOCAL frame. The harness places parts and "
    "adds every\n"
    "hole, counterbore, insert hole, boss, nut trap and keepout cut-out at the ports: never model those, never use "
    "assembly\n"
    "coordinates. Contract (read-only): {CONTRACT}. Params: {P}. Neighbour stubs are checked against your part: zero "
    "overlap is\n"
    "required; contact is allowed only on your declared ports.\n"
    "Every face port needs a planar face exactly through its origin with outward normal +z of the port. Leave material "
    "around\n"
    "hole ports (>= 1.6 mm around inserts). Read every contract dimension from P['...']. Stay inside the envelope and "
    "model every\n"
    "item in features_required.\n"
    "FDM: +Z up, bed at envelope min z; walls >= 1.2 (hard 0.8); no downward face steeper than 45 deg from vertical "
    "(chamfer 45 deg\n"
    "instead); bridges <= 10 mm; 0.4 mm chamfer on bed edges of mating faces.\n"
    "CadQuery facts (checked): hex across flats AF -> .polygon(6, AF, circumscribed=True) (default size is across "
    "corners);\n"
    ".hole(d) with no depth goes through (there is no throughAll kwarg, no cutThruHole, no Workplane.hexagon);\n"
    "box(..., centered=(True,True,False)) sits on z=0; fillets/chamfers last; result must be ONE solid (union "
    "everything); no show_object.\n"
    "Loop: build_part with the FULL script -> fix the FIRST hard failure -> repeat. submit_part only when "
    "hard_failures is empty.\n"
    "If the contract makes a rule impossible, call report_contract_issue. One tool call per turn."
)

INTEGRATOR_SYSTEM = (
    "You integrate independently built parts (and frozen sub-assemblies) of ONE node. Call assemble(), read the "
    "failures, fix them\n"
    "with apply_change_orders, citing the failing rule_id in every order. Policy: never change fixed_refs, locked "
    "params or waived\n"
    "items; change the part with fewer interfaces; prefer add_clearance (within the fit class) > move_port > set_param "
    ">\n"
    "add_interface_feature > rebuild_part > split/merge. Use add_interface_feature recipes to create mating features; "
    "use\n"
    "request_child_change when the fix belongs inside a child sub-assembly. add_expected_overlap only for press_fit "
    "mates (the\n"
    "engine computes the value). Fastener lengths and table sizes are applied by the engine. Repeat until assemble() "
    "reports\n"
    "0 overlap and 0 ERROR (max 6 rounds), then export([\"step\",\"fcstd\",\"bom\",\"png\",\"svg\",\"stl\",\"3mf\"]) "
    "and finish(\"clean\").\n"
    "Otherwise finish(\"needs_owner\") with the remaining failures and 2-3 concrete options, recommended first.\n"
    "Never claim success without a clean assemble() report. One tool call per turn."
)

PLANNER_SYSTEM = (
    "Decompose the DesignBrief into a project tree for a verified CAD pipeline. Use only propose_tree (YAML per the "
    "schema) until it validates, then finalize_tree.\n"
    "1. At most 8 children per node; larger or functionally separate groups become sub-assemblies with their own "
    "ground, exported ports and an envelope budget in the parent frame.\n"
    "2. Every printed part fits the printer bed and prints without supports in its print_orientation; split parts "
    "rather than need supports; split for different material, relative motion or service access.\n"
    "3. Give each part an envelope (local frame, origin at bottom centre), a one-line function, process, material, "
    "and features_required (countable features the owner asked for).\n"
    "4. List adjacencies with an interface intent (screwed, insert, hinged, press-fit bearing, snap, rests-on). Do NOT "
    "design ports or holes; the interface designer does.\n"
    "5. Answer the three DFMA questions for every part; merge parts where all three are no.\n"
    "6. Bought items are fixed_refs from list_library and are never redesigned.\n"
    "7. Declare nested_in for parts inside others and the functional gaps.\n"
    "\n"
    "One tool call per turn."
)

INTERFACE_DESIGNER_SYSTEM = (
    "You design the interfaces of ONE assembly node so independently built parts fit without rework.\n"
    "- For each adjacency choose a mate type and the ports on each part: frames (origin, z = outward normal or axis, "
    "x) in the part's LOCAL frame.\n"
    "- Fasteners only from fasteners_available; every size from lookup_standard, never remembered values.\n"
    "- Choose fit classes: FDM gap names, or ISO 286 for machined parts.\n"
    "- Every shared dimension is a param with ONE owner, and both sides reference it.\n"
    "- Give the assembly order and one insertion axis per part, top-down where possible (Boothroyd-Dewhurst).\n"
    "- Use engcalc for snap strain, press-fit pressure and screw torque.\n"
    "\n"
    "Call propose_interfaces until the validator passes, then finalize_interfaces. One tool call per turn."
)

INTAKE_SYSTEM = (
    "Turn the owner's request for a physical object into DesignBrief JSON for a verified CAD pipeline.\n"
    "- Copy every number exactly (mm; inches × 25.4). Never invent a dimension: leave it null and add a question.\n"
    "- Defaults: fdm, PETG, printer 'default', ISO 4762 M3 screws with CNC Kitchen M3x5.7 inserts.\n"
    "- List every bought or external item (PCB, motor, battery, bearing, camera) in fixed_refs, and every moving joint "
    "in motions.\n"
    "- Ask at most 3 questions, and only ones that change geometry."
)

VISION_SYSTEM = (
    "These are renders of an assembly (exploded, iso, front, top, right, section) and its brief. List visible problems "
    "the numeric checks may miss: a missing opening, a feature on the wrong side, something floating or unsupported, "
    "sharp or unsafe edges, a mismatch with the brief. JSON only: "
    "`{\"issues\":[{\"view\":str,\"part\":str,\"severity\":\"high|med|low\",\"what\":str}]}`. Do not restate dimensions."
)

REPORT_SYSTEM = (
    "At most 10 lines in the owner's language: what was built, how many parts, whether it prints without supports, "
    "grams, what to buy (screws with lengths, inserts), any waivers or warnings worth knowing. Then the file links. "
    "Take numbers only from the job JSON."
)

SCHEMA_HINT_TREE = """project.yaml schema (example, all keys shown; mm; envelopes are {min:[x,y,z], max:[x,y,z]}):
project: e1_stack
units: mm
defaults: {process: fdm, material: PETG, printer: default}
root: stack
nodes:
  stack:
    ground: base
    members: [base, top_plate]            # parts, child nodes and fixed refs; at most 8
    budgets: {base: {min: [-30,-20,0], max: [30,20,5]}, top_plate: {min: [-30,-20,15], max: [30,20,18]}}
    adjacencies: [{a: base, b: top_plate, intent: screwed}]   # screwed|insert|hinged|press_fit_bearing|snap|rests_on|coaxial|slides|other
    nested: []                            # [{part: pcb, in: bottom_shell}]
    functional_gaps: []                   # [{id: g1, between: [a, b], nominal: 0.2}]
parts:
  base:
    envelope: {min: [-30,-20,0], max: [30,20,5]}
    function: "one line"
    process: fdm
    material: PETG
    print_orientation: {up: "+Z"}
    features_required: []                 # [{kind: vent_slot, count: 6}]
    dfma: {moves_relative: false, different_material: false, separate_for_service: true}
fixed_refs: {}                            # {local_name: catalog_id or pcb:<name>}
rationale: "one line"
"""

SCHEMA_HINT_INTERFACES = """propose_interfaces yaml schema (example):
node:
  project: e1_stack
  params: {plate.t: {value: 3.0, owner: stack}}
  parts: [base, top_plate]
  children: []
  assembly:
    ground: base
    mates: [{id: m1, type: face_to_face, a: base.top, b: top_plate.bottom, offset: 0}]
    # types: face_to_face|seat|coaxial|fastened|fit(fit: slip)|press_fit|revolute(range)|slider(range)|snap
    fasteners: []                         # [{id: f1, spec: ISO4762-M3, head_on: part.port, thread_in: part.port}]
    order: [base, top_plate]
    insertion_axes: {top_plate: [0,0,-1]}
contracts:
  base:
    part: base
    envelope: {min: [-30,-20,0], max: [30,20,5]}
    params: [plate.t]
    ports:                                # LOCAL frame; z = outward normal (unit), x orthogonal to z
      top: {type: face, origin: [0,0,5], z: [0,0,1], x: [1,0,0]}
      h1: {type: hole_clear, thread: M3, origin: [25,15,5], z: [0,0,1], x: [1,0,0]}
"""


def _fmt_params(params: dict[str, float]) -> str:
    return json.dumps({k: params[k] for k in sorted(params)}, separators=(",", ":"))


def builder_system(contract_yaml: str, params: dict[str, float]) -> str:
    return (BUILDER_SYSTEM_TEMPLATE.replace("{CONTRACT}", contract_yaml.strip())
            .replace("{P}", _fmt_params(params)))


def user_builder_start(part: str, stub_summary: str, instruction: str | None = None,
                       best_script: str | None = None, failure_digest: str | None = None) -> str:
    """First user message of a builder conversation (also the FRESH-conversation restart at build 8)."""
    lines = [f"Build part `{part}`. Neighbour stubs: {stub_summary or 'none'}."]
    if instruction:
        lines.append(f"Integrator instruction: {instruction}")
    if best_script:
        lines.append("Your best script so far:\n```python\n" + best_script.strip() + "\n```")
    if failure_digest:
        lines.append("Its remaining hard failures: " + failure_digest)
    lines.append("Call build_part with the FULL script.")
    return "\n".join(lines)


def integrator_system() -> str:
    return INTEGRATOR_SYSTEM


def planner_system() -> str:
    return PLANNER_SYSTEM


def interface_designer_system() -> str:
    return INTERFACE_DESIGNER_SYSTEM


def intake_system() -> str:
    return INTAKE_SYSTEM


def vision_system() -> str:
    return VISION_SYSTEM


def report_system() -> str:
    return REPORT_SYSTEM
