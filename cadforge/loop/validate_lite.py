"""Phase-1 fallbacks for the plan-time validators while cadforge.validate (P1/P3 core) is a stub. They run the
cheap cross-reference subset and say what they skip; the planner / interface-designer loops record which validator
accepted a proposal ('core' or 'lite'). Rule ids: R-DEC-1..7, I1..I8, plan-time ASM-ENV-01, FDM-BED-01 (U -> WARN),
PLAN-SCHEMA-01 (YAML/schema errors, harness id).

Lite tree checks: R-DEC-1 (<= 8 members), ground is a member part, members exist, every member has a budget (R-DEC-6
WARN), plan-time ASM-ENV-01 (unmated, un-nested sibling budgets must not overlap), adjacency/nested names exist,
R-DEC-3 merge candidates (WARN), bed fit of part envelopes (U -> WARN), fixed refs known (WARN while the catalog is
empty). NOT evaluated: print orientation support analysis, R-DEC-2 split triggers beyond bed fit.
Lite interface checks: I1 port/mate type compatibility, I2 ports inside the envelope, I6 one owner per shared param
and both sides reference it, I7 mate graph connected from ground, references exist. NOT evaluated: I3, I4, I5, I8."""
from __future__ import annotations

from forge_interfaces.cad import Contract, MateType, NodeSpec, PortType, ProjectTree
from forge_interfaces.findings import Conf, Finding, Level, Severity, ValidationResult

TREE_NOT_EVALUATED = ["R-DEC-2 (support-free orientation, material/motion/service splits)", "print orientation"]
IFACE_NOT_EVALUATED = ["I3 (fastener lengths)", "I4 (table sizes)", "I5 (edge ligament)", "I8 (envelope clash and "
                       "insertion sweep)"]


def _f(rule: str, msg: str, where: list[str], sev: Severity = Severity.ERROR, hint: str | None = None,
       conf: Conf = Conf.D) -> Finding:
    if conf is Conf.U and sev is Severity.ERROR:
        sev = Severity.WARN
    return Finding(rule=rule, severity=sev, src=["harness"], conf=conf, level=Level.plan, targets=where, msg=msg,
                   fix_hint=hint)


def validate_tree_lite(tree: ProjectTree, profile: dict | None = None, known_refs: set[str] | None = None
                       ) -> ValidationResult:
    F: list[Finding] = []
    parts, nodes, refs = set(tree.parts), set(tree.nodes), set(tree.fixed_refs)
    if tree.root not in tree.nodes:
        F.append(_f("R-DEC-1", f"root {tree.root!r} is not a node", [tree.root], hint=f"nodes: {sorted(nodes)}"))
    placed: dict[str, str] = {}
    for n, tn in tree.nodes.items():
        if len(tn.members) > 8:
            F.append(_f("R-DEC-1", f"node {n} has {len(tn.members)} members (max 8)", [n],
                        hint="group members into sub-assemblies with their own ground"))
        for m in tn.members:
            if m not in parts | nodes | refs:
                F.append(_f("R-DEC-1", f"member {m!r} of {n} is not a part, node or fixed ref", [n, m]))
            if m in parts:
                if m in placed:
                    F.append(_f("R-DEC-1", f"part {m} is a member of both {placed[m]} and {n}", [m]))
                placed[m] = n
        if tn.ground not in tn.members or tn.ground not in parts:
            F.append(_f("R-DEC-1", f"ground {tn.ground!r} of {n} must be one of its member PARTS", [n],
                        hint="choose the base part as ground"))
        for m in tn.members:
            if m not in tn.budgets:
                F.append(_f("R-DEC-6", f"member {m} of {n} has no envelope budget", [n, m], Severity.WARN))
        for b in tn.budgets:
            if b not in tn.members:
                F.append(_f("R-DEC-6", f"budget for {b} which is not a member of {n}", [n, b]))
        adj = {frozenset((a.a, a.b)) for a in tn.adjacencies}
        for a in tn.adjacencies:
            for x in (a.a, a.b):
                if x not in tn.members:
                    F.append(_f("R-DEC-4", f"adjacency {a.a}-{a.b}: {x} is not a member of {n}", [n, x]))
        nested = {frozenset((x.part, x.in_)) for x in tn.nested}
        for x in tn.nested:
            for y in (x.part, x.in_):
                if y not in tn.members:
                    F.append(_f("R-DEC-6", f"nested {x.part} in {x.in_}: {y} is not a member of {n}", [n, y]))
        names = sorted(tn.budgets)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if frozenset((a, b)) in adj or frozenset((a, b)) in nested:
                    continue
                if tn.budgets[a].overlaps(tn.budgets[b]):
                    F.append(_f("ASM-ENV-01", f"budgets of {a} and {b} overlap in {n} (unmated, not nested)",
                                [a, b], hint="separate the budgets, declare an adjacency, or declare nested_in"))
        for g in tn.functional_gaps:
            for y in g.between:
                if y not in tn.members:
                    F.append(_f("R-DEC-7", f"functional gap {g.id}: {y} is not a member of {n}", [n, y]))
    for p, tp in tree.parts.items():
        if p not in placed:
            F.append(_f("R-DEC-1", f"part {p} is not a member of any node", [p]))
        d = tp.dfma
        if not (d.moves_relative or d.different_material or d.separate_for_service):
            F.append(_f("R-DEC-3", f"{p}: all three DFMA answers are no - merge candidate", [p], Severity.WARN))
        bv = (profile or {}).get("build_volume")
        if bv and tp.process.value == "fdm":
            size = sorted(tp.envelope.size) if hasattr(tp.envelope, "size") else []
            if size and any(s > lim for s, lim in zip(size, sorted(bv))):
                F.append(_f("FDM-BED-01", f"{p} envelope {list(tp.envelope.size)} exceeds the bed {bv}", [p],
                            conf=Conf.U, hint="split the part (R-DEC-2)"))
    for local, ref in tree.fixed_refs.items():
        if known_refs is None:
            F.append(_f("R-DEC-5", f"fixed ref {local}={ref} not checked: the catalog is not available", [local],
                        Severity.WARN))
        elif ref not in known_refs:
            F.append(_f("R-DEC-5", f"fixed ref {local}={ref} is not in the catalog / refs", [local],
                        hint=f"known: {sorted(known_refs)[:10]}"))
    return ValidationResult(findings=F)


_I1 = {
    MateType.face_to_face: ({PortType.face}, {PortType.face}),
    MateType.seat: ({PortType.face}, {PortType.face}),
    MateType.coaxial: ({PortType.hole_clear, PortType.shaft, PortType.bore, PortType.boss},
                       {PortType.hole_tap, PortType.hole_insert, PortType.hole_selftap, PortType.bore,
                        PortType.hole_clear, PortType.shaft, PortType.boss}),
    MateType.fit: ({PortType.lip, PortType.shaft, PortType.bore, PortType.groove},
                   {PortType.groove, PortType.bore, PortType.shaft, PortType.lip}),
    MateType.press_fit: ({PortType.shaft, PortType.bore}, {PortType.bore, PortType.shaft}),
    MateType.revolute: ({PortType.shaft, PortType.bore, PortType.hole_clear},
                        {PortType.bore, PortType.shaft, PortType.hole_clear}),
    MateType.slider: ({PortType.shaft, PortType.bore, PortType.face}, {PortType.bore, PortType.shaft, PortType.face}),
    MateType.snap: ({PortType.snap_hook, PortType.snap_window}, {PortType.snap_window, PortType.snap_hook}),
    MateType.fastened: ({PortType.hole_clear, PortType.cbore, PortType.csk},
                        {PortType.hole_tap, PortType.hole_insert, PortType.hole_selftap, PortType.nut_trap}),
}


def validate_interfaces_lite(node: NodeSpec, contracts: dict[str, Contract], node_name: str | None = None
                             ) -> ValidationResult:
    F: list[Finding] = []
    ports = {p: c.ports for p, c in contracts.items()}
    members = set(node.parts) | set(node.fixed_refs) | set(node.children)

    def port_of(ref: str):
        part, _, port = ref.partition(".")
        if part not in members:
            return None, f"{part} is not a part/fixed ref/child of this node"
        if part in ports:
            if port not in ports[part]:
                return None, f"{part} has no port {port!r} (ports: {sorted(ports[part])})"
            return ports[part][port], None
        return "external", None

    for p in node.parts:
        if p not in contracts:
            F.append(_f("I2", f"part {p} has no contract", [p]))
    for m in node.assembly.mates:
        pa, ea = port_of(m.a)
        pb, eb = port_of(m.b)
        for ref, err in ((m.a, ea), (m.b, eb)):
            if err:
                F.append(_f("I1", f"mate {m.id}: {err}", [m.id, ref]))
        if pa is None or pb is None or "external" in (pa, pb):
            continue
        if PortType.keepout in (pa.type, pb.type):
            F.append(_f("I1", f"mate {m.id}: a keepout pairs with nothing", [m.id]))
            continue
        allowed = _I1.get(m.type)
        if allowed and not ((pa.type in allowed[0] and pb.type in allowed[1]) or
                            (pb.type in allowed[0] and pa.type in allowed[1])):
            F.append(_f("I1", f"mate {m.id} ({m.type.value}): port types {pa.type.value}/{pb.type.value} are not "
                              f"compatible", [m.id], hint="face<->face; hole_clear<->hole_tap/insert/selftap/bore; "
                                                          "shaft<->bore; lip<->groove; snap_hook<->snap_window"))
    for f in node.assembly.fasteners:
        for ref in (f.head_on, f.thread_in):
            _, err = port_of(ref)
            if err:
                F.append(_f("I1", f"fastener {f.id}: {err}", [f.id, ref]))
    for p, c in contracts.items():
        for name, port in c.ports.items():
            if not all(c.envelope.min[i] - 0.05 <= port.origin[i] <= c.envelope.max[i] + 0.05 for i in range(3)):
                F.append(_f("I2", f"port {p}.{name} origin {list(port.origin)} is outside the envelope", [f"{p}.{name}"]))
    used: dict[str, list[str]] = {}
    for p, c in contracts.items():
        for prm in c.params:
            used.setdefault(prm, []).append(p)
            if prm not in node.params:
                F.append(_f("I6", f"{p} reads param {prm} which the node does not define", [p, prm]))
    for k, prm in node.params.items():
        if prm.owner is None and prm.table is None:
            F.append(_f("I6", f"param {k} has no owner", [k], hint="every shared dimension has exactly ONE owner"))
    reach = {node.assembly.ground}
    changed = True
    while changed:
        changed = False
        for m in node.assembly.mates:
            a, b = m.a.split(".")[0], m.b.split(".")[0]
            if (a in reach) != (b in reach):
                reach |= {a, b}
                changed = True
    for p in node.parts:
        if p not in reach:
            F.append(_f("I7", f"{p} is not connected to ground {node.assembly.ground} through mates", [p]))
    if node.assembly.ground not in node.parts:
        F.append(_f("I7", f"ground {node.assembly.ground} is not a part of this node", [node.assembly.ground]))
    return ValidationResult(findings=F)
