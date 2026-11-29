"""Tool JSON schemas for the CAD roles, copied verbatim from HARNESS_DESIGN §3.3.6 (builder), §3.3.7 (integrator),
§3.3.8 (planner, interface designer). One tool call per turn for gpt-oss.

The builder and integrator arrays are the design's JSON text unchanged (a drift test re-parses the design file and
compares). §3.3.8 names the planner and interface-designer tools and their arguments but gives no JSON; those
schemas are written here from that text (descriptions are harness wording)."""
from __future__ import annotations

import copy
import json

# HARNESS_DESIGN §3.3.6 "Tools" - verbatim.
_BUILDER_JSON = r"""
[
 {"type":"function","function":{"name":"build_part","description":"Run the COMPLETE CadQuery 2.8 body script headless, stamp interface features, return measurements and checks: valid, bbox vs envelope, volume, port evidence, holes, DFM, fit against neighbour stubs, hard_failures[] (rule, measured, limit, at, fix_hint, src). Each call replaces the previous script.","parameters":{"type":"object","properties":{"code":{"type":"string","description":"Full script. cq, Vector, Location and P (read-only params dict) are predefined. Assign exactly ONE solid to `result`."}},"required":["code"]}}},
 {"type":"function","function":{"name":"inspect_part","description":"Query the last successful build to debug a failure.","parameters":{"type":"object","properties":{"what":{"type":"string","enum":["faces","holes","ports","thin_walls","overhangs","bridges","stub_clashes","section"]},"z":{"type":"number","description":"section height, what=section only"}},"required":["what"]}}},
 {"type":"function","function":{"name":"lookup_standard","description":"Exact values from the cited harness tables. Never use remembered values.","parameters":{"type":"object","properties":{"table":{"type":"string","enum":["iso273_clearance","tap_drill","iso4762_shcs","iso4762_lengths","cbore","iso4032_nut","heat_set_insert","self_tap","fdm_fit","iso286_fit","iso2768","printer_profile"]},"key":{"type":"string","description":"e.g. 'M3', 'M3:medium', 'slip', 'H7/g6@8'"}},"required":["table","key"]}}},
 {"type":"function","function":{"name":"submit_part","description":"Finish the part. Rejected while the last report has any ERROR or spec-conformance failure.","parameters":{"type":"object","properties":{"summary":{"type":"string"}},"required":["summary"]}}},
 {"type":"function","function":{"name":"report_contract_issue","description":"Only when the contract makes a hard rule impossible inside the envelope. The integrator decides; never bend the contract yourself.","parameters":{"type":"object","properties":{"rule_id":{"type":"string"},"problem":{"type":"string"},"param":{"type":"string"},"proposed_value":{"type":"number"}},"required":["problem"]}}}
]
"""

# HARNESS_DESIGN §3.3.7 "Tools" - verbatim.
_INTEGRATOR_JSON = r"""
[
 {"type":"function","function":{"name":"assemble","description":"Place all parts of this node from mates and run A0-A14 on leaf solids. Failures sorted by severity, each with parts, numbers, closest points, overlap bbox, rule id.","parameters":{"type":"object","properties":{}}}},
 {"type":"function","function":{"name":"inspect_failure","description":"Detail of one failure: closest points, overlap bbox and centroid, penetration depth along X/Y/Z and mate axes, both port frames, section PNG path.","parameters":{"type":"object","properties":{"index":{"type":"integer"}},"required":["index"]}}},
 {"type":"function","function":{"name":"lookup_standard","description":"same as builder","parameters":{"type":"object","properties":{"table":{"type":"string"},"key":{"type":"string"}},"required":["table","key"]}}},
 {"type":"function","function":{"name":"engcalc","description":"Run a cited engtools calculator (snap-fit beam, Lame press fit, bolt torque).","parameters":{"type":"object","properties":{"name":{"type":"string"},"args":{"type":"object"}},"required":["name","args"]}}},
 {"type":"function","function":{"name":"apply_change_orders","description":"Edit the contract. Policy violations are rejected with a reason. Rebuilds only dirty parts (builder loops run automatically), then re-assembles.","parameters":{"type":"object","properties":{"orders":{"type":"array","items":{"type":"object","properties":{
   "op":{"type":"string","enum":["set_param","move_port","add_clearance","change_fastener","add_fastener","add_interface_feature","add_expected_overlap","set_print_orientation","rebuild_part","split_part","merge_parts","request_child_change"]},
   "target":{"type":"string","description":"param, part.port, mate id, fastener id, part, or child node"},
   "value":{"description":"number, [x,y,z], spec string, recipe name (lip_groove|alignment_pin|boss_insert_m3|cbore_clear|nut_trap|snap_hook_window|lead_in_chamfer), instruction, or nested order"},
   "reason":{"type":"string"},"rule_id":{"type":"string"}},"required":["op","target","value","reason","rule_id"]}}},"required":["orders"]}}},
 {"type":"function","function":{"name":"export","parameters":{"type":"object","properties":{"formats":{"type":"array","items":{"type":"string","enum":["step","fcstd","bom","png","svg","stl","3mf"]}}},"required":["formats"]}}},
 {"type":"function","function":{"name":"finish","description":"status=clean is re-verified by the engine and rejected unless assemble() has 0 overlap and 0 ERROR.","parameters":{"type":"object","properties":{"status":{"type":"string","enum":["clean","needs_owner"]},"summary":{"type":"string"},"options":{"type":"array","items":{"type":"string"},"description":"2-3 lettered owner choices, recommended first"}},"required":["status","summary"]}}}
]
"""

_BUILDER = json.loads(_BUILDER_JSON)
_INTEGRATOR = json.loads(_INTEGRATOR_JSON)


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": properties,
                                                            "required": required}}}


def _lookup() -> dict:
    return copy.deepcopy(_BUILDER[2])


def _engcalc() -> dict:
    return copy.deepcopy(_INTEGRATOR[3])


_PLANNER = [
    _fn("propose_tree", "Submit the project tree as YAML (project.yaml schema). The validator checks R-DEC-1..7, bed "
        "fit, envelope sanity, DFMA answers, the coarse clash gate and that fixed refs exist. Returns "
        "{ok, errors[{rule, where, msg, hint}], warnings}.",
        {"yaml": {"type": "string", "description": "the full project.yaml text"}}, ["yaml"]),
    _lookup(),
    _fn("list_library", "Purchased parts in the catalog, with their ports.",
        {"query": {"type": "string"}}, ["query"]),
    _fn("finalize_tree", "Accept the last proposal. Rejected unless the last propose_tree validated (ok=true).",
        {"rationale": {"type": "string"}}, ["rationale"]),
]

_INTERFACE_DESIGNER = [
    _fn("propose_interfaces", "Submit the interfaces of ONE node as YAML: {node: <node.yaml>, contracts: {<part>: "
        "<contract.yaml>}}. The validator runs I1-I8. Returns {ok, errors[{rule, where, msg, hint}], warnings}.",
        {"node": {"type": "string"}, "yaml": {"type": "string"}}, ["node", "yaml"]),
    _lookup(),
    _engcalc(),
    _fn("finalize_interfaces", "Lock the node's interfaces. Rejected unless the last propose_interfaces for this node "
        "validated (ok=true).", {"node": {"type": "string"}}, ["node"]),
]


def builder_tools() -> list[dict]:
    return copy.deepcopy(_BUILDER)


def integrator_tools() -> list[dict]:
    return copy.deepcopy(_INTEGRATOR)


def planner_tools() -> list[dict]:
    return copy.deepcopy(_PLANNER)


def interface_designer_tools() -> list[dict]:
    return copy.deepcopy(_INTERFACE_DESIGNER)


def tool_names(tools: list[dict]) -> list[str]:
    return [t["function"]["name"] for t in tools]
