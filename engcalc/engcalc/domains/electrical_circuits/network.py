"""Linear network solvers (modified nodal analysis): DC (R, V, I) and single-frequency AC (R, L, C, V, I).

Netlist format (one element per line, or lines separated by ';'):
    <name> <node1> <node2> <value WITH unit>
    R1 in out 4.7 kohm        resistor
    V1 in 0 12 V              voltage source: V(node1) - V(node2) = value
    I1 0 out 2 mA             current source: the current flows from node1 THROUGH the source to node2
    L1 a b 10 mH ; C1 b 0 100 nF       (AC solver only)
    V1 in 0 1 V @ 30 deg      (AC solver only: amplitude @ phase)
Ground is node 0 (also 'gnd' / 'ground', in any letter case: GND, Ground, ...). Lines starting with '*' or
'#' are comments.
"""
from __future__ import annotations

import cmath
import math
import re

from engcalc.core import Golden, Input, InputError, Output, RangeError, calculator, convert_to

from . import _refs as R

_GROUND = {"0", "gnd", "ground"}          # compared case-insensitively
_UNITS = {"R": "ohm", "V": "V", "I": "A", "L": "H", "C": "F"}
_MAX_ELEMENTS = 300
_FORMAT_FIX = ("write one element per line (or separate lines with ';') as '<name> <node1> <node2> <value with "
               "unit>', e.g. 'R1 in out 4.7 kohm', 'V1 in 0 12 V', 'I1 0 out 2 mA'; ground is node 0 (or 'gnd' / "
               "'ground' in any letter case)")


def _parse(netlist: str, ac: bool) -> list[dict]:
    allowed = "RVILC" if ac else "RVI"
    elems: list[dict] = []
    seen: set[str] = set()
    for raw in re.split(r"[;\n]", netlist):
        line = raw.strip()
        if not line or line.startswith(("*", "#", "//")):
            continue
        tok = line.split()
        if len(tok) < 4:
            raise InputError(f"netlist line {line!r}: expected '<name> <node1> <node2> <value with unit>'",
                             fix=_FORMAT_FIX, field="netlist")
        name, n1, n2 = tok[0], tok[1], tok[2]
        kind = name[0].upper()
        if kind not in allowed:
            what = ("R (resistor), V (voltage source), I (current source)" if not ac else
                    "R, L, C, V (voltage source), I (current source)")
            extra = "" if ac else "; capacitors and inductors need the AC solver (ac_network_solver)"
            raise InputError(f"netlist line {line!r}: element {name!r} has unknown type {kind!r}",
                             fix=f"element names must start with {what}{extra}", field="netlist")
        if name.lower() in seen:
            raise InputError(f"netlist: element name {name!r} is used twice", fix="give every element a unique "
                             "name", field="netlist")
        seen.add(name.lower())
        n1 = "0" if n1.lower() in _GROUND else n1
        n2 = "0" if n2.lower() in _GROUND else n2
        if n1 == n2:
            raise InputError(f"netlist line {line!r}: both terminals are on node {n1!r}",
                             fix="an element must connect two different nodes", field="netlist")
        text = " ".join(tok[3:])
        phase = 0.0
        if "@" in text:
            if not (ac and kind in "VI"):
                raise InputError(f"netlist line {line!r}: '@ phase' is only allowed on AC sources",
                                 fix="remove the '@ ...' part", field="netlist")
            text, ph = text.split("@", 1)
            phase = convert_to(ph.strip(), "deg", policy="strict", name=f"{name} phase").value
        val = convert_to(text.strip(), _UNITS[kind], policy="strict", name=name).value
        if kind in "RLC" and not val > 0:
            raise RangeError(f"netlist element {name}: value must be > 0, got {val:g} {_UNITS[kind]}",
                             fix="use a positive value; model a short circuit with a 0 V voltage source",
                             field="netlist")
        elems.append({"name": name, "kind": kind, "n1": n1, "n2": n2, "value": val, "phase": phase})
        if len(elems) > _MAX_ELEMENTS:
            raise InputError(f"netlist: more than {_MAX_ELEMENTS} elements", field="netlist")
    if not elems:
        raise InputError("netlist is empty", fix=_FORMAT_FIX, field="netlist")
    if not any(e["kind"] in "VI" for e in elems):
        raise InputError("netlist has no source (V or I)", fix="add a voltage or current source", field="netlist")
    return elems


def _check_topology(elems: list[dict], nodes: list[str]) -> None:
    parent: dict[str, str] = {n: n for n in nodes + ["0"]}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in elems:
        if e["kind"] != "I":
            parent[find(e["n1"])] = find(e["n2"])
    floating = [n for n in nodes if find(n) != find("0")]
    if floating:
        raise RangeError(f"node(s) {', '.join(floating)} have no path to ground through R, L, C or V elements "
                         "(a floating node or a node fed only by current sources)",
                         fix="connect every node to ground (node 0, 'gnd' or 'ground' in any letter case) through "
                             "some element, e.g. add a large resistor",
                         field="netlist")
    vpar: dict[str, str] = {n: n for n in nodes + ["0"]}

    def vfind(x: str) -> str:
        while vpar[x] != x:
            vpar[x] = vpar[vpar[x]]
            x = vpar[x]
        return x
    for e in elems:
        if e["kind"] == "V":
            a, b = vfind(e["n1"]), vfind(e["n2"])
            if a == b:
                raise RangeError(f"voltage source {e['name']} closes a loop of voltage sources (over-determined "
                                 "or contradictory)", fix="remove one source of the loop or add a series "
                                 "resistor", field="netlist")
            vpar[a] = b


def _solve(a: list[list], b: list) -> list:
    """Gaussian elimination with partial pivoting (real or complex)."""
    n = len(b)
    scale = max((abs(x) for row in a for x in row), default=0.0) or 1.0
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) <= 1e-13 * scale:
            raise RangeError("the network equations are singular (floating sub-circuit, or a cut set made only "
                             "of current sources, or an LC branch exactly at resonance with no resistance)",
                             fix="check the netlist connections; add resistance where an ideal element "
                                 "leaves a node undefined", field="netlist")
        a[col], a[piv] = a[piv], a[col]
        b[col], b[piv] = b[piv], b[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            if f:
                for k in range(col, n):
                    a[r][k] -= f * a[col][k]
                b[r] -= f * b[col]
    x = [0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (b[r] - sum(a[r][k] * x[k] for k in range(r + 1, n))) / a[r][r]
    return x


def _mna(elems: list[dict], omega: float | None):
    """Returns (nodes, node voltages, element currents n1->n2) as real (DC) or complex (AC) numbers."""
    nodes: list[str] = []
    for e in elems:
        for n in (e["n1"], e["n2"]):
            if n != "0" and n not in nodes:
                nodes.append(n)
    _check_topology(elems, nodes)
    idx = {n: i for i, n in enumerate(nodes)}
    vsrc = [e for e in elems if e["kind"] == "V"]
    size = len(nodes) + len(vsrc)
    zero = 0j if omega is not None else 0.0
    a = [[zero] * size for _ in range(size)]
    rhs = [zero] * size

    def adm(e: dict):
        if e["kind"] == "R":
            return 1.0 / e["value"]
        if e["kind"] == "L":
            return 1.0 / (1j * omega * e["value"])
        return 1j * omega * e["value"]

    def src(e: dict):
        if omega is None:
            return e["value"]
        return cmath.rect(e["value"], math.radians(e["phase"]))

    for e in elems:
        i, j = idx.get(e["n1"]), idx.get(e["n2"])
        if e["kind"] in "RLC":
            y = adm(e)
            if i is not None:
                a[i][i] += y
            if j is not None:
                a[j][j] += y
            if i is not None and j is not None:
                a[i][j] -= y
                a[j][i] -= y
        elif e["kind"] == "I":
            s = src(e)
            if i is not None:
                rhs[i] -= s
            if j is not None:
                rhs[j] += s
    for k, e in enumerate(vsrc):
        row = len(nodes) + k
        i, j = idx.get(e["n1"]), idx.get(e["n2"])
        if i is not None:
            a[i][row] += 1
            a[row][i] += 1
        if j is not None:
            a[j][row] -= 1
            a[row][j] -= 1
        rhs[row] = src(e)
    x = _solve(a, rhs)
    volt = {n: x[idx[n]] for n in nodes}
    volt["0"] = zero
    currents = []
    k = 0
    for e in elems:
        vd = volt[e["n1"]] - volt[e["n2"]]
        if e["kind"] in "RLC":
            currents.append(vd * adm(e))
        elif e["kind"] == "I":
            currents.append(src(e))
        else:
            currents.append(x[len(nodes) + k])
            k += 1
    return nodes, volt, currents


def _phase_deg(z: complex, ref: float) -> float:
    return 0.0 if abs(z) <= 1e-12 * ref else math.degrees(cmath.phase(z))


_NETLIST_DESC = ("netlist, one element per line or separated by ';': '<name> <node1> <node2> <value with unit>'. "
                 "R = resistor, V = voltage source (V(node1) - V(node2) = value), I = current source (current "
                 "flows from node1 through the source to node2). Ground = node 0 (or 'gnd' / 'ground', any letter case). "
                 "Example: "
                 "'V1 in 0 12 V; R1 in out 10 kohm; R2 out 0 5 kohm'")


@calculator(
    id="dc_network_solver",
    title="DC circuit solver: node voltages and branch currents of a resistor network",
    description="Solves any linear DC network of resistors, independent voltage sources and current sources "
                "(modified nodal analysis: KCL at every node). Returns every node voltage and every element's "
                "current and absorbed power. Use it for loaded dividers, bridges, ladders, multi-source "
                "superposition problems, LED/sensor networks and Kirchhoff exercises.",
    inputs=[Input("netlist", "text", _NETLIST_DESC)],
    outputs=[Output("nodes", "text", "node names (ground 0 excluded), in order of first appearance", many=True),
             Output("node_voltages", "V", "voltage of each node relative to ground, same order as nodes",
                    many=True),
             Output("elements", "text", "element names in netlist order", many=True),
             Output("element_currents", "A", "current through each element from its node1 to its node2",
                    many=True),
             Output("element_powers", "W", "power absorbed by each element (negative = delivering power)",
                    many=True),
             Output("power_from_sources", "W", "net power delivered by all sources (= power in resistors)")],
    formula=["KCL at every non-ground node: sum of element currents leaving the node = 0",
             "resistor: I = (V1 - V2)/R; voltage source: V1 - V2 = E (its current is an extra unknown); "
             "current source: fixed I from node1 to node2",
             "solve the linear system G*x = b (Gaussian elimination with partial pivoting)",
             "absorbed power P = (V1 - V2) * I(node1 -> node2)"],
    assumptions=["linear, time-invariant, ideal elements", "DC steady state",
                 "every node has a path to ground through R or V elements"],
    citations=[R.NODE_VOLTAGE, R.SUPERPOSITION],
    confidence="high",
    tags=["circuit solver", "nodal analysis", "kirchhoff", "kcl", "kvl", "node voltage", "netlist", "mesh",
          "superposition", "resistor network", "spice", "dc analysis"],
    golden=[
        Golden({"netlist": "V1 in 0 12 V; R1 in out 10 kohm; R2 out 0 5 kohm"},
               {"nodes": ["in", "out"], "node_voltages": [12.0, 4.0], "elements": ["V1", "R1", "R2"],
                "element_currents": [-0.8e-3, 0.8e-3, 0.8e-3], "element_powers": [-9.6e-3, 6.4e-3, 3.2e-3],
                "power_from_sources": 9.6e-3}, rel_tol=1e-9,
               source="hand: I = 12/(10k + 5k) = 0.8 mA; V(out) = 0.8e-3*5000 = 4 V; P_R1 = 8*0.8e-3 = 6.4 mW; "
                      "P_R2 = 4*0.8e-3 = 3.2 mW; source delivers 12*0.8e-3 = 9.6 mW", kind="hand"),
        Golden({"netlist": "V1 a 0 10 V\nR1 a b 2 ohm\nR2 b 0 4 ohm\nR3 b c 2 ohm\nV2 c 0 5 V"},
               {"nodes": ["a", "b", "c"], "node_voltages": [10.0, 6.0, 5.0],
                "element_currents": [-2.0, 2.0, 1.5, 0.5, 0.5], "element_powers": [-20.0, 8.0, 9.0, 0.5, 2.5],
                "power_from_sources": 17.5}, rel_tol=1e-9,
               source="hand: KCL at b: (10 - Vb)/2 + (5 - Vb)/2 = Vb/4 -> 7.5 = 1.25 Vb -> Vb = 6 V; I_R1 = 2 A, "
                      "I_R2 = 1.5 A, I_R3 = 0.5 A into V2; P: -20, 8, 9, 0.5, 2.5 W; net from sources = 20 - 2.5 "
                      "= 17.5 W", kind="hand"),
        Golden({"netlist": "I1 0 a 2 mA; R1 a 0 1 kohm"},
               {"node_voltages": [2.0], "element_currents": [2e-3, 2e-3], "element_powers": [-4e-3, 4e-3]},
               rel_tol=1e-9,
               source="hand: 2 mA flows from 0 through I1 into node a; V(a) = 2e-3*1000 = 2 V; P_R = 2*2e-3 = 4 mW",
               kind="hand"),
        Golden({"netlist": "V1 in GROUND 5 V; R1 in Ground 1 kohm"},
               {"nodes": ["in"], "node_voltages": [5.0], "element_currents": [-5e-3, 5e-3]}, rel_tol=1e-9,
               source="hand: 'GROUND' / 'Ground' = node 0 (case-insensitive); I = 5/1000 = 5 mA", kind="hand"),
        Golden({"netlist": "V1 a 0 5 V; R1 b c 1 kohm"}, raises="RangeError",
               source="nodes b and c are floating -> refused", kind="hand"),
        Golden({"netlist": "V1 a 0 5 V; R1 a 0 1k"}, raises="UnitError",
               source="'1k' has no unit ('k' is only a prefix) -> refused with a fix", kind="hand"),
        Golden({"netlist": "V1 a 0 5 V; V2 a 0 3 V"}, raises="RangeError",
               source="two voltage sources in parallel form a loop -> refused", kind="hand"),
    ],
)
def dc_network_solver(netlist):
    elems = _parse(netlist, ac=False)
    nodes, volt, cur = _mna(elems, None)
    powers = [(volt[e["n1"]] - volt[e["n2"]]) * i for e, i in zip(elems, cur)]
    p_src = -sum(p for e, p in zip(elems, powers) if e["kind"] in "VI")
    return {"nodes": nodes, "node_voltages": [volt[n] for n in nodes], "elements": [e["name"] for e in elems],
            "element_currents": cur, "element_powers": powers, "power_from_sources": p_src}


@calculator(
    id="ac_network_solver",
    title="AC circuit solver at one frequency: phasor node voltages and currents (R, L, C)",
    description="Sinusoidal steady-state (phasor) solution of a linear network of resistors, inductors, "
                "capacitors and AC voltage/current sources at one frequency (modified nodal analysis). Returns "
                "the magnitude and phase of every node voltage and element current. Use it to check filters, "
                "dividers with capacitors, resonant circuits and impedance networks.",
    inputs=[Input("netlist", "text", _NETLIST_DESC.replace("R = resistor", "R = resistor, L = inductor, "
                                                           "C = capacitor") +
                  "; an AC source may carry a phase: 'V1 in 0 1 V @ 30 deg'"),
            Input("frequency", "Hz", "source frequency (all sources share it)", gt=0)],
    outputs=[Output("nodes", "text", "node names (ground 0 excluded), in order of first appearance", many=True),
             Output("node_voltage_magnitudes", "V", "magnitude of each node voltage (same amplitude convention "
                                                    "as the sources: peak or RMS)", many=True),
             Output("node_voltage_phases", "deg", "phase of each node voltage", many=True),
             Output("elements", "text", "element names in netlist order", many=True),
             Output("element_current_magnitudes", "A", "magnitude of each element current (node1 -> node2)",
                    many=True),
             Output("element_current_phases", "deg", "phase of each element current (node1 -> node2)",
                    many=True)],
    formula=["Z_R = R, Z_L = j*w*L, Z_C = 1/(j*w*C), w = 2*pi*f",
             "KCL with complex admittances at every node; voltage sources add their current as an unknown",
             "solve the complex linear system (Gaussian elimination with partial pivoting)"],
    assumptions=["linear, time-invariant, ideal elements", "sinusoidal steady state, all sources at the same "
                 "frequency", "source amplitudes and results use the same convention (peak or RMS)"],
    citations=[R.NODE_VOLTAGE, R.PHASOR_Z],
    confidence="high",
    tags=["ac analysis", "phasor", "circuit solver", "impedance", "filter check", "frequency response",
          "netlist", "magnitude", "phase", "spice"],
    golden=[
        Golden({"netlist": "V1 in 0 1 V; R1 in out 1 kohm; C1 out 0 159.1549431 nF", "frequency": "1 kHz"},
               {"nodes": ["in", "out"], "node_voltage_magnitudes": [1.0, 0.7071067811865476],
                "node_voltage_phases": [0.0, -45.0],
                "element_current_magnitudes": [7.071067811865476e-4] * 3,
                "element_current_phases": [-135.0, 45.0, 45.0]}, rel_tol=1e-8, abs_tol=1e-9,
               source="hand: C = 1/(2*pi*1000*1000) so w*R*C = 1; H = 1/(1 + j) -> |H| = 1/sqrt(2) = 0.70711, "
                      "phase -45 deg; I = 1/(1000*(1 - j)) -> |I| = 0.70711 mA at +45 deg; source current "
                      "(node1 -> node2) = -I -> -135 deg", kind="hand"),
        Golden({"netlist": "V1 a 0 1 V; C1 a b 1 uF; C2 b 0 1 uF", "frequency": "1 kHz"},
               {"node_voltage_magnitudes": [1.0, 0.5], "node_voltage_phases": [0.0, 0.0],
                "element_current_magnitudes": [3.141592653589793e-3] * 3,
                "element_current_phases": [-90.0, 90.0, 90.0]}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: equal capacitors -> V(b) = 0.5 V; I = 0.5*j*2*pi*1000*1e-6 = j*3.14159 mA (+90 deg); "
                      "source current node1 -> node2 = -I (-90 deg)", kind="hand"),
        Golden({"netlist": "V1 a 0 1 V; R1 a b 1 kohm; C1 b 0 1 uF", "frequency": "0 Hz"}, raises="RangeError",
               source="frequency must be > 0 (use dc_network_solver for DC)", kind="hand"),
    ],
)
def ac_network_solver(netlist, frequency):
    elems = _parse(netlist, ac=True)
    nodes, volt, cur = _mna(elems, 2.0 * math.pi * frequency)
    vref = max((abs(v) for v in volt.values()), default=0.0) or 1.0
    iref = max((abs(i) for i in cur), default=0.0) or 1.0
    return {"nodes": nodes,
            "node_voltage_magnitudes": [abs(volt[n]) for n in nodes],
            "node_voltage_phases": [_phase_deg(volt[n], vref) for n in nodes],
            "elements": [e["name"] for e in elems],
            "element_current_magnitudes": [abs(i) for i in cur],
            "element_current_phases": [_phase_deg(i, iref) for i in cur]}
