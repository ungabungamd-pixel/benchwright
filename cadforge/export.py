"""Exports (HARNESS_DESIGN §3.3.10): assembly STEP via cq.Assembly.export (NOT the deprecated Assembly.save), per-part
STEP/STL/3MF in print orientation, bom.csv, print_list.csv, views (cq.vis -> SVG fallback), and A15 EXP-STEP-01:
re-import the STEP (cq.importStep AND freecadcmd Import.insert), match leaves by placement and volume (never by
label), re-run A1-A3 and require the same verdict.

Output folder: the project `out/` for the root node (project.yaml `root`, or a node no other node lists as a
child), `nodes/<n>/out/` for a sub-assembly. Files:
  assembly.step         every placed leaf (parts, fixed refs, frozen-child leaves in a sub-assembly per child, and
                        the synthetic fasteners/inserts/nuts) with names, colours and locations
  assembly.FCStd        cadforge.freecad.build_fcstd (format 'fcstd'), then A16 (cadforge.freecad.check_fcstd)
  bom.csv print_list.csv  format 'bom' (parts, fixed refs, screws with the engine's AF-2 lengths, inserts, nuts)
                        of this node AND of every frozen child below it (read from the children's per-leaf
                        identity in interface.json): the root's list is the whole "what to buy / what to print"
  parts/<p>.{step,stl,3mf}  per printed part (frozen children's parts included), rotated to its print orientation
                        and dropped to the bed
  svg/<view>.svg        6 orthographic views + iso (cq.exporters SVG with hidden lines)
  views/iso.png         cadquery.vis screenshot in a child process (120 s); on failure the SVGs are the views
  export_checks.json    CheckReport with the A15/A16 findings
freeze_node writes nodes/<n>/out/{assembly.step, interface.json, swept.step} (HARNESS_DESIGN §3.3.3 Freeze):
interface.json carries the exported ports, the leaf that carries each of them, every leaf's identity (kind,
process, material, PCB flag, part-local placement, keepout ports, BOM spec / AF-2 length) and a deterministic
content hash (contracts, node.yaml, rounded leaf volumes / areas / placements, children's hashes, rules version).
"""
from __future__ import annotations

import csv
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

import cadquery as cq

from forge_interfaces.cad import MateType, Process, ProjectTree
from forge_interfaces.findings import CheckReport, Conf, Finding, Level, Severity
from forge_interfaces.geometry import Envelope
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import load_model, save_model

from cadforge import guards
from cadforge import place as P
from cadforge.assembly import occ
from cadforge.assembly.engine import Engine, run_engine
from cadforge.assembly.rulemeta import RuleMeta
from cadforge.assembly.scene import LeafInfo, NodeInterface, content_hash, load_scene, parent_of
from cadforge.assembly.sizes import Sizes, default_sizes

FORMATS = ("step", "fcstd", "bom", "png", "svg", "stl", "3mf")
A13_RULES = ("ASM-INT-01", "ASM-CONTACT-01", "ASM-CLR-01")       # A1-A3, re-run by A15
COLORS = {"part": (0.62, 0.66, 0.72), "ref": (0.20, 0.55, 0.25), "child": (0.55, 0.60, 0.78),
          "screw": (0.15, 0.15, 0.15), "insert": (0.80, 0.65, 0.20), "nut": (0.35, 0.35, 0.38)}
VIEWS = {"front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0), "right": (1, 0, 0), "top": (0, 0, 1),
         "bottom": (0, 0, -1), "iso": (1, -1, 1)}
UP_ROT = {"+Z": ((1, 0, 0), 0.0), "-Z": ((1, 0, 0), 180.0), "+X": ((0, 1, 0), -90.0), "-X": ((0, 1, 0), 90.0),
          "+Y": ((1, 0, 0), 90.0), "-Y": ((1, 0, 0), -90.0)}


# --------------------------------------------------------------------------------------------- helpers
def _defaults(profile: dict | None, sizes: Sizes | None, scene_printer: str) -> tuple[dict, Sizes]:
    if profile is None:
        from cadforge.assemble import _profile_for
        profile = _profile_for(scene_printer)
    return profile, (sizes if sizes is not None else default_sizes())


def run(layout: ProjectLayout, node: str, *, profile: dict | None = None, sizes: Sizes | None = None,
        rules: RuleMeta | None = None, approved_waivers: list | None = None) -> tuple[Any, Engine]:
    scene = load_scene(layout, node)
    prof, sz = _defaults(profile, sizes, scene.node.defaults.printer)
    return run_engine(scene, prof, sz, rules, approved_waivers=approved_waivers)


def is_root(layout: ProjectLayout, node: str) -> bool:
    if layout.project_yaml.is_file():
        try:
            return load_model(layout.project_yaml, ProjectTree).root == node
        except Exception:  # noqa: BLE001
            pass
    return parent_of(layout, node) is None


def out_dir(layout: ProjectLayout, node: str) -> Path:
    return layout.out_dir if is_root(layout, node) else layout.node_out(node)


def build_assembly(engine: Engine, name: str | None = None) -> cq.Assembly:
    """cq.Assembly of every placed leaf; frozen-child leaves go into one sub-assembly per child."""
    top = cq.Assembly(name=f"{name or engine.s.node_name}__assembly")
    subs: dict[str, cq.Assembly] = {}
    for lname, l in engine.leaves.items():
        color = cq.Color(*COLORS.get(l.kind, COLORS["part"]))
        if l.kind == "child":
            if l.member not in subs:
                subs[l.member] = cq.Assembly(name=l.member, loc=occ.mat_to_loc(l.T))
            subs[l.member].add(l.local, name=lname.split("/", 1)[1], color=color)
        else:
            top.add(l.local, name=lname, loc=occ.mat_to_loc(l.T), color=color)
    for s in subs.values():
        top.add(s)
    return top


def write_step(engine: Engine, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    build_assembly(engine).export(str(path))          # cq.Assembly.export, never the deprecated Assembly.save
    return path


def _print_oriented(shape: cq.Shape, up: str) -> cq.Shape:
    axis, ang = UP_ROT[up]
    s = shape.rotate(cq.Vector(0, 0, 0), cq.Vector(*axis), ang) if ang else shape
    lo, hi = occ.bbox(s, optimal=True)
    return s.translate(cq.Vector(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))


def _part_local(l: Any) -> cq.Shape:
    """A part leaf's solid in the PART's local frame (a frozen child's leaf is stored in the child frame)."""
    if l.kind != "child":
        return l.local
    return occ.moved(l.local, occ.inverse(l.part_T))


def part_leaves(engine: Engine) -> list[tuple[str, Any]]:
    """(part name, leaf) for every part of the assembly: this node's parts and every part inside frozen children."""
    out = []
    for name, l in engine.leaves.items():
        if l.kind == "part":
            out.append((l.member, l))
        elif l.kind == "child" and l.sub_kind == "part":
            out.append((l.info.get("part") or name.split("/")[-1], l))
    return out


def bom_rows(engine: Engine) -> list[dict[str, Any]]:
    """bom.csv rows: this node's parts / fixed refs / frozen children, the parts and fixed refs inside every frozen
    child (from its per-leaf identity), and the screws (AF-2 lengths), inserts and nuts of ALL levels aggregated."""
    rows: list[dict[str, Any]] = []
    for name, m in engine.members.items():
        if m.kind == "part":
            c = m.contract
            rows.append({"item": name, "kind": "part", "qty": 1, "spec": c.function[:60] if c else "",
                         "material": m.material, "process": m.process, "length_mm": "", "note": ""})
        elif m.kind == "ref":
            rows.append({"item": name, "kind": "fixed_ref", "qty": 1, "spec": m.meta.get("ref", ""),
                         "material": "purchased", "process": "purchased", "length_mm": "", "note": ""})
        else:
            rows.append({"item": name, "kind": "sub_assembly", "qty": 1, "spec": "frozen child",
                         "material": "", "process": "", "length_mm": "",
                         "note": m.meta.get("content_hash", "")[:12]})
    for lname, l in engine.leaves.items():
        if l.kind != "child":
            continue
        where = "in " + lname.rsplit("/", 1)[0]
        if l.sub_kind == "part":
            rows.append({"item": l.info.get("part") or lname, "kind": "part", "qty": 1,
                         "spec": (l.info.get("function") or "")[:60], "material": l.info.get("material") or "",
                         "process": l.process or "", "length_mm": "", "note": where})
        elif l.sub_kind == "ref":
            rows.append({"item": l.info.get("part") or lname, "kind": "fixed_ref", "qty": 1,
                         "spec": l.info.get("spec") or "", "material": "purchased", "process": "purchased",
                         "length_mm": "", "note": where})
        elif l.sub_kind not in ("screw", "insert", "nut"):
            raise RuntimeError(f"BOM: frozen leaf {lname} has no identity in interface.json (re-freeze the child)")
    screws: Counter = Counter()
    inserts: Counter = Counter()
    nuts: Counter = Counter()
    for l in engine.leaves.values():
        sk = l.sub_kind
        if sk == "screw" and l.info.get("length") is not None:
            screws[(l.info.get("spec"), float(l.info["length"]))] += 1
        elif sk == "insert":
            inserts[l.info.get("spec")] += 1
        elif sk == "nut":
            nuts[l.info.get("spec")] += 1
    for (spec, length), q in sorted(screws.items()):
        rows.append({"item": f"{spec}x{length:g}", "kind": "screw", "qty": q, "spec": spec, "material": "steel",
                     "process": "purchased", "length_mm": f"{length:g}", "note": "length by AF-2 (FAST-LEN-01)"})
    for spec, q in sorted(inserts.items()):
        rows.append({"item": spec, "kind": "insert", "qty": q, "spec": spec, "material": "brass",
                     "process": "purchased", "length_mm": "", "note": "heat-set"})
    for spec, q in sorted(nuts.items()):
        rows.append({"item": spec, "kind": "nut", "qty": q, "spec": spec, "material": "steel",
                     "process": "purchased", "length_mm": "", "note": ""})
    return rows


def _bom(engine: Engine, path_bom: Path, path_print: Path, part_files: dict[str, dict[str, str]],
         build_volume: list[float] | None) -> tuple[Path, Path]:
    rows = bom_rows(engine)
    path_bom.parent.mkdir(parents=True, exist_ok=True)
    with path_bom.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["item"])
        w.writeheader()
        w.writerows(rows)
    with path_print.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["part", "material", "process", "orientation", "bbox_mm", "bed_fit",
                                           "stl", "3mf"])
        w.writeheader()
        for name, l in part_leaves(engine):
            up = l.info.get("print_up")
            if l.process != Process.fdm.value or not up:
                continue
            s = _print_oriented(_part_local(l), up)
            lo, hi = occ.bbox(s, optimal=True)
            size = [round(h - lo_, 3) for lo_, h in zip(lo, hi)]
            fit = "" if not build_volume else str(all(a <= b for a, b in zip(size, build_volume)))
            w.writerow({"part": name, "material": l.info.get("material"), "process": l.process, "orientation": up,
                        "bbox_mm": "x".join(f"{v:g}" for v in size), "bed_fit": fit,
                        "stl": part_files.get(name, {}).get("stl", ""),
                        "3mf": part_files.get(name, {}).get("3mf", "")})
    return path_bom, path_print


def _svg_views(engine: Engine, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    comp = cq.Compound.makeCompound([l.world for l in engine.leaves.values()])
    out = {}
    for name, d in VIEWS.items():
        p = folder / f"{name}.svg"
        cq.exporters.export(comp, str(p), exportType="SVG",
                            opt={"projectionDir": d, "showHidden": True, "width": 800, "height": 600})
        out[f"svg/{name}"] = p
    return out


_PNG_SCRIPT = r"""
import sys, cadquery as cq
from cadquery.vis import show
asm = cq.Assembly.importStep(sys.argv[1])
show(asm, screenshot=sys.argv[2], interact=False, width=900, height=700, roll=-30, elevation=-30)
"""


def _png(step: Path, folder: Path, timeout: float = 120.0) -> tuple[Path | None, str | None]:
    folder.mkdir(parents=True, exist_ok=True)
    png = folder / "iso.png"
    try:
        r = subprocess.run([sys.executable, "-c", _PNG_SCRIPT, str(step), str(png)], capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"render timed out after {timeout:.0f} s"
    if png.is_file() and png.stat().st_size > 0:
        return png, None
    return None, (r.stderr or r.stdout)[-400:] or f"render failed rc={r.returncode}"


# --------------------------------------------------------------------------------------------- export_node
def export_node(layout: ProjectLayout, node: str, formats: list[str], *, profile: dict | None = None,
                sizes: Sizes | None = None, rules: RuleMeta | None = None, verify: bool = True,
                freecad: bool | None = None, approved_waivers: list | None = None) -> dict[str, Path]:
    """formats subset of step|fcstd|bom|png|svg|stl|3mf -> written paths.
    With verify=True a STEP export is followed by A15 (and an FCStd by A16); the findings go to
    export_checks.json (key 'checks'). freecad=None means "use freecadcmd if it is installed"."""
    bad = [f for f in formats if f not in FORMATS]
    if bad:
        raise ValueError(f"unknown export formats {bad}; use {list(FORMATS)}")
    report, eng = run(layout, node, profile=profile, sizes=sizes, rules=rules, approved_waivers=approved_waivers)
    R = eng.R
    out = out_dir(layout, node)
    out.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    findings: list[Finding] = []
    meta: dict[str, Any] = {"assembly_clean": report.is_clean, "status": None}
    need_step = any(f in formats for f in ("step", "fcstd", "png"))
    step = out / "assembly.step"
    if need_step:
        paths["step"] = write_step(eng, step)
        if verify:
            findings += verify_step_roundtrip(layout, node, step, engine=eng, freecad=freecad, rules=R)
    part_files: dict[str, dict[str, str]] = {}
    if "stl" in formats or "3mf" in formats or "step" in formats:
        leaves = part_leaves(eng)
        for name, _l in leaves:                       # SECURITY_TODO #4: names (interface.json) before any write
            guards.safe_name(name, "part name")
        for name, l in leaves:
            s = _print_oriented(_part_local(l), l.info.get("print_up") or "+Z")
            pdir = out / "parts"
            pdir.mkdir(exist_ok=True)
            part_files[name] = {}
            printed = l.process == Process.fdm.value
            for fmt, ext, et in (("stl", "stl", "STL"), ("3mf", "3mf", "3MF"), ("step", "step", "STEP")):
                if fmt in formats and (printed or fmt == "step"):
                    p = guards.contained_path(pdir, f"{name}.{ext}")      # resolved, must stay inside parts/
                    cq.exporters.export(s, str(p), exportType=et)
                    paths[f"{fmt}/{name}"] = p
                    part_files[name][fmt] = str(p.relative_to(out))
    if "bom" in formats:
        b, pl = _bom(eng, out / "bom.csv", out / "print_list.csv", part_files, eng.profile.get("build_volume"))
        paths["bom"], paths["print_list"] = b, pl
    if "svg" in formats:
        paths.update(_svg_views(eng, out / "svg"))
    if "png" in formats:
        png, err = _png(step, out / "views")
        if png is not None:
            paths["png/iso"] = png
        else:
            meta["png_error"] = err
            if "svg" not in formats:
                paths.update(_svg_views(eng, out / "svg"))     # SVG fallback (HARNESS_DESIGN §3.3.11)
            meta["views"] = "svg-fallback"
    if "fcstd" in formats:
        from cadforge import freecad as FC
        try:
            exe = FC.fcrun.freecadcmd_path()
            fc = FC.build_fcstd(step, eng.node, out / "assembly.FCStd", plan=FC.plan_from_engine(eng), rules=R,
                                freecadcmd=exe)
            paths["fcstd"] = fc
            if verify:
                findings += FC.check_fcstd(fc, rules=R, freecadcmd=exe)
        except Exception as e:  # noqa: BLE001 - §3.3.11: crash after retry -> clean-no-fcstd
            meta["fcstd_error"] = f"{type(e).__name__}: {e}"[:600]
            meta["status"] = "clean-no-fcstd"
    exp_clean = not any(f.blocking for f in findings)
    if meta["status"] is None:
        meta["status"] = "clean" if (report.is_clean and exp_clean) else "not-clean"
    elif meta["status"] == "clean-no-fcstd" and not (report.is_clean and exp_clean):
        meta["status"] = "not-clean"
    rep = CheckReport(subject=f"{node}:export", level=Level.exp, findings=findings, rules_version=report.rules_version,
                      profile=report.profile, meta=meta)
    paths["checks"] = save_model(out / "export_checks.json", rep)
    export_node.last_report = rep                   # type: ignore[attr-defined]
    return paths


# --------------------------------------------------------------------------------------------- A15
def _ref_leaves(eng: Engine) -> list[dict]:
    return [{"name": n, "volume": occ.volume(l.world), "T": l.T, "world": l.world} for n, l in eng.leaves.items()]


def cq_reimport(step: Path) -> list[dict]:
    asm = cq.Assembly.importStep(str(step))
    out = []
    for shape, name, loc, _c in asm:
        world = shape.moved(loc)
        out.append({"label": name, "volume": occ.volume(world), "placement": occ.loc_to_mat(loc), "world": world})
    return out


def match_leaves(ref: list[dict], imp: list[dict], vol_tol: float, plc_tol: float
                 ) -> tuple[dict[str, int], list[dict], list[int]]:
    """Greedy match by placement among same-volume candidates (never by label)."""
    used: set[int] = set()
    mapping: dict[str, int] = {}
    unmatched = []
    for r in ref:
        best, best_d = None, None
        for i, x in enumerate(imp):
            if i in used or abs(x["volume"] - r["volume"]) > vol_tol * max(r["volume"], 1e-9):
                continue
            d = occ.mat_delta(x["placement"], r["T"])
            if best_d is None or d < best_d:
                best, best_d = i, d
        if best is None or best_d > plc_tol:
            unmatched.append({"leaf": r["name"], "volume": round(r["volume"], 4),
                              "closest_placement_delta": None if best_d is None else round(best_d, 6)})
            continue
        used.add(best)
        mapping[r["name"]] = best
    return mapping, unmatched, [i for i in range(len(imp)) if i not in used]


def a1_a3_verdict(eng: Engine, worlds: dict[str, Any] | None = None) -> tuple[set, list[str]]:
    """The A1-A3 verdict {(rule, severity, targets)} of `eng`'s scene, optionally with every leaf's world solid
    replaced by a re-imported one (A15). A fresh engine is used so nothing leaks from the first run."""
    e = Engine(eng.s, eng.profile, eng.sizes, eng.R, eng.round)
    e.place()
    e.build_fasteners()
    missing = []
    if worlds is not None:
        for name, l in list(e.leaves.items()):
            if name not in worlds:
                missing.append(name)
                continue
            l.world = worlds[name]
            l.bb = occ.bbox(l.world, optimal=False)
    e.findings = []
    e.pairwise()
    e.face_mates()
    v = {(f.rule, f.severity.value, tuple(sorted(f.targets))) for f in e.findings if f.rule in A13_RULES
         and f.severity is not Severity.INFO}
    return v, e.check_fail + [f"leaf {m} missing" for m in missing]


MAX_FC_LEAF_BREP_BYTES = 256 * 1024 ** 2


def fc_leaf_shape(leaf: dict[str, Any], fc_result: dict[str, Any]) -> cq.Shape:
    """The BREP leaf a freecadcmd import-mode run wrote (SECURITY_TODO #5 sibling): `leaf['brep']` comes from the
    sandboxed process's result.json, so it is read only if it is a plain regular file inside that run's workdir
    (guards.sandbox_file + read_regular_file: no host / UNC path, link or hard link) and parsed from its bytes."""
    import io
    root = (fc_result.get("_run") or {}).get("workdir")
    if not root:
        raise guards.UnsafePath("freecadcmd result has no workdir to read its leaves from: refused")
    p = guards.sandbox_file(leaf.get("brep") if isinstance(leaf, dict) else None, root)
    return cq.Shape.importBrep(io.BytesIO(guards.read_regular_file(p, root, max_bytes=MAX_FC_LEAF_BREP_BYTES)))


def verify_step_roundtrip(layout: ProjectLayout, node: str, step: Path, *, engine: Engine | None = None,
                          freecad: bool | None = None, rules: RuleMeta | None = None, profile: dict | None = None,
                          sizes: Sizes | None = None) -> list[Finding]:
    """A15 EXP-STEP-01 findings (empty list = round trip agrees)."""
    if engine is None:
        _rep, engine = run(layout, node, profile=profile, sizes=sizes, rules=rules)
    R = rules or engine.R
    meta = R.meta("EXP-STEP-01")
    vol_tol = float(R.param("EXP-STEP-01", "volume_rel_tol", 1e-3))
    plc_tol = float(R.param("EXP-STEP-01", "placement_tol", 1e-4))
    out: list[Finding] = []

    def err(msg: str, targets: list[str], sev: Severity = Severity.ERROR, conf: Conf | None = None, **kw) -> None:
        out.append(Finding(rule="EXP-STEP-01", severity=sev, src=meta.src, conf=conf or meta.conf, level=Level.exp,
                           targets=targets, msg=msg, **kw))

    ref = _ref_leaves(engine)
    base_verdict, base_cf = a1_a3_verdict(engine)
    sides: list[tuple[str, list[dict]]] = []
    try:
        sides.append(("cq.importStep", cq_reimport(step)))
    except Exception as e:  # noqa: BLE001
        err(f"cq.Assembly.importStep failed: {type(e).__name__}: {e}"[:300], [Path(step).name], method="cq")
    fc_result = None
    if freecad is not False:
        from cadforge.assembly import fcrun
        try:
            exe = fcrun.freecadcmd_path()
        except FileNotFoundError:
            exe = None
            if freecad:
                err("freecadcmd not found: the FreeCAD half of A15 cannot run", [Path(step).name], method="freecad")
            else:
                err("freecadcmd not installed: A15 verified with cq.importStep only (status clean-no-fcstd)",
                    [Path(step).name], sev=Severity.WARN, method="freecad")
        if exe:
            fc_result = fcrun.run_job({"mode": "import", "step": str(Path(step).resolve())}, freecadcmd=exe)
            try:
                if not fc_result.get("ok"):
                    err(f"freecadcmd Import.insert failed: {str(fc_result.get('error'))[-300:]}",
                        [Path(step).name], method="freecad")
                else:
                    leaves = []
                    for l in fc_result["leaves"]:
                        w = fc_leaf_shape(l, fc_result)
                        leaves.append({"label": l["label"], "volume": l["volume"], "placement": l["placement"],
                                       "world": w})
                    sides.append(("freecadcmd Import.insert", leaves))
            except guards.UnsafePath as e:
                err(f"freecadcmd Import.insert output refused: {e}"[:300], [Path(step).name], method="freecad")
            finally:
                fcrun.cleanup(fc_result)
    reimported: dict[str, dict[str, Any]] = {}
    for side, imp in sides:
        if len(imp) != len(ref):
            err(f"{side}: {len(imp)} leaves re-imported, the verified assembly has {len(ref)}", [Path(step).name],
                measured={"leaves": len(imp)}, limit={"leaves": len(ref)}, method=side)
        mapping, unmatched, extra = match_leaves(ref, imp, vol_tol, plc_tol)
        if unmatched:
            err(f"{side}: leaves not found by placement (<= {plc_tol}) and volume (+-{vol_tol:.1%}): "
                f"{[u['leaf'] for u in unmatched]}", [u["leaf"] for u in unmatched][:8],
                measured={"unmatched": unmatched}, method=side)
        if extra:
            err(f"{side}: {len(extra)} extra leaves {[imp[i]['label'] for i in extra][:6]}", [Path(step).name],
                method=side)
        worlds = {name: imp[i]["world"] for name, i in mapping.items()}
        reimported[side] = worlds
        verdict, cf = a1_a3_verdict(engine, worlds)
        if verdict != base_verdict or bool(cf) != bool(base_cf):
            err(f"{side}: A1-A3 re-run on the re-imported solids gives a different verdict "
                f"(only before: {sorted(base_verdict - verdict)[:4]}, only after: {sorted(verdict - base_verdict)[:4]}"
                f"{', check-fail ' + str(cf[:3]) if cf else ''})", [Path(step).name],
                measured={"before": len(base_verdict), "after": len(verdict)}, method=side)
    # `reimported`: engine leaf name -> re-imported placed solid per side (cadforge.checks.ExportContext.reimported)
    verify_step_roundtrip.last = {"sides": [s for s, _ in sides], "base_verdict": sorted(base_verdict),   # type: ignore[attr-defined]
                                  "freecad_run": (fc_result or {}).get("_run"), "reimported": reimported}
    return out


# --------------------------------------------------------------------------------------------- freeze
def _node_frame_port(T: Any, port: Any) -> Any:
    o, z, x = P.world_frame(T, port)
    return port.model_copy(update={"origin": tuple(map(float, o)), "z": tuple(map(float, z / np.linalg.norm(z))),
                                   "x": tuple(map(float, x / np.linalg.norm(x)))})


def leaf_identity(eng: Engine) -> dict[str, LeafInfo]:
    """Per-leaf identity written to interface.json, so a parent judges every leaf of this node on its own
    (process, PCB flag, keepouts) and its export lists every part, screw, insert and nut inside it."""
    out: dict[str, LeafInfo] = {}
    for name, l in eng.leaves.items():
        keep: dict[str, Any] = {}
        if l.kind == "child":
            li = eng.members[l.member].leaf_info.get(name)
            for kn, p in (li.keepouts.items() if li else []):
                keep[kn] = _node_frame_port(l.T, p)
        elif l.kind in ("part", "ref"):
            for kn, p in eng.members[l.member].ports.items():
                if p.type.value == "keepout":
                    keep[kn] = _node_frame_port(l.T, p)
        out[name] = LeafInfo(member=l.member, part=l.info.get("part") or name, kind=l.sub_kind,
                             process=l.process, material=l.info.get("material"), is_pcb=l.is_pcb,
                             T=occ.matmul(l.T, l.part_T), step_T=l.T, volume_mm3=float(occ.volume(l.world)),
                             print_up=l.info.get("print_up"), function=l.info.get("function") or "",
                             spec=l.info.get("spec"), length=l.info.get("length"), keepouts=keep)
    return out


def freeze_payload(eng: Engine, ports: dict[str, Any], swept: Any | None) -> dict[str, Any]:
    """What the frozen-node content hash covers (never the STEP bytes: their header carries a timestamp):
    node.yaml, the part contracts, every leaf's rounded volume / area / placement, the exported ports, the
    children's hashes, the rules version and the swept volume."""
    from cadforge.assembly.engine import _rules_version
    leaves = {}
    for name, l in eng.leaves.items():
        leaves[name] = {"volume": round(occ.volume(l.world), 4), "area": round(float(l.world.Area()), 3),
                        "T": [[round(float(v), 6) for v in row] for row in l.T]}
    return {"node": eng.node.model_dump(mode="json", by_alias=True, exclude_none=True),
            "contracts": {n: c.model_dump(mode="json", by_alias=True, exclude_none=True)
                          for n, c in sorted(eng.s.contracts.items())},
            "children": {n: m.meta.get("content_hash") for n, m in eng.members.items() if m.kind == "child"},
            "leaves": leaves, "ports": {k: p.model_dump(mode="json", exclude_none=True) for k, p in ports.items()},
            "rules": _rules_version(), "swept": round(occ.volume(swept), 3) if swept is not None else None}


def freeze_node(layout: ProjectLayout, node: str, *, profile: dict | None = None, sizes: Sizes | None = None,
                rules: RuleMeta | None = None, approved_waivers: list | None = None) -> dict[str, Path]:
    """nodes/<n>/out/{assembly.step, interface.json, swept.step}: exported ports in the node frame (and the leaf
    that carries each), per-leaf identity, actual envelope, volume, a deterministic content hash, and the union of
    the solids over the sampled motion poses (A10 keepout at the parent). Refuses to freeze a node whose
    assemble() is not clean (approved_waivers: forge's cad_waive ledger, as in cadforge.assemble.assemble)."""
    report, eng = run(layout, node, profile=profile, sizes=sizes, rules=rules, approved_waivers=approved_waivers)
    if not report.is_clean:
        raise RuntimeError(f"node {node} is not clean ({len(report.errors)} ERROR, {len(report.check_fail)} "
                           "CHECK-FAIL): it cannot be frozen")
    od = layout.node_out(node)
    od.mkdir(parents=True, exist_ok=True)
    step = write_step(eng, od / "assembly.step")
    ports, port_leaves = {}, {}
    for exp, ref in eng.node.exports.items():
        member, pname = P.split_ref(ref)
        port = eng.port(ref)
        if port is None or member not in eng.placements:
            raise RuntimeError(f"export {exp} -> {ref}: port or member missing")
        carriers = eng.carriers(ref)
        if not carriers or any(c not in eng.leaves for c in carriers):
            raise RuntimeError(f"export {exp} -> {ref}: no leaf solid carries the port")
        ports[exp] = _node_frame_port(eng.placements[member], port)
        port_leaves[exp] = carriers
    lo = np.min([occ.bbox(l.world)[0] for l in eng.leaves.values()], axis=0)
    hi = np.max([occ.bbox(l.world)[1] for l in eng.leaves.values()], axis=0)
    motions = [m.id for m in eng.node.assembly.mates if m.type in (MateType.revolute, MateType.slider)]
    swept_name, swept = None, None
    if motions:
        swept_name = "swept.step"
        swept = _swept(eng, motions)
        cq.exporters.export(swept, str(od / swept_name), exportType="STEP")
    iface = NodeInterface(node=node, ports=ports, port_leaves=port_leaves,
                          envelope=Envelope(min=tuple(lo), max=tuple(hi)),
                          volume_mm3=float(sum(occ.volume(l.world) for l in eng.leaves.values())),
                          leaves=sorted(eng.leaves), leaf_info=leaf_identity(eng), motions=motions,
                          content_hash=content_hash(freeze_payload(eng, ports, swept)), swept=swept_name)
    out = {"step": step, "interface": save_model(od / "interface.json", iface)}
    if swept_name:
        out["swept"] = od / swept_name
    return out


def _swept(eng: Engine, motions: list[str]) -> cq.Shape:
    """Union of the moving leaves over the sampled poses (A9 sampling)."""
    solids = []
    for mid in motions:
        m = next(x for x in eng.node.assembly.mates if x.id == mid)
        if mid not in eng.moving:
            continue
        lo, hi = m.range
        step = 5.0 if m.type is MateType.revolute else 1.0
        poses = sorted(set([lo, hi] + [lo + i * step for i in range(int(math.floor((hi - lo) / step)) + 1)]))
        mv = eng.moving[mid]
        for pose in poses:
            pl, _f, _t = P.place_with_tree(eng.node, eng.s.contracts, eng.s.ref_ports, poses={mid: pose})
            for l in eng.leaves.values():
                owner = eng._owner(l)
                if owner in mv and owner in pl:
                    delta = occ.matmul(pl[owner], occ.inverse(eng.placements[owner]))
                    solids.append(occ.moved(l.local, occ.matmul(delta, l.T)))
    if not solids:
        return cq.Compound.makeCompound([l.world for l in eng.leaves.values()])
    out = solids[0]
    for s in solids[1:]:
        out = out.fuse(s)
    return out.clean()
