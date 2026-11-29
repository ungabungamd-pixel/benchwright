"""`cadforge check <file>` engine (HARNESS_DESIGN §3.3.10 audit mode, §6.1 P2): run every available check on the
owner's own STEP / FCStd / BREP / STL / 3MF file, read-only, and return a CheckReport.

engine='auto' uses cadforge.audit.check_file when the core implements it, else the builtin subset here:
  per solid   PART-VALID-01; process fdm: FDM-OVH-01, FDM-BRG-01, FDM-HOLE-01, FDM-WALL-01 (ray), FDM-BED-01 (U->WARN)
              (FDM-HOLE-01 on a mesh: round vertical holes from horizontal sections, geom.mesh_vertical_holes)
  per pair    ASM-INT-01 (OCCT fuzzy common -> manifold3d 'mesh-checked' -> CHECK-FAIL): overlap > 1e-3 mm3 is an
              ERROR unless the owner declared the pair a press fit (then WARN: band not verifiable here);
              ASM-CLR-01 near-miss 0 < d < c_req as WARN (audit: contacts are allowed, intent unknown)
  STL/3MF     DFM only (mesh), no pairs
Every report's meta.rules_evaluated / rules_not_evaluated is built from what THIS run evaluated (file kind, process,
number of solids) - a rule is never listed as evaluated when it did not run.
Audit frame: the file's own frame with +Z up = print orientation; each solid is judged on its own z_min.
FCStd: freecadcmd (subprocess, 180 s, scrubbed env) walks the document from its top-level objects through
containers (App::Part, groups, Assembly::AssemblyObject) and App::Link objects (FreeCAD 1.0 Assembly components)
and exports every leaf solid with its GLOBAL placement (Part.getShape(top, subpath, transform=True)). Skipped:
objects consumed by another feature (Cut bases/tools, extrusion bases, PartDesign features inside a Body: their
result is the leaf) and objects that appear only through links (link targets outside any container: the links are
the instances). Joints are listed (names/types) but not mapped to mates (UNVERIFIED mapping, reported in meta)."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from forge_interfaces.cad import Process
from forge_interfaces.findings import CheckReport, Level, Severity

from cadforge import guards
from cadforge.loop import subset

ALWAYS_NOT_EVALUATED = ["FAST-*", "FIT-*", "ASM-CONTACT-01 (no declared mates in a file)", "ASM-COAX-01",
                        "ASM-SEQ-01", "ASM-MOTION-01", "ASM-KEEPOUT-01", "EXP-STEP-01", "EXP-FCSTD-01"]
FDM_NOT_EVALUATED = ["FDM-HOLE-02/03", "FDM-PIN-01", "FDM-FEAT-01", "FDM-BASE-01", "FDM-INS-01"]


def rules_run(kind: str, process: Process, n_solids: int) -> tuple[list[str], list[str]]:
    """(rules evaluated, rules NOT evaluated) by the builtin audit for this file kind / process / solid count."""
    ev, nev = ["PART-VALID-01"], []
    if process is Process.fdm:
        ev += ["FDM-OVH-01", "FDM-BRG-01", "FDM-WALL-01", "FDM-BED-01",
               "FDM-HOLE-01" if kind == "brep" else "FDM-HOLE-01 (mesh: round vertical holes only)"]
        nev += FDM_NOT_EVALUATED
    elif process is Process.cnc:
        nev += ["CNC-* (process cnc: no CNC rules in the builtin audit)"]
    elif process is Process.sheet:
        nev += ["SM-* (process sheet: no sheet-metal rules in the builtin audit)"]
    else:
        nev += [f"process {process.value}: no process rules in the builtin audit"]
    if n_solids > 1:
        if kind == "brep":
            ev += ["ASM-INT-01", "ASM-CLR-01 (near-miss WARN)"]
        else:
            nev += ["ASM-INT-01 (STL/3MF: no pair checks)", "ASM-CLR-01 (STL/3MF: no pair checks)"]
    return ev, nev + ALWAYS_NOT_EVALUATED


FC_EXPORT = r'''
import json, os, traceback
SRC, OUT = __SRC__, __OUT__
res = {"leaves": [], "joints": [], "skipped": [], "link_targets": [], "notes": []}
try:
    import FreeCAD as App, Part
    doc = App.openDocument(SRC)
    NON_SOLID = ("App::Origin", "App::Line", "App::Plane", "App::Point", "App::VarSet", "App::OriginFeature",
                 "App::Annotation", "App::TextDocument", "App::FeaturePython", "App::MaterialObjectPython")
    ATTACH = ("AttachmentSupport", "Support", "ExpressionEngine", "Group", "Tip", "Origin")

    def is_link(o):
        return o.TypeId.startswith("App::Link")

    def final(o):
        try:
            return o.getLinkedObject(True) or o
        except Exception:
            return o

    def is_container(o):
        t = o.TypeId
        if t == "PartDesign::Body":
            return False
        if t in ("App::Part", "App::DocumentObjectGroup", "App::LinkGroup") or t.startswith("Assembly::"):
            return True
        try:
            return bool(o.hasExtension("App::GroupExtension"))
        except Exception:
            return False

    def same(v, o):
        return getattr(v, "FullName", None) == o.FullName

    def refers(v, o):
        if isinstance(v, (list, tuple)):
            return any(refers(x, o) for x in v)
        return v is not None and same(v, o)

    def consumes(p, o):
        """p takes o's shape as an INPUT (boolean base/tool, extrusion base, compound member); attachments,
        expressions and group membership do not count."""
        t = p.TypeId
        if is_link(p) or is_container(p) or t == "PartDesign::Body" or t.startswith(("Sketcher::", "Assembly::")):
            return False
        if hasattr(p, "JointType") or not hasattr(p, "Shape"):
            return False
        for name in p.PropertiesList:
            if name in ATTACH:
                continue
            try:
                typ = p.getTypeIdOfProperty(name)
            except Exception:
                continue
            if typ.startswith(("App::PropertyLink", "App::PropertyXLink")) and refers(getattr(p, name, None), o):
                return True
        return False

    def consumed(o):
        return any(consumes(p, o) for p in o.InList)

    def link_target(o):
        return any(is_link(p) and same(getattr(p, "LinkedObject", None), o) for p in o.InList
                   if getattr(p, "LinkedObject", None) is not None)

    def top_level(o):
        for fn in ("getParentGeoFeatureGroup", "getParentGroup"):
            try:
                if getattr(o, fn)() is not None:
                    return False
            except Exception:
                pass
        return True

    def shape_leaf(o):
        t = o.TypeId
        if t in NON_SOLID or t.startswith(("Sketcher::", "Assembly::", "App::Origin")) or hasattr(o, "JointType"):
            return False
        if t.startswith("PartDesign::") and t != "PartDesign::Body":
            return False
        if t.startswith("Part::Part2DObject"):
            return False
        return hasattr(o, "Shape")

    used = set()

    def emit(top, sub, obj, fo):
        try:
            s = Part.getShape(top, sub, needSubElement=False, transform=True)
        except Exception as e:
            res["notes"].append(f"{top.Name}.{sub}: Part.getShape failed: {e}"[:300])
            return
        if s.isNull() or not s.Solids:
            return
        label = obj.Label
        if label in used:
            label = f"{label}@{top.Label}/{sub.rstrip('.')}" if sub else f"{label}@{obj.Name}"
        used.add(label)
        for i, sol in enumerate(s.Solids):
            name = label + (f"#{i}" if len(s.Solids) > 1 else "")
            p = os.path.join(OUT, f"leaf_{len(res['leaves'])}.brep")
            sol.exportBrep(p)
            res["leaves"].append({"name": name, "object": obj.Name, "type": fo.TypeId, "via_link": obj.Name != fo.Name,
                                  "path": (top.Name + "." + sub) if sub else top.Name, "brep": p})

    def walk(top, obj, sub, depth):
        if depth > 32:
            res["notes"].append(f"{top.Name}.{sub}: nesting deeper than 32, not walked")
            return
        fo = final(obj)
        if hasattr(fo, "JointType") or hasattr(obj, "JointType"):
            return
        if not is_link(obj) and consumed(obj):
            res["skipped"].append(obj.Name)
            return
        if is_container(fo) or (is_link(obj) and int(getattr(obj, "ElementCount", 0) or 0) > 0):
            try:
                names = list(obj.getSubObjects())
            except Exception as e:
                res["notes"].append(f"{obj.Name}: getSubObjects failed: {e}"[:200])
                names = []
            for nm in names:
                try:
                    ch = obj.getSubObject(nm, retType=1)
                except Exception:
                    ch = None
                if ch is not None:
                    walk(top, ch, sub + nm, depth + 1)
            return
        if shape_leaf(fo):
            emit(top, sub, obj, fo)

    for o in doc.Objects:
        if hasattr(o, "JointType"):
            res["joints"].append({"name": o.Name, "label": o.Label, "type": str(o.JointType)})
    for o in doc.Objects:
        if not top_level(o):
            continue
        if link_target(o):
            res["link_targets"].append(o.Name)
            continue
        walk(o, o, "", 0)
except Exception:
    res["error"] = traceback.format_exc()[-1500:]
with open(os.path.join(OUT, "fc_manifest.json"), "w") as f:
    json.dump(res, f)
'''


MAX_SANDBOX_BREP_BYTES = 256 * 1024 ** 2     # one leaf BREP written by freecadcmd


def _sandbox_brep(name: object, root: str | Path) -> Any:
    """cq.Shape from a BREP file that sandbox output NAMES (a manifest entry), refused (guards.UnsafePath) unless it is
    a plain regular file inside the sandbox workdir `root`; parsed from its bytes."""
    import io

    import cadquery as cq
    p = guards.sandbox_file(name, root)
    return cq.Shape.importBrep(io.BytesIO(guards.read_regular_file(p, root, max_bytes=MAX_SANDBOX_BREP_BYTES)))


def load_fcstd(path: Path, timeout: float = 180) -> tuple[list[tuple[str, Any]], dict]:
    from forge_interfaces.env import freecadcmd
    from forge_interfaces.sandbox import SandboxSpec

    from cadforge.loop.sandbox_compat import run_subprocess
    exe = freecadcmd()
    if not exe:
        raise FileNotFoundError("freecadcmd not found (set FREECADCMD)")
    wd = tempfile.mkdtemp(prefix="cf_fc_")
    script = FC_EXPORT.replace("__SRC__", repr(str(Path(path).resolve()))).replace("__OUT__", repr(wd))
    res = run_subprocess(SandboxSpec(argv=[exe, str(Path(wd) / "fc_export.py")], timeout_s=timeout, workdir=wd,
                                     files={"fc_export.py": script},
                                     env={"FREECAD_QT_QPA_PLATFORM": "offscreen", "QT_QPA_PLATFORM": "offscreen",
                                          "APPDATA": str(Path(wd) / "appdata"),
                                          "LOCALAPPDATA": str(Path(wd) / "localappdata")}))
    man_p = Path(wd) / "fc_manifest.json"
    if res.timed_out or not os.path.lexists(man_p):
        raise RuntimeError(f"freecadcmd export failed (timed_out={res.timed_out}, rc={res.returncode}): "
                           f"{(res.stderr or res.stdout)[-500:]}")
    # SECURITY_TODO #5 (sibling): everything in wd was written by freecadcmd running on an UPLOADED document. The
    # manifest, and every BREP path it names, are read only as plain regular files inside wd (cadforge.guards: no
    # symlink / junction / hard link followed, a UNC or host path refused before it is touched, so it cannot make the
    # host authenticate over SMB either); the BREP bytes are then parsed from memory, never from a path.
    man = json.loads(guards.read_regular_file(man_p, wd).decode("utf-8"))
    if not isinstance(man, dict) or not isinstance(man.get("leaves", []), list):
        raise RuntimeError("freecadcmd export: malformed manifest")
    if man.get("error"):
        raise RuntimeError(f"freecadcmd export error: {str(man['error'])[-500:]}")
    leaves = [(lf["name"], _sandbox_brep(lf.get("brep") if isinstance(lf, dict) else None, wd))
              for lf in man["leaves"]]
    return leaves, {"joints": man.get("joints", []), "skipped": man.get("skipped", []),
                    "link_targets": man.get("link_targets", []), "fc_notes": man.get("notes", []),
                    "via_link": [lf["name"] for lf in man["leaves"] if lf.get("via_link")],
                    "joint_mapping": "UNVERIFIED: joints listed only, not mapped to mates"}


# SECURITY_TODO #6 (3MF bombs). The bytes cap and the byte pre-checks bound what is read; the model part is then
# STREAMED through guards.parse_xml (expat: any DTD / entity declaration refused at the parser whatever the encoding,
# only UTF-8 / UTF-16, elements counted as parsed), and only compact per-object arrays are kept: vertices,
# triangles, objects, meshes, components and build items are counted against `limits` WHILE parsing (no ElementTree,
# no per-element Python lists). The mesh limits then bound what is BUILT once every component is expanded (a
# "billion laughs" of components): counted per object once by guards.expanded_totals, BEFORE any expansion, and
# charged again while building. `cadforge check` passes the much lower CHECK_BUDGET limits (what it can measure).
MAX_3MF_MODEL_BYTES = 256 * 1024 ** 2        # decompressed model part (~3M triangles of XML; zip-bomb guard)
MESH_LIMITS = guards.MeshLimits(triangles=5_000_000, vertices=5_000_000, instances=10_000, depth=16)
MAX_3MF_XML_TAGS = MESH_LIMITS.triangles + MESH_LIMITS.vertices + 1_000_000   # '<' count: elements parsed
MAX_3MF_XML_DEPTH = 64                       # a 3MF model part nests ~6 deep
CHECK_BUDGET = guards.CheckBudget()          # what one `cadforge check` measures (solids, triangles, ray work)
_3MF_UNIT_MM = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}
_3MF_RECORDS = "objects / meshes / components / build items"


def _read_3mf_model(data: bytes, limits: guards.MeshLimits) -> tuple[dict, dict[str, dict], list]:
    """Stream the model part: (root attributes, {object id: {'name', 'meshes': [{'V': array d, 'F': array q}],
    'components': [(objectid, transform)]}}, build items [(objectid, transform)]). The same selection the reader
    always made: <object> anywhere, its direct <mesh> / <components> children, the FIRST <vertices> / <triangles>
    of a mesh, the root's direct <build> children's direct <item>s."""
    from array import array
    root_attrs: dict = {}
    objs: dict[str, dict] = {}
    items: list[tuple[Any, Any]] = []
    stack: list[tuple[str, Any]] = []
    n = {"vertices": 0, "triangles": 0, "records": 0}
    caps = {"vertices": limits.vertices, "triangles": limits.triangles, "records": 10 * limits.instances}

    def count(key: str, what: str) -> None:
        n[key] += 1
        if n[key] > caps[key]:
            raise guards.UnsafePath(f"3MF: model part has more than {caps[key]:,} {what} (budget): refused while "
                                    "parsing")

    def start(t: str, a: dict) -> None:
        pk, pv = stack[-1] if stack else (None, None)
        node: tuple[str, Any] = ("other", None)
        try:
            if pk is None:
                root_attrs.update(a)
                node = ("root", None)
            elif t == "object":
                count("records", _3MF_RECORDS)
                rec = {"name": a.get("name"), "meshes": [], "components": []}
                objs[a.get("id")] = rec
                node = ("object", rec)
            elif pk == "object" and t == "mesh":
                count("records", _3MF_RECORDS)
                m = {"V": array("d"), "F": array("q"), "vs": False, "ts": False}
                pv["meshes"].append(m)
                node = ("mesh", m)
            elif pk == "mesh" and t == "vertices" and not pv["vs"]:
                pv["vs"] = True
                node = ("vertices", pv)
            elif pk == "mesh" and t == "triangles" and not pv["ts"]:
                pv["ts"] = True
                node = ("triangles", pv)
            elif pk == "vertices" and t == "vertex":
                count("vertices", "vertices")
                pv["V"].extend((float(a["x"]), float(a["y"]), float(a["z"])))
            elif pk == "triangles" and t == "triangle":
                count("triangles", "triangles")
                pv["F"].extend((int(a["v1"]), int(a["v2"]), int(a["v3"])))
            elif pk == "object" and t == "components":
                node = ("components", pv)
            elif pk == "components" and t == "component":
                count("records", _3MF_RECORDS)
                pv["components"].append((a.get("objectid"), a.get("transform")))
            elif pk == "root" and t == "build":
                node = ("build", None)
            elif pk == "build" and t == "item":
                count("records", _3MF_RECORDS)
                items.append((a.get("objectid"), a.get("transform")))
        except (KeyError, TypeError, OverflowError) as e:
            raise ValueError(f"3MF: bad <{t}> element ({type(e).__name__}: {str(e)[:80]})") from None
        stack.append(node)

    guards.parse_xml(data, start, lambda _t: stack.pop(),
                     max_elements=min(MAX_3MF_XML_TAGS, limits.triangles + limits.vertices + 1_000_000),
                     max_depth=MAX_3MF_XML_DEPTH, what="3MF model part")
    return root_attrs, objs, items


def load_3mf(path: Path, limits: guards.MeshLimits = MESH_LIMITS) -> list[tuple[str, Any]]:
    """3MF core spec reader (zip + XML, stdlib only: trimesh's 3MF loader needs networkx, which this venv does not
    pin). One trimesh mesh per <build><item>, with components flattened and every transform applied (3MF matrices
    are 'm00 m01 m02 m10 m11 m12 m20 m21 m22 m30 m31 m32', row vectors: p' = [x y z 1] . M), scaled to mm.
    `limits` bound the parse and the expanded build (refused with a ValueError, never expanded)."""
    import zipfile

    import numpy as np
    import trimesh
    with zipfile.ZipFile(path) as z:
        rels = [n for n in z.namelist() if n.lower().endswith(".model")]
        if not rels:
            raise ValueError("3MF: no .model part in the archive")
        main = next((n for n in rels if n.lower() == "3d/3dmodel.model"), rels[0])
        if z.getinfo(main).file_size > MAX_3MF_MODEL_BYTES:
            raise ValueError(f"3MF: model part is {z.getinfo(main).file_size} bytes (> {MAX_3MF_MODEL_BYTES})")
        data = z.read(main)
    # cheap byte pre-checks (UTF-8); the parser refuses a DTD and counts elements whatever the encoding
    if re.search(rb"<!(DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("3MF: DTD / entity declarations are not allowed in a model part (refused, not parsed)")
    if data.count(b"<") > MAX_3MF_XML_TAGS:
        raise ValueError(f"3MF: model part has more than {MAX_3MF_XML_TAGS:,} XML tags (refused, not parsed)")
    root_attrs, objs, items = _read_3mf_model(data, limits)
    del data

    def mat(s: str | None):
        m = np.eye(4)
        if s:
            parts = s.split(None, 12)                 # at most 13 parts: a padded attribute is never split up
            if len(parts) != 12:
                raise ValueError(f"3MF: bad transform {s[:120]!r}")
            v = [float(x) for x in parts]
            m[:3, :3] = np.array(v[:9]).reshape(3, 3).T
            m[:3, 3] = v[9:12]
        return m
    scale = _3MF_UNIT_MM.get(root_attrs.get("unit", "millimeter"), None)
    if scale is None:
        raise ValueError(f"3MF: unknown unit {root_attrs.get('unit')!r}")

    def element(oid: str) -> dict:
        rec = objs.get(oid)
        if rec is None:
            raise ValueError(f"3MF: build item refers to unknown object {oid}")
        return rec

    arrays: dict[str, list[tuple[Any, Any]]] = {}

    def own_meshes(oid: str) -> list[tuple[Any, Any]]:
        """(V, F) of every <mesh> of the object, converted ONCE per object (instances reuse it)."""
        if oid not in arrays:
            arrays[oid] = [(np.frombuffer(m["V"], dtype=np.float64).reshape(-1, 3),
                            np.frombuffer(m["F"], dtype=np.int64).reshape(-1, 3)) for m in element(oid)["meshes"]]
        return arrays[oid]

    def components(oid: str) -> list[tuple[str, str | None]]:
        return element(oid)["components"]

    def own_size(oid: str) -> tuple[int, int]:
        ms = own_meshes(oid)
        return sum(len(V) for V, _F in ms), sum(len(F) for _V, F in ms)

    # the WHOLE file's expanded size, counted per object once (never by expanding): refused before building
    guards.check_mesh_budget(guards.expanded_totals([oid for oid, _t in items], own_size,
                                                    lambda o: [c for c, _t in components(o)],
                                                    max_depth=limits.depth), limits)
    spent = {"instances": 0, "vertices": 0, "triangles": 0}

    def charge(**kw: int) -> None:            # running budget while building (belt and braces)
        for k, n in kw.items():
            spent[k] += n
        guards.check_mesh_budget(spent, limits)

    def mesh_of(oid: str, T, depth: int = 0) -> list:
        if depth > limits.depth:
            raise ValueError(f"3MF: component nesting deeper than {limits.depth}")
        charge(instances=1)
        out = []
        for V, F in own_meshes(oid):
            charge(vertices=len(V), triangles=len(F))
            m = trimesh.Trimesh(vertices=V.copy(), faces=F.copy(), process=True)
            m.apply_transform(T)
            out.append(m)
        for cid, tr in components(oid):
            out += mesh_of(cid, T @ mat(tr), depth + 1)
        return out
    S = np.diag([scale, scale, scale, 1.0])
    solids: list[tuple[str, Any]] = []
    seen: dict[str, int] = {}
    for oid, transform in items:
        meshes = mesh_of(oid, S @ mat(transform))
        if not meshes:
            continue
        m = meshes[0] if len(meshes) == 1 else trimesh.util.concatenate(meshes)
        base = objs[oid]["name"] or f"object_{oid}"
        seen[base] = seen.get(base, 0) + 1
        solids.append((base if seen[base] == 1 else f"{base}#{seen[base]}", m))
    return solids


def _load(path: Path, mesh_limits: guards.MeshLimits = MESH_LIMITS) -> tuple[list[tuple[str, Any]], dict, str]:
    """(named solids, meta, kind 'brep'|'mesh'). `mesh_limits` bound the 3MF reader."""
    from cadforge.loop import geom as G
    suf = path.suffix.lower()
    if suf in (".step", ".stp"):
        return G.leaf_solids_from_step(path), {}, "brep"
    if suf == ".fcstd":
        leaves, meta = load_fcstd(path)
        return leaves, meta, "brep"
    if suf == ".brep":
        s = G.load_brep(path)
        sols = s.Solids()
        return [(f"solid_{i}" if len(sols) > 1 else path.stem, x) for i, x in enumerate(sols)], {}, "brep"
    if suf == ".3mf":
        return load_3mf(path, mesh_limits), {"reader": "cadforge 3MF reader (zip + XML)"}, "mesh"
    if suf in (".stl", ".obj", ".ply"):
        import trimesh
        loaded = trimesh.load(str(path), force="scene")
        out = []
        if hasattr(loaded, "graph") and hasattr(loaded, "geometry"):
            seen: dict[str, int] = {}
            for node in loaded.graph.nodes_geometry:          # one solid per placed node (3MF instances included)
                T, gname = loaded.graph.get(node)
                g = loaded.geometry[gname].copy()
                g.apply_transform(T)
                seen[gname] = seen.get(gname, 0) + 1
                out.append((str(gname) if seen[gname] == 1 else f"{gname}#{seen[gname]}", g))
        else:
            out.append((path.stem, loaded))
        return out, {}, "mesh"
    raise ValueError(f"unsupported file type {suf!r} (step, stp, fcstd, brep, stl, 3mf)")


def check_file_builtin(path: Path, process: Process = Process.fdm, press_fit: list[tuple[str, str]] | None = None,
                       thin_n: int = 1500, budget: guards.CheckBudget = CHECK_BUDGET) -> CheckReport:
    """`budget` (SECURITY_TODO #6 re-flag) bounds what this run measures: a 3MF is refused past budget.mesh_limits()
    before anything is built, any file with more solids / mesh triangles than the budget is refused before it is
    measured (guards.UnsafePath, `cadforge check` exit 2), a BREP solid whose tessellation would pass the triangle
    budget is not measured (CHECK-FAIL), and the thin-wall ray work of all solids together is capped - points it
    cannot pay for are CHECK-FAIL "not verified", never passed."""
    from cadforge.loop import geom as G
    path = Path(path)
    prof = subset.profile()
    findings, check_fail = [], []
    meta: dict[str, Any] = {"engine": "builtin-subset", "file": str(path), "process": process.value,
                            "frame": "file frame, +Z up = print orientation"}
    solids, extra, kind = _load(path, budget.mesh_limits())
    guards.check_solid_budget(len(solids), sum(len(getattr(s, "faces", ())) for _, s in solids)
                              if kind == "mesh" else 0, budget, what=path.name)
    tri_left, ray_left, seg_left = budget.triangles, budget.ray_pairs, budget.hole_segments
    meta.update(extra)
    meta["kind"] = kind
    meta["n_solids"] = len(solids)
    meta["rules_evaluated"], meta["rules_not_evaluated"] = rules_run(kind, process, len(solids))
    meta["solids"] = []
    pf = {frozenset(p) for p in (press_fit or [])}
    if not solids:
        check_fail.append("no solids found in the file")
    for name, s in solids:
        meas: dict[str, Any] = {}
        try:
            if kind == "brep":
                if tri_left <= 0:
                    check_fail.append(f"{name}: not measured: the tessellated solids pass the {budget.triangles:,} "
                                      "triangles one check measures")
                    continue
                meas["validity"] = G.validity(s)
                mesh = G.to_trimesh(s) if meas["validity"]["n_solids"] else None
                if mesh is not None:
                    tri_left -= len(mesh.faces)
                    if tri_left < 0:
                        check_fail.append(f"{name}: not measured: the tessellated solids pass the {budget.triangles:,} "
                                          "triangles one check measures")
                        continue
                if process is Process.fdm and mesh is not None:
                    meas["vholes"] = G.vertical_cylinders(s, "hole")
            else:
                mesh = s
                meas["validity"] = {"valid": bool(mesh.is_watertight), "n_solids": 1,
                                    "volume_mm3": float(abs(mesh.volume)), "watertight": bool(mesh.is_watertight),
                                    "bbox": [list(map(float, mesh.bounds[0])), list(map(float, mesh.bounds[1]))]}
                if process is Process.fdm:
                    hs: dict[str, Any] = {}
                    meas["vholes"] = G.mesh_vertical_holes(mesh, max_segments=max(seg_left, 0), stats=hs)
                    seg_left -= hs["segments"]
                    if not hs["complete"]:
                        check_fail.append(f"{name}: FDM-HOLE-01 mesh sections examined at {hs['levels_done']} of "
                                          f"{hs['levels']} heights only (this check's budget of "
                                          f"{budget.hole_segments:,} section segments is spent): the holes above "
                                          "are NOT verified")
            if process is Process.fdm and mesh is not None:
                meas["overhangs"] = G.overhang_regions(mesh, float(prof.get("overhang_max_deg", 45)))
                meas["bridges"] = G.bridge_regions(mesh)
                th = meas["thin"] = G.thin_wall_points(mesh, subset.LIMITS["wall_warn"], n=thin_n,
                                                       max_pairs=max(ray_left, 0),
                                                       batch_pairs=budget.ray_batch_pairs)
                ray_left -= th["pairs"]
                if th["n_measured"] < th["n_sampled"]:
                    check_fail.append(f"{name}: FDM-WALL-01 thin-wall rays cast at {th['n_measured']} of "
                                      f"{th['n_sampled']} sample points only (this check's ray budget of "
                                      f"{budget.ray_pairs:,} ray x triangle pairs is spent): the walls at the other "
                                      "points are NOT verified")
        except Exception as e:   # noqa: BLE001 - a measurement failure is a CHECK-FAIL, never a pass
            check_fail.append(f"{name}: measurement failed ({type(e).__name__}: {str(e)[:200]})")
            continue
        v = meas["validity"]
        meta["solids"].append({"name": name, "volume_mm3": round(v.get("volume_mm3") or 0, 3), "bbox": v.get("bbox")})
        findings += subset.part_findings(name, meas, process=process.value, prof=prof)
    if kind == "brep" and len(solids) > 1:
        c_req = float(prof.get("clearance_static", 0.30))
        boxes = [G.bbox(s) for _, s in solids]
        pairs = 0
        for i in range(len(solids)):
            for j in range(i + 1, len(solids)):
                if not G.aabb_overlap(boxes[i], boxes[j], grow=c_req + 0.01):
                    continue
                pairs += 1
                (a, sa), (b, sb) = solids[i], solids[j]
                rec: dict[str, Any] = {}
                try:
                    rec.update(G.common_volume(sa, sb, fuzzy=subset.LIMITS["fuzzy"]))
                    rec.update(G.min_distance(sa, sb))
                except G.CheckFailed as e:
                    check_fail.append(f"ASM-INT-01 {a}/{b}: {str(e)[:200]}")
                    continue
                findings += subset.pair_findings(a, b, rec, mated=False, press_fit=frozenset((a, b)) in pf,
                                                 c_req=c_req, audit=True)
        meta["pairs_checked"] = pairs
    level = Level.asm if len(solids) > 1 else Level.part
    return CheckReport(subject=str(path), level=level, findings=findings, check_fail=check_fail,
                       rules_version=_rules_version(), profile=subset.profile_label(prof), meta=meta)


def _rules_version() -> str:
    from cadforge.rules import RULES_VERSION
    return RULES_VERSION


def check_file(path: Path, process: Process = Process.fdm, press_fit: list[tuple[str, str]] | None = None,
               engine: str = "auto") -> CheckReport:
    if engine in ("auto", "core"):
        try:
            from cadforge.audit import check_file as core_check
            rep = core_check(Path(path), process)
            rep.meta = {**rep.meta, "engine": rep.meta.get("engine", "core")}
            if press_fit:
                rep.meta["press_fit_ignored"] = "core audit takes no press-fit list here"
            return rep
        except NotImplementedError:
            if engine == "core":
                return CheckReport(subject=str(path), level=Level.exp, rules_version=_rules_version(),
                                   check_fail=["core audit (cadforge.audit.check_file) not implemented"],
                                   meta={"engine": "core"})
    return check_file_builtin(Path(path), process, press_fit)


def format_report(rep: CheckReport) -> str:
    m = rep.meta
    lines = [f"cadforge check: {rep.subject}",
             f"  engine {m.get('engine')} | process {m.get('process', '?')} | profile {rep.profile} | "
             f"rules {rep.rules_version}",
             f"  solids {m.get('n_solids', '?')}" + (f" | pairs checked {m['pairs_checked']}"
                                                     if "pairs_checked" in m else "")]
    for s in (m.get("solids") or [])[:30]:
        lines.append(f"    - {s['name']}: {s['volume_mm3']} mm3")
    order = {Severity.ERROR: 0, Severity.WARN: 1, Severity.INFO: 2}
    fs = sorted(rep.findings, key=lambda f: (order[f.severity], f.rule))
    if fs:
        lines.append("  findings:")
    for f in fs:
        at = "" if f.at is None else " at [" + ", ".join(f"{c:.2f}" for c in f.at) + "]"
        lines.append(f"    {f.severity.value:5} {f.rule:15} {', '.join(f.targets)}: {f.msg}{at}")
        if f.fix_hint and f.severity is Severity.ERROR:
            lines.append(f"          fix: {f.fix_hint}  [src {', '.join(f.src)}; conf {f.conf.value}]")
    for c in rep.check_fail:
        lines.append(f"    CHECK-FAIL {c}")
    if m.get("joints"):
        lines.append(f"  FreeCAD joints (listed, not mapped): {', '.join(j['label'] for j in m['joints'])}")
    if m.get("rules_not_evaluated"):
        lines.append("  NOT evaluated by this engine: " + ", ".join(m["rules_not_evaluated"]))
    n_e, n_w = len(rep.errors), len(rep.warnings)
    verdict = ("CLEAN on the evaluated rules" if rep.is_clean else
               f"NOT CLEAN: {n_e} ERROR, {len(rep.check_fail)} CHECK-FAIL")
    lines.append(f"  result: {verdict}; {n_w} WARN")
    return "\n".join(lines)
