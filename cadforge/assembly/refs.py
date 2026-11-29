"""Hand-written reference projects (HARNESS_DESIGN §6.1 P1, §7.3 E1/E3/E5; CAD_RULES §15 C1/C6).

Each writer builds the BODY of every part with CadQuery, stamps the interface features with
cadforge.features.stamp_features (so the references exercise AF-1 exactly like a builder output), and writes the
§3.3.4 file layout: nodes/<n>/node.yaml, parts/<p>/{contract.yaml, part.brep}, project.yaml.

  e1  standoff stack: base 60x40x5 + 4 steel M3x10 standoffs + top plate at z = 15, 8 ISO 4762 M3 screws
      (4 from the top into the standoffs, 4 from below) - 8 contacts, holes 3.4 / bore 2.5
  arm revolute arm (E3-lite): an arm with a running-fit bore on a base post, revolute 0..120 deg; option
      `obstacle=True` puts a block in its path (the A9 negative control)
  press press fit (E5-lite): a steel pin pressed into a block bore with an engine-computed expected overlap
  deck  a parent node: a deck plate carrying a FROZEN E1 child (sub-assembly) on its exported `bottom` datum; with
        `head_pockets=False` the E1 bottom screw heads hit the deck (an overlap across the sub-assembly boundary)
  pcbtray  printed tray + fixed-ref PCB on self-tap bosses with a USB opening (A10/A14)
  insert   lid on a base, one M3 into a CNCK M3x5.7 heat-set insert (grip 4.8 = the AF-2 window -> clean)
  nut      lid on a base with a nut: `through` (plain hole + ISO 4032 on the far face), `trap_bottom` (nut trap
           opening away from the head), `trap_top` (nut trap under the lid)
  stack3   lid / spacer / tapped steel base clamped by ONE screw (an intermediate clamped part)
  chain    two-link revolute chain base -> link1 -> link2 (A6 serial mobility)
  lidtray  the PCB tray plus a lid snapped to its rim with a post `gap` above the USB connector, either FLAT (one
           node) or HIERARCHICAL (the tray frozen as a child, the lid in the parent)

Mutations are keyword arguments, so C1/C6 tests build the known-good reference and its negative controls from one
definition.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import cadquery as cq

from forge_interfaces.cad import Contract, NodeSpec, ProjectTree
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import save_model

from cadforge.features import stamp_features


def _port(t: str, origin, z, x, **kw) -> dict:
    d = {"type": t, "origin": list(map(float, origin)), "z": list(map(float, z)), "x": list(map(float, x))}
    d.update(kw)
    return d


def write_part(layout: ProjectLayout, contract: dict, body: Any, sizes, profile: dict,
               params: dict | None = None) -> list[dict]:
    c = Contract.model_validate(contract)
    shape, tags = stamp_features(body, c, params or {}, profile, sizes=sizes)
    d = layout.part_dir(c.part)
    d.mkdir(parents=True, exist_ok=True)
    save_model(layout.contract(c.part), c)
    shape.exportBrep(str(d / "part.brep"))
    return tags


def write_node(layout: ProjectLayout, name: str, node: dict) -> NodeSpec:
    n = NodeSpec.model_validate(node)
    save_model(layout.node_yaml(name), n)
    return n


# ------------------------------------------------------------------------------------------------ E1
E1_HOLES = [(-24.0, -14.0), (24.0, -14.0), (24.0, 14.0), (-24.0, 14.0)]


def write_e1(root: Path, sizes, profile: dict, *, standoff_offset: dict[int, float] | None = None,
             plate_hole_series: str = "medium", extra_low_standoff: bool = False,
             screw_length: float | None = None, plate_shift: tuple[float, float] = (0.0, 0.0),
             delete_plate_hole: int | None = None, rotate_standoff_deg: dict[int, float] | None = None,
             order: list[str] | None = None, budget: dict | None = None, tilt_seat_deg: float = 0.0,
             name: str = "e1") -> ProjectLayout:
    """E1 standoff stack. Mutations: standoff_offset {i: mm} (2 mm low = -2), extra_low_standoff (CAD_RULES §15
    negative control 1: a 5th standoff 2 mm low on solid base -> 46.73 mm3), screw_length (wrong length),
    plate_shift (hole pattern off), delete_plate_hole (feature deleted), rotate_standoff_deg (about the seat
    normal), tilt_seat_deg (standoff 1 tilted about X: the "part rotated 2 deg" mutation -> A2/A4)."""
    layout = ProjectLayout(Path(root) / name)
    standoff_offset = standoff_offset or {}
    rotate_standoff_deg = rotate_standoff_deg or {}
    # base
    base_ports = {}
    import math
    tilt = math.radians(tilt_seat_deg)
    for i, (x, y) in enumerate(E1_HOLES):
        tz = (0.0, -math.sin(tilt), math.cos(tilt)) if i == 1 else (0.0, 0.0, 1.0)
        base_ports[f"top_{i}"] = _port("face", (x, y, 5), tz, (1, 0, 0))
        base_ports[f"h_{i}"] = _port("hole_clear", (x, y, 0), (0, 0, -1), (1, 0, 0), thread="M3")
    base_ports["bottom"] = _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0))     # exported datum for a parent
    if extra_low_standoff:
        base_ports["top_x"] = _port("face", (-16, -14, 5), (0, 0, 1), (1, 0, 0))
    write_part(layout, {"part": "base", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-30, -20, 0], "max": [30, 20, 5]}, "function": "E1 base plate",
                        "ports": base_ports,
                        "dfma": {"moves_relative": False, "different_material": False,
                                 "separate_for_service": True}},
               cq.Workplane().box(60, 40, 5, centered=(True, True, False)), sizes, profile)
    # standoffs (steel, cnc): M3 tapped through
    so_names = [f"so{i}" for i in range(4)] + (["so_x"] if extra_low_standoff else [])
    for nm in so_names:
        write_part(layout, {"part": nm, "process": "cnc", "material": "steel",
                            "envelope": {"min": [-3, -3, 0], "max": [3, 3, 10]}, "function": "M3x10 standoff",
                            "ports": {"bottom": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                      "top": _port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0)),
                                      "t_bot": _port("hole_tap", (0, 0, 0), (0, 0, -1), (1, 0, 0), thread="M3"),
                                      "t_top": _port("hole_tap", (0, 0, 10), (0, 0, 1), (1, 0, 0), thread="M3")},
                            "dfma": {"moves_relative": False, "different_material": True,
                                     "separate_for_service": False}},
                   cq.Workplane().circle(3).extrude(10), sizes, profile)
    # plate
    px, py = plate_shift
    plate_ports = {}
    for i, (x, y) in enumerate(E1_HOLES):
        plate_ports[f"bot_{i}"] = _port("face", (x, y, 0), (0, 0, -1), (1, 0, 0))
        if delete_plate_hole != i:
            plate_ports[f"h_{i}"] = _port("hole_clear", (x + px, y + py, 5), (0, 0, 1), (1, 0, 0), thread="M3",
                                          series=plate_hole_series)
        else:
            plate_ports[f"h_{i}"] = _port("face", (x + px, y + py, 5), (0, 0, 1), (1, 0, 0))
    write_part(layout, {"part": "plate", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-30, -20, 0], "max": [30, 20, 5]}, "function": "E1 top plate",
                        "ports": plate_ports,
                        "dfma": {"moves_relative": False, "different_material": False,
                                 "separate_for_service": True}},
               cq.Workplane().box(60, 40, 5, centered=(True, True, False)), sizes, profile)
    mates = []
    for i in range(4):
        mates.append({"id": f"m_so{i}", "type": "seat", "a": f"base.top_{i}", "b": f"so{i}.bottom",
                      "offset": standoff_offset.get(i, 0.0), "alpha": rotate_standoff_deg.get(i, 0.0)})
    mates.append({"id": "m_pl0", "type": "seat", "a": "so0.top", "b": "plate.bot_0"})
    for i in (1, 2, 3):
        mates.append({"id": f"m_pl{i}", "type": "seat", "a": f"so{i}.top", "b": f"plate.bot_{i}"})
    fasteners = []
    for i in range(4):
        fasteners.append({"id": f"ft{i}", "spec": "ISO4762-M3", "head_on": f"plate.h_{i}",
                          "thread_in": f"so{i}.t_top", **({"length": screw_length} if screw_length else {})})
        fasteners.append({"id": f"fb{i}", "spec": "ISO4762-M3", "head_on": f"base.h_{i}",
                          "thread_in": f"so{i}.t_bot"})
    if extra_low_standoff:
        mates.append({"id": "m_sox", "type": "seat", "a": "base.top_x", "b": "so_x.bottom", "offset": -2.0})
    parts = ["base"] + so_names + ["plate"]
    default_order = (["base"] + so_names + [f"fb{i}" for i in range(4)] + ["plate"] + [f"ft{i}" for i in range(4)])
    node = {"project": name, "defaults": {"process": "fdm", "material": "PETG", "printer": "default"},
            "parts": parts,
            "assembly": {"ground": "base", "mates": mates, "fasteners": fasteners,
                         "order": order if order is not None else default_order,
                         "insertion_axes": {**{s: [0, 0, -1] for s in so_names}, "plate": [0, 0, -1]}}}
    if budget is not None:
        node["budget"] = {"envelope": budget}
    node["exports"] = {"bottom": "base.bottom"}
    write_node(layout, name, node)
    tree = {"project": name, "root": name, "nodes": {name: {"ground": "base", "members": parts}}}
    save_model(layout.project_yaml, ProjectTree.model_validate(tree))
    return layout


# ------------------------------------------------------------------------------------------------ arm (E3-lite)
def write_arm(root: Path, sizes, profile: dict, *, obstacle: bool = False, fit: str = "running",
              rng: tuple[float, float] = (0.0, 120.0), post_d: float = 6.0, name: str = "arm") -> ProjectLayout:
    """Revolute arm on a base post. Positive pose rotates about -Z (the joint frame's z = -z_a). Mutation post_d
    (post port d and body, the arm bore stays d 6.0 + 2 x gap): the C1 'fit gap wrong' case for FIT-FDM-01."""
    import math
    layout = ProjectLayout(Path(root) / name)
    body = (cq.Workplane().box(80, 80, 5, centered=(True, True, False))
            .union(cq.Workplane().workplane(offset=5).circle(post_d / 2).extrude(10)))
    if obstacle:
        ang = math.radians(-100.0)
        cx, cy = 28 * math.cos(ang), 28 * math.sin(ang)
        body = body.union(cq.Workplane().workplane(offset=5).center(cx, cy).rect(6, 6).extrude(10))
    write_part(layout, {"part": "base", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-40, -40, 0], "max": [40, 40, 15]}, "function": "arm base with post",
                        "ports": {"post": _port("shaft", (0, 0, 5), (0, 0, 1), (1, 0, 0), d=post_d, fit=fit)},
                        "dfma": {"moves_relative": False, "different_material": False,
                                 "separate_for_service": False}},
               body, sizes, profile)
    arm_body = cq.Workplane().center(14, 0).box(40, 10, 5, centered=(True, True, False))
    write_part(layout, {"part": "arm", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-6, -5, 0], "max": [34, 5, 5]}, "function": "swing arm",
                        "ports": {"pivot": _port("bore", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=6.0, fit=fit,
                                                 depth=5.0)},
                        "dfma": {"moves_relative": True, "different_material": False,
                                 "separate_for_service": False}},
               arm_body, sizes, profile)
    node = {"project": name, "parts": ["base", "arm"],
            "assembly": {"ground": "base",
                         "mates": [{"id": "m_hinge", "type": "revolute", "a": "base.post", "b": "arm.pivot",
                                    "range": list(rng)}],
                         "order": ["base", "arm"], "insertion_axes": {"arm": [0, 0, -1]}}}
    write_node(layout, name, node)
    return layout


# ------------------------------------------------------------------------------------------------ press (E5-lite)
def write_press(root: Path, sizes, profile: dict, *, pin_d: float = 8.05, declared_pin_d: float = 8.05,
                declare_expected: bool = True, name: str = "press") -> ProjectLayout:
    """Steel pin (cnc) pressed 10 mm into an 8.000 bore of a steel block (cnc, nominal bore, ISO 286 class as
    metadata). The modelled interference is real (CAD_RULES §13): A1 must equal the analytic volume +-20 %, which
    the engine computes from the DECLARED port diameters (shaft port d = declared_pin_d). Mutation: pin_d != declared.
    """
    layout = ProjectLayout(Path(root) / name)
    write_part(layout, {"part": "block", "process": "cnc", "material": "steel",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 15]}, "function": "bearing block",
                        "ports": {"seat": _port("bore", (0, 0, 15), (0, 0, 1), (1, 0, 0), d=8.0, fit="H7/p6",
                                                depth=10.0)},
                        "dfma": {"moves_relative": False, "different_material": True,
                                 "separate_for_service": False}},
               cq.Workplane().box(30, 30, 15, centered=(True, True, False)), sizes, profile)
    write_part(layout, {"part": "pin", "process": "cnc", "material": "steel",
                        "envelope": {"min": [-5, -5, 0], "max": [5, 5, 20]}, "function": "press pin",
                        "ports": {"end": _port("shaft", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=declared_pin_d,
                                               fit="H7/p6"),
                                  "head": _port("face", (0, 0, 20), (0, 0, 1), (1, 0, 0))},
                        "dfma": {"moves_relative": False, "different_material": True,
                                 "separate_for_service": False}},
               cq.Workplane().circle(pin_d / 2).extrude(20), sizes, profile)
    asm: dict = {"ground": "block",
                 "mates": [{"id": "m_press", "type": "press_fit", "a": "block.seat", "b": "pin.end",
                            "offset": -10.0}],
                 "order": ["block", "pin"], "insertion_axes": {"pin": [0, 0, -1]}}
    if declare_expected:
        asm["expected_overlaps"] = [{"mate": "m_press"}]
    write_node(layout, name, {"project": name, "parts": ["block", "pin"], "assembly": asm})
    return layout


def clone_profile(profile: dict) -> dict:
    return copy.deepcopy(profile)


# ------------------------------------------------------------------------------------------------ deck (hierarchy)
def write_deck(layout: ProjectLayout, sizes, profile: dict, *, child: str = "e1", head_pockets: bool = True,
               mate_type: str = "snap", name: str = "top") -> ProjectLayout:
    """Parent node `name` in the SAME project as the frozen child (call cadforge.export.freeze_node(child) first).
    The deck is 100 x 80 x 5; E1's base clips onto it (a rigid `snap` mate by default - a bare `seat` leaves the
    child with 3 free DOF, which A6 reports), so E1's 4 bottom screw heads (dk 5.5, k 3) need pockets."""
    ports = {"top": _port("face", (0, 0, 5), (0, 0, 1), (1, 0, 0))}
    if head_pockets:
        for i, (x, y) in enumerate(E1_HOLES):
            ports[f"pk_{i}"] = _port("bore", (x, y, 5), (0, 0, 1), (1, 0, 0), d=6.5, fit="slip", depth=4.0)
    write_part(layout, {"part": "deck", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-50, -40, 0], "max": [50, 40, 5]}, "function": "deck plate",
                        "ports": ports,
                        "dfma": {"moves_relative": False, "different_material": False,
                                 "separate_for_service": True}},
               cq.Workplane().box(100, 80, 5, centered=(True, True, False)), sizes, profile)
    write_node(layout, name, {"project": name, "parts": ["deck"], "children": [child],
                              "assembly": {"ground": "deck",
                                           "mates": [{"id": "m_child", "type": mate_type, "a": "deck.top",
                                                      "b": f"{child}.bottom"}],
                                           "order": ["deck", child], "insertion_axes": {child: [0, 0, -1]}}})
    tree = {"project": layout.root.name.replace("_", "-")[:40] or "p", "root": name,
            "nodes": {name: {"ground": "deck", "members": ["deck", child]},
                      child: {"ground": "base", "members": ["base"]}}}
    save_model(layout.project_yaml, ProjectTree.model_validate(tree))
    return layout


# ------------------------------------------------------------------------------------------------ PCB tray (E4-lite)
def write_pcb_tray(root: Path, sizes, profile: dict, *, opening: bool = True, opening_shift: float = 0.0,
                   inner_half_x: float = 38.0, name: str = "pcbtray") -> ProjectLayout:
    """A printed tray holding a fixed-ref PCB `pcb:demo` (60 x 40 x 1.6 board + a 9 x 7.5 x 3.2 USB body that
    overhangs the -X edge by 1 mm) on 4 self-tap bosses with 4 ISO 4762 M3 screws, and a USB opening in the -X
    wall. Mutations: opening=False (A10 blocked keepout), opening_shift (A14 connector off-centre + A10),
    inner_half_x (A14 PCB to wall < 1.0). Self-tap bosses because the draft insert rules leave no valid screw
    length for a heat-set insert stack (see test_insert_golden_length_and_the_zero_width_window)."""
    import json as _json
    from forge_interfaces.pcb import PcbIface
    layout = ProjectLayout(Path(root) / name)
    # --- the PCB fixed reference (board frame: origin = outline centre on the bottom face, +Z component side)
    board = (cq.Workplane().box(60, 40, 1.6, centered=(True, True, False))
             .faces(">Z").workplane().pushPoints([(x, y) for x, y in ((-26, -16), (26, -16), (26, 16), (-26, 16))])
             .hole(3.2))
    usb = cq.Workplane().box(7.5, 9, 3.2, centered=(True, True, False)).translate((-31 + 3.75, 0, 1.6))
    pcb = board.union(usb)
    rdir = layout.refs_dir / "pcb" / "demo"
    rdir.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(pcb.val(), str(rdir / "board.step"), exportType="STEP")
    holes = [(-26, -16), (26, -16), (26, 16), (-26, 16)]
    iface = PcbIface.model_validate({
        "name": "demo", "ref": "pcb:demo", "outline_bbox_mm": [[-30, -20, 0], [30, 20, 1.6]], "thickness_mm": 1.6,
        "mounting_holes": [{"id": f"H{i + 1}", "center": [x, y, 0], "d": 3.2} for i, (x, y) in enumerate(holes)],
        "connectors": [{"ref": "J1", "kind": "usb_c", "center": [-27.25, 0, 3.2], "size": [7.5, 9, 3.2],
                        "facing": [-1, 0, 0]}],
        "ports": {"bottom": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                  **{f"h{i + 1}": _port("hole_clear", (x, y, 1.6), (0, 0, 1), (1, 0, 0), thread="M3")
                     for i, (x, y) in enumerate(holes)},
                  "usb": _port("keepout", (-31, 0, 3.2), (-1, 0, 0), (0, 1, 0), size=(9.0, 3.2), clearance=0.5,
                               depth=15.0)}})
    (rdir / "iface.json").write_text(_json.dumps(iface.model_dump(mode="json", exclude_none=True)), encoding="utf-8")
    # --- the tray
    ox, oy, h = inner_half_x + 2, 30.0, 20.0
    tray = cq.Workplane().box(2 * ox, 2 * oy, h, centered=(True, True, False)).faces(">Z").shell(-2)
    ports = {"pcb_seat": _port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0))}
    for i, (x, y) in enumerate(holes):
        ports[f"s{i + 1}"] = _port("hole_selftap", (x, y, 10), (0, 0, 1), (1, 0, 0), thread="M3", depth=8.0,
                                   boss="auto")
    if opening:
        ports["usb"] = _port("keepout", (-ox, opening_shift, 13.2), (-1, 0, 0), (0, 1, 0), size=(9.0, 3.2),
                             clearance=0.5)
    write_part(layout, {"part": "tray", "process": "fdm", "material": "PETG",
                        "envelope": {"min": [-ox, -oy, 0], "max": [ox, oy, h]}, "function": "PCB tray",
                        "ports": ports,
                        "dfma": {"moves_relative": False, "different_material": False,
                                 "separate_for_service": True}},
               tray, sizes, profile)
    fasteners = [{"id": f"fp{i + 1}", "spec": "ISO4762-M3", "head_on": f"pcb.h{i + 1}", "thread_in": f"tray.s{i + 1}"}
                 for i in range(4)]
    write_node(layout, name, {"project": name, "parts": ["tray"],
                              "fixed_refs": {"pcb": {"ref": "pcb:demo", "step": "refs/pcb/demo/board.step",
                                                     "iface": "refs/pcb/demo/iface.json"}},
                              "assembly": {"ground": "tray",
                                           "mates": [{"id": "m_pcb", "type": "seat", "a": "tray.pcb_seat",
                                                      "b": "pcb.bottom"}],
                                           "nested": [{"part": "pcb", "in": "tray"}],
                                           "fasteners": fasteners,
                                           "order": ["tray", "pcb"] + [f["id"] for f in fasteners],
                                           "insertion_axes": {"pcb": [0, 0, -1]}}})
    return layout


# ------------------------------------------------------------------------------------------------ fastener stacks
_DFMA_SVC = {"moves_relative": False, "different_material": False, "separate_for_service": True}


def _block(h: float, w: float = 30.0) -> Any:
    return cq.Workplane().box(w, w, h, centered=(True, True, False))


def write_insert_stack(root: Path, sizes, profile: dict, *, grip: float = 4.8, name: str = "insert") -> ProjectLayout:
    """A printed lid (grip mm thick, M3 medium clearance hole) seated on a printed base with a CNCK M3x5.7 heat-set
    insert: the stack the intake defaults to. grip 4.8 is the AF-2 window (10 - 4.8 = 5.2 engaged, tip 1.5 above
    the 6.7 bottom); grip 3.0 is the C0 golden case (8 mm, FAST-ENG-01)."""
    layout = ProjectLayout(Path(root) / name)
    write_part(layout, {"part": "base", "process": "fdm", "material": "PETG", "function": "insert base",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 10]},
                        "ports": {"top": _port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0)),
                                  "ins": _port("hole_insert", (0, 0, 10), (0, 0, 1), (1, 0, 0), insert="CNCK-M3x5.7")},
                        "dfma": _DFMA_SVC}, _block(10), sizes, profile)
    write_part(layout, {"part": "lid", "process": "fdm", "material": "PETG", "function": "insert lid",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, grip]},
                        "ports": {"bot": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                  "h": _port("hole_clear", (0, 0, grip), (0, 0, 1), (1, 0, 0), thread="M3")},
                        "dfma": _DFMA_SVC}, _block(grip), sizes, profile)
    write_node(layout, name, {"project": name, "parts": ["base", "lid"],
                              "assembly": {"ground": "base",
                                           "mates": [{"id": "m", "type": "seat", "a": "base.top", "b": "lid.bot"}],
                                           "fasteners": [{"id": "f1", "spec": "ISO4762-M3", "head_on": "lid.h",
                                                          "thread_in": "base.ins", "via": "CNCK-M3x5.7"}],
                                           "order": ["base", "lid", "f1"], "insertion_axes": {"lid": [0, 0, -1]}}})
    return layout


def write_nut_stack(root: Path, sizes, profile: dict, *, mode: str = "through", name: str | None = None
                    ) -> ProjectLayout:
    """A printed 3 mm lid on a printed 10 mm base, one ISO 4762 M3 from the top and an ISO 4032 nut:
    through        plain M3 clearance hole in the base, `via: ISO4032-M3`, thread_in port on the base FAR face
    through_near   the same, but the thread_in port sits on the base TOP face (the engine finds the far face)
    trap_bottom    a nut_trap pocket in the base bottom face (opening away from the head)
    trap_top       a nut_trap pocket in the base top face, under the lid"""
    name = name or f"nut_{mode}"
    layout = ProjectLayout(Path(root) / name)
    ports = {"top": _port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0))}
    fast = {"id": "f1", "spec": "ISO4762-M3", "head_on": "lid.h"}
    if mode == "through":
        ports["hb"] = _port("hole_clear", (0, 0, 0), (0, 0, -1), (1, 0, 0), thread="M3")
        fast.update(thread_in="base.hb", via="ISO4032-M3")
    elif mode == "through_near":
        ports["hb"] = _port("hole_clear", (0, 0, 10), (0, 0, 1), (1, 0, 0), thread="M3")
        fast.update(thread_in="base.hb", via="ISO4032-M3")
    elif mode == "trap_bottom":
        ports["nt"] = _port("nut_trap", (0, 0, 0), (0, 0, -1), (1, 0, 0), thread="M3")
        fast.update(thread_in="base.nt")
    elif mode == "trap_top":
        ports["nt"] = _port("nut_trap", (0, 0, 10), (0, 0, 1), (1, 0, 0), thread="M3")
        fast.update(thread_in="base.nt")
    else:
        raise ValueError(mode)
    write_part(layout, {"part": "base", "process": "fdm", "material": "PETG", "function": "nut base",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 10]}, "ports": ports,
                        "dfma": _DFMA_SVC}, _block(10), sizes, profile)
    write_part(layout, {"part": "lid", "process": "fdm", "material": "PETG", "function": "nut lid",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 3]},
                        "ports": {"bot": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                  "h": _port("hole_clear", (0, 0, 3), (0, 0, 1), (1, 0, 0), thread="M3")},
                        "dfma": _DFMA_SVC}, _block(3), sizes, profile)
    write_node(layout, name, {"project": name, "parts": ["base", "lid"],
                              "assembly": {"ground": "base",
                                           "mates": [{"id": "m", "type": "seat", "a": "base.top", "b": "lid.bot"}],
                                           "fasteners": [fast], "order": ["base", "lid", "f1"],
                                           "insertion_axes": {"lid": [0, 0, -1]}}})
    return layout


def write_stack3(root: Path, sizes, profile: dict, *, spacer_shift: float = 0.0, spacer_port: bool = True,
                 name: str = "stack3") -> ProjectLayout:
    """Printed lid (3) / printed spacer (3) / tapped steel base (10), ONE ISO 4762 M3 through lid and spacer into the
    base (AF-2: 10 mm, 4 engaged). Mutations: spacer_shift (spacer hole off the axis -> A4), spacer_port=False (the
    spacer hole has no port: the screw passes 0.2 from an undeclared neighbour -> A3)."""
    layout = ProjectLayout(Path(root) / name)
    write_part(layout, {"part": "base", "process": "cnc", "material": "steel", "function": "tapped base",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 10]},
                        "ports": {"top": _port("face", (0, 0, 10), (0, 0, 1), (1, 0, 0)),
                                  "t": _port("hole_tap", (0, 0, 10), (0, 0, 1), (1, 0, 0), thread="M3")},
                        "dfma": {**_DFMA_SVC, "different_material": True}}, _block(10), sizes, profile)
    sp_ports = {"bot": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                "top": _port("face", (0, 0, 3), (0, 0, 1), (1, 0, 0))}
    sp_body = _block(3)
    if spacer_port:
        sp_ports["h"] = _port("hole_clear", (spacer_shift, 0, 3), (0, 0, 1), (1, 0, 0), thread="M3")
    else:
        sp_body = sp_body.faces(">Z").workplane().hole(sizes.clearance("M3", "medium"))
    write_part(layout, {"part": "spacer", "process": "fdm", "material": "PETG", "function": "spacer",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 3]}, "ports": sp_ports,
                        "dfma": {**_DFMA_SVC, "different_material": True}}, sp_body, sizes, profile)
    write_part(layout, {"part": "lid", "process": "fdm", "material": "PETG", "function": "lid",
                        "envelope": {"min": [-15, -15, 0], "max": [15, 15, 3]},
                        "ports": {"bot": _port("face", (0, 0, 0), (0, 0, -1), (1, 0, 0)),
                                  "h": _port("hole_clear", (0, 0, 3), (0, 0, 1), (1, 0, 0), thread="M3")},
                        "dfma": _DFMA_SVC}, _block(3), sizes, profile)
    write_node(layout, name, {"project": name, "parts": ["base", "spacer", "lid"],
                              "assembly": {"ground": "base",
                                           "mates": [{"id": "m1", "type": "seat", "a": "base.top", "b": "spacer.bot"},
                                                     {"id": "m2", "type": "seat", "a": "spacer.top", "b": "lid.bot"}],
                                           "fasteners": [{"id": "f1", "spec": "ISO4762-M3", "head_on": "lid.h",
                                                          "thread_in": "base.t"}],
                                           "order": ["base", "spacer", "lid", "f1"],
                                           "insertion_axes": {"spacer": [0, 0, -1], "lid": [0, 0, -1]}}})
    return layout


# ------------------------------------------------------------------------------------------------ two-link chain
def write_chain(root: Path, sizes, profile: dict, *, name: str = "chain") -> ProjectLayout:
    """base -> link1 (revolute h1 about z at the origin) -> link2 (revolute h2 about z at x = 30): mobility 2 with 2
    declared motions (A6 must not call the serial chain contradictory)."""
    layout = ProjectLayout(Path(root) / name)
    dfma = {"moves_relative": True, "different_material": False, "separate_for_service": False}
    base = _block(5, 120).union(cq.Workplane().workplane(offset=5).circle(3).extrude(10))
    write_part(layout, {"part": "base", "process": "fdm", "material": "PETG", "function": "chain base",
                        "envelope": {"min": [-60, -60, 0], "max": [60, 60, 15]},
                        "ports": {"post": _port("shaft", (0, 0, 5), (0, 0, 1), (1, 0, 0), d=6.0, fit="running")},
                        "dfma": {**dfma, "moves_relative": False}}, base, sizes, profile)
    l1 = (cq.Workplane().center(15, 0).box(42, 10, 5, centered=(True, True, False))
          .union(cq.Workplane().workplane(offset=5).center(30, 0).circle(3).extrude(6)))
    write_part(layout, {"part": "link1", "process": "fdm", "material": "PETG", "function": "link 1",
                        "envelope": {"min": [-6, -5, 0], "max": [36, 5, 11]},
                        "ports": {"pivot": _port("bore", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=6.0, fit="running",
                                                 depth=5.0),
                                  "post": _port("shaft", (30, 0, 5), (0, 0, 1), (1, 0, 0), d=6.0, fit="running")},
                        "dfma": dfma}, l1, sizes, profile)
    write_part(layout, {"part": "link2", "process": "fdm", "material": "PETG", "function": "link 2",
                        "envelope": {"min": [-6, -5, 0], "max": [34, 5, 5]},
                        "ports": {"pivot": _port("bore", (0, 0, 0), (0, 0, -1), (1, 0, 0), d=6.0, fit="running",
                                                 depth=5.0)},
                        "dfma": dfma}, cq.Workplane().center(14, 0).box(40, 10, 5, centered=(True, True, False)),
               sizes, profile)
    write_node(layout, name, {"project": name, "parts": ["base", "link1", "link2"],
                              "assembly": {"ground": "base",
                                           "mates": [{"id": "h1", "type": "revolute", "a": "base.post",
                                                      "b": "link1.pivot", "range": [0, 30]},
                                                     {"id": "h2", "type": "revolute", "a": "link1.post",
                                                      "b": "link2.pivot", "range": [0, 30]}],
                                           "order": ["base", "link1", "link2"],
                                           "insertion_axes": {"link1": [0, 0, -1], "link2": [0, 0, -1]}}})
    return layout


# ------------------------------------------------------------------------------------------------ lidded PCB tray
def write_lidded_tray(root: Path, sizes, profile: dict, *, gap: float = 1.5, process: str = "fdm",
                      material: str = "PETG", hierarchical: bool = False, skirt: bool = False,
                      name: str = "lidtray") -> ProjectLayout:
    """The PCB tray plus a lid snapped onto the tray rim (NOT mated to the PCB) whose post ends `gap` above the USB
    connector top (z 14.8 in the tray frame). FLAT: tray, PCB and lid in one node `name`. HIERARCHICAL: the tray
    node `name`_elec is frozen first (call cadforge.export.freeze_node on it) and the lid sits in the parent
    `name`. Identical geometry, so both must give the same verdict across the sub-assembly boundary. Mutation
    skirt: a lid flange 0.5 outside the -X wall that covers the USB opening (A10: the PCB connector keepout and the
    tray opening keepout are entered)."""
    from forge_interfaces.yamlio import load_model
    elec = f"{name}_elec" if hierarchical else name
    layout = write_pcb_tray(root, sizes, profile, name=name)
    c = load_model(layout.contract("tray"), Contract)
    c.ports["rim"] = c.ports["pcb_seat"].model_copy(update={"origin": (0.0, 29.0, 20.0)})   # top of the +Y wall
    save_model(layout.contract("tray"), c)
    h = 20.0 - (14.8 + gap)            # post length below the lid bottom (lid bottom = tray rim at z 20)
    body = (cq.Workplane().box(84, 64, 2, centered=(True, True, False))
            .union(cq.Workplane().center(-27, 0).rect(4, 4).extrude(-h)))
    if skirt:                          # x -42 .. -40.5 (0.5 off the tray wall), y +-10, down to tray z 8
        body = body.union(cq.Workplane().center(-41.25, 0).rect(1.5, 20).extrude(-12))
    write_part(layout, {"part": "lid", "process": process, "material": material, "function": "tray lid",
                        "envelope": {"min": [-42, -32, -12 if skirt else -h], "max": [42, 32, 2]},
                        "ports": {"bot": _port("face", (0, 29, 0), (0, 0, -1), (1, 0, 0))},
                        "dfma": {**_DFMA_SVC, "different_material": process != "fdm"}}, body, sizes, profile)
    n = load_model(layout.node_yaml(name), NodeSpec).model_dump(mode="json", by_alias=True, exclude_none=True)
    if not hierarchical:
        n["parts"] = ["tray", "lid"]
        n["assembly"]["mates"].append({"id": "m_lid", "type": "snap", "a": "tray.rim", "b": "lid.bot"})
        n["assembly"]["order"] = n["assembly"]["order"] + ["lid"]
        write_node(layout, name, n)
        return layout
    n["project"] = elec
    n["exports"] = {"rim": "tray.rim"}
    write_node(layout, elec, n)
    save_model(layout.project_yaml, ProjectTree.model_validate(
        {"project": name.replace("_", "-"), "root": name,
         "nodes": {name: {"ground": "lid", "members": ["lid", elec]}, elec: {"ground": "tray", "members": ["tray"]}}}))
    write_node(layout, name, {"project": name, "parts": ["lid"], "children": [elec],
                              "assembly": {"ground": "lid",
                                           "mates": [{"id": "m_child", "type": "snap", "a": "lid.bot",
                                                      "b": f"{elec}.rim"}],
                                           "order": ["lid", elec], "insertion_axes": {elec: [0, 0, 1]}}})
    return layout
