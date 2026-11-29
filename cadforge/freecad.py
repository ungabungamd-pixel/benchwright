"""FreeCAD bridge (HARNESS_DESIGN §3.3.10, CAD_RULES §11 A16): build out/assembly.FCStd with freecadcmd
(Import.insert(step, doc, merge=False, useLinkGroup=False, mode=0); Assembly::AssemblyObject + JointGroup +
GroundedJoint + one joint per mate with explicit Placement1/2; App::VarSet 'Params'), then A16: solve()==0, nothing
moves > 1e-6, and the perturbation self-test passes.

Joint Reference format is version-gated: FreeCAD 1.0 `(asm, ["Obj.Face1","Obj.Vertex1"])` (the PC: 1.0),
1.1+ `(obj, ["Face1","Vertex1"])` (the box: 1.1.4). freecadcmd runs through cadforge.sandbox (180 s timeout).
The freecadcmd path comes from forge_interfaces.env.freecadcmd().

Details:
- leaves of the STEP are mapped to the engine's leaves BY PLACEMENT AND VOLUME, never by label (FreeCAD renames
  repeated instances so0, so001, ...);
- one joint per edge of the placement tree (cadforge.place BFS): Revolute for revolute mates, Slider for slider
  mates, Fixed otherwise; synthetic fasteners are Fixed to their head part, inserts to their threaded part;
  loop-closing mates are already verified by A0/A2 and would only over-constrain the solver;
- each joint's coordinate system is the a-port frame in world coordinates, so Revolute/Slider move about/along the
  a-port z exactly as cadforge.place does;
- A16 conf is V only on the FreeCAD versions the method was verified on (rule param verified_freecad, ['1.0']);
  on others (1.1.4 on the box) EXP-FCSTD-01 is conf U and can only WARN, as CAD_RULES §11 says.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from forge_interfaces.cad import MateType, NodeSpec
from forge_interfaces.findings import Conf, Finding, Level, Severity

from cadforge import place as P
from cadforge.assembly import fcrun, occ
from cadforge.assembly.rulemeta import RuleMeta

PERTURB_TOL = 1e-4          # placement-matrix entries after the perturbation solve (mm / unitless)


@lru_cache(maxsize=4)
def _version(freecadcmd: str) -> tuple[int, int, int]:
    r = fcrun.run_job({"mode": "version"}, freecadcmd=freecadcmd, timeout=120)
    if not r.get("ok"):
        raise RuntimeError(f"freecadcmd version probe failed: {r.get('error')}")
    return tuple(int(x) for x in r["version"][:3])            # type: ignore[return-value]


def freecad_version(freecadcmd: str) -> tuple[int, int, int]:
    return _version(str(freecadcmd))


def reference_format(version: tuple[int, int, int]) -> str:
    """'1.0' -> (asm, ['Obj.Face1','Obj.Vertex1']); '1.1' -> (obj, ['Face1','Vertex1'])."""
    return "1.0" if tuple(version[:2]) < (1, 1) else "1.1"


@dataclass
class FcPlan:
    """What the FreeCAD side needs from the engine: leaves (name, volume, world T), joints, ground leaf, params."""
    leaves: list[dict]
    joints: list[dict]
    ground: str
    params: dict[str, float] = field(default_factory=dict)


def plan_from_engine(engine: Any) -> FcPlan:
    """Build the FreeCAD joint plan from a finished cadforge.assembly.engine.Engine."""
    node: NodeSpec = engine.node
    leaves, first_leaf = [], {}
    for name, l in engine.leaves.items():
        leaves.append({"name": name, "volume": occ.volume(l.world), "T": l.T})
        first_leaf.setdefault(l.member if l.kind not in ("insert",) else name, name)
    mates = {m.id: m for m in node.assembly.mates}
    joints = []
    for member, mid in engine.tree.items():
        if not mid:
            continue
        m = mates[mid]
        ma, _ = P.split_ref(m.a)
        mb, _ = P.split_ref(m.b)
        la, lb = first_leaf.get(ma), first_leaf.get(mb)
        pa = engine.port(m.a)
        if la is None or lb is None or pa is None:
            continue
        frame = occ.matmul(engine.placements[ma], P.port_matrix(pa))
        jt = {MateType.revolute: "Revolute", MateType.slider: "Slider"}.get(m.type, "Fixed")
        joints.append({"name": mid, "type": jt, "obj1": la, "obj2": lb, "frame": frame})
    # extra leaves of a member (frozen child) ride on its first leaf
    for name, l in engine.leaves.items():
        if l.kind == "child" and first_leaf.get(l.member) not in (None, name):
            joints.append({"name": f"rigid_{name}".replace("/", "__"), "type": "Fixed",
                           "obj1": first_leaf[l.member], "obj2": name, "frame": l.T})
    for fid, plan in engine.plans.items():
        if fid not in engine.leaves:
            continue
        head = first_leaf.get(plan.head_member)
        thread = first_leaf.get(plan.thread_member)
        if head:
            joints.append({"name": f"fix_{fid}", "type": "Fixed", "obj1": head, "obj2": fid,
                           "frame": engine.leaves[fid].T})
        for suffix, host in (("_insert", thread), ("_nut", head and fid)):
            n = f"{fid}{suffix}"
            if n in engine.leaves and host:
                joints.append({"name": f"fix_{n}", "type": "Fixed", "obj1": host, "obj2": n,
                               "frame": engine.leaves[n].T})
    params = {}
    for k, p in node.params.items():
        if p.value is not None:
            params[k] = float(p.value)
    return FcPlan(leaves=leaves, joints=joints, ground=first_leaf.get(node.assembly.ground, node.assembly.ground),
                  params=params)


def build_fcstd(step: Path, node: NodeSpec, out: Path, *, plan: FcPlan | None = None, layout: Any = None,
                node_name: str | None = None, ref_format: str | None = None, rules: RuleMeta | None = None,
                freecadcmd: str | None = None, **engine_kw) -> Path:
    """Write `out` (assembly.FCStd). `plan` comes from plan_from_engine; without it, `layout` (+ node_name) is
    used to run the engine. `ref_format` overrides the version gate (tests use it for the A16 negative control).
    Raises RuntimeError with the FreeCAD traceback if the build fails."""
    exe = freecadcmd or fcrun.freecadcmd_path()
    if plan is None:
        if layout is None:
            raise ValueError("build_fcstd needs the engine plan (plan=...) or the project layout")
        from cadforge.assembly.engine import run_engine
        from cadforge.assembly.scene import load_scene
        from cadforge.assemble import _profile_for
        from cadforge.assembly.sizes import default_sizes
        scene = load_scene(layout, node_name or node.project)
        prof = engine_kw.get("profile") or _profile_for(scene.node.defaults.printer)
        _rep, eng = run_engine(scene, prof, engine_kw.get("sizes") or default_sizes(), rules)
        plan = plan_from_engine(eng)
    R = rules or RuleMeta.load()
    fmt = ref_format or reference_format(freecad_version(exe))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    job = {"mode": "build", "step": str(Path(step).resolve()), "out": str(out.resolve()),
           "doc_name": "assembly", "leaves": plan.leaves, "joints": plan.joints, "ground": plan.ground,
           "params": plan.params, "ref_format": fmt,
           "volume_rel_tol": float(R.param("EXP-STEP-01", "volume_rel_tol", 1e-3)),
           "placement_tol": float(R.param("EXP-STEP-01", "placement_tol", 1e-4))}
    r = fcrun.run_job(job, freecadcmd=exe)
    if not r.get("ok") or not out.is_file():
        raise RuntimeError(f"FCStd build failed: {r.get('error') or r}")
    if r.get("unmatched"):
        raise RuntimeError(f"FCStd build: STEP leaves not matched by placement and volume: {r['unmatched']}")
    build_fcstd.last_result = r            # type: ignore[attr-defined]
    return out


def check_fcstd(fcstd: Path, *, rules: RuleMeta | None = None, freecadcmd: str | None = None) -> list[Finding]:
    """A16 EXP-FCSTD-01 findings (empty = solves without moving anything and passes the perturbation test)."""
    R = rules or RuleMeta.load()
    exe = freecadcmd or fcrun.freecadcmd_path()
    move_tol = float(R.param("EXP-FCSTD-01", "move_tol", 1e-6))
    verified = [str(v) for v in (R.param("EXP-FCSTD-01", "verified_freecad", ["1.0"]) or [])]
    r = fcrun.run_job({"mode": "check", "fcstd": str(Path(fcstd).resolve()), "move_tol": move_tol}, freecadcmd=exe)
    check_fcstd.last_result = r            # type: ignore[attr-defined]
    meta = R.meta("EXP-FCSTD-01")
    if not r.get("ok"):
        return [Finding(rule="EXP-FCSTD-01", severity=Severity.ERROR, src=meta.src, conf=Conf.D, level=Level.exp,
                        targets=[Path(fcstd).name], msg=f"A16 could not run: {str(r.get('error'))[-400:]}",
                        method="freecadcmd")]
    ver = ".".join(str(x) for x in r.get("version", [])[:2])
    conf = Conf.V if ver in verified else Conf.U
    sev = Severity.ERROR if conf is Conf.V else Severity.WARN
    tag = "" if conf is Conf.V else f" (FreeCAD {ver}: method verified only on {verified}, conf U -> WARN)"
    out: list[Finding] = []

    def add(msg: str, targets: list[str], **kw) -> None:
        out.append(Finding(rule="EXP-FCSTD-01", severity=sev, src=meta.src, conf=conf, level=Level.exp,
                           targets=targets, msg=msg + tag, method=f"freecad {ver}", **kw))

    if r.get("solve_rc") != 0:
        add(f"asm.solve() returned {r.get('solve_rc')}", [Path(fcstd).name], measured={"solve_rc": r.get("solve_rc")},
            limit={"solve_rc": 0})
    if r.get("moved"):
        add(f"parts moved on solve: {r['moved']} (max {r['max_move']:.3g})", list(r["moved"]),
            measured={"max_move": r["max_move"]}, limit={"move_tol": move_tol})
    tests = r.get("perturbation") or []
    non_ground = max(0, int(r.get("n_parts", 0)) - len(r.get("grounded") or []))
    if non_ground and not tests:
        add("perturbation self-test could not run: no jointed part found (wrong joint Reference format?)",
            [Path(fcstd).name], measured={"parts": r.get("n_parts")})
    bad = [t for t in tests if t["rc"] != 0 or t["back_delta"] > PERTURB_TOL]
    if bad:
        add(f"perturbation self-test failed for {[t['part'] for t in bad]}: the solver did not bring the part back "
            "(wrong joint Reference format makes solve() return 0 and do nothing)",
            [t["part"] for t in bad], measured={"worst_back_delta": max(t["back_delta"] for t in bad),
                                                "failed": len(bad), "tested": len(tests)},
            limit={"back_delta": PERTURB_TOL})
    return out


def fcstd_summary(result: dict) -> dict:
    """check_fcstd's raw result in the shape cadforge.checks.ExportContext.fcstd expects:
    {'solve_rc', 'max_move', 'perturbation_ok', 'version'}."""
    tests = result.get("perturbation") or []
    return {"solve_rc": result.get("solve_rc"), "max_move": result.get("max_move"),
            "perturbation_ok": bool(tests) and all(t["rc"] == 0 and t["back_delta"] <= PERTURB_TOL for t in tests),
            "version": ".".join(str(x) for x in (result.get("version") or [])[:3])}
