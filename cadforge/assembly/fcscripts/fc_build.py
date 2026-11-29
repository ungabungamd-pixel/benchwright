# Runs INSIDE freecadcmd (FreeCAD's own Python; stdlib + FreeCAD modules only). Not importable from the venv.
# Job: JSON file named by the FC_JOB environment variable. Writes job["result"] (JSON).
#   mode "import": Import.insert the STEP, dump every leaf (label, volume, global placement, centre of mass, bbox)
#                  and write each leaf's WORLD shape as BREP (A15 FreeCAD side)
#   mode "build":  import + match leaves to the engine's leaves BY PLACEMENT AND VOLUME (never by label), build
#                  Assembly::AssemblyObject + JointGroup + GroundedJoint + one Fixed/Revolute/Slider joint per
#                  placement-tree mate (explicit Placement1/2), App::VarSet "Params", save the FCStd (A16 input)
#   mode "check":  open the FCStd, solve(), measure how far every part moved, perturbation self-test (A16)
#   mode "version": App.Version()
import json
import math
import os
import traceback

JOB = json.load(open(os.environ["FC_JOB"], encoding="utf-8"))
RES = {"ok": False}


def mat_of(plc):
    m = plc.toMatrix()
    return [[m.A11, m.A12, m.A13, m.A14], [m.A21, m.A22, m.A23, m.A24], [m.A31, m.A32, m.A33, m.A34],
            [0.0, 0.0, 0.0, 1.0]]


def delta(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(4))


def placement_of(m):
    import FreeCAD as App
    return App.Placement(App.Matrix(m[0][0], m[0][1], m[0][2], m[0][3], m[1][0], m[1][1], m[1][2], m[1][3],
                                    m[2][0], m[2][1], m[2][2], m[2][3], 0, 0, 0, 1))


def import_leaves(step):
    import FreeCAD as App
    import Import
    doc = App.newDocument("imp")
    Import.insert(step, doc.Name, merge=False, useLinkGroup=False, mode=0)
    doc.recompute()
    leaves = []
    for o in doc.Objects:
        if o.TypeId != "Part::Feature" or o.Shape.isNull() or o.Shape.Volume <= 1e-9:
            continue
        gp = o.getGlobalPlacement()
        world = o.Shape.copy()
        world.Placement = gp
        bb = world.BoundBox
        leaves.append({"obj": o, "label": o.Label, "name": o.Name, "volume": o.Shape.Volume,
                       "placement": mat_of(gp), "com": list(world.CenterOfMass) if world.Solids else None,
                       "bbox": [[bb.XMin, bb.YMin, bb.ZMin], [bb.XMax, bb.YMax, bb.ZMax]], "world": world})
    return doc, leaves


def match(engine_leaves, fc_leaves, vol_tol, plc_tol):
    """Greedy: for each engine leaf the closest FreeCAD leaf by placement among those with matching volume."""
    used, mapping, unmatched = set(), {}, []
    for el in engine_leaves:
        best, best_d = None, None
        for i, fl in enumerate(fc_leaves):
            if i in used:
                continue
            if abs(fl["volume"] - el["volume"]) > vol_tol * max(el["volume"], 1e-9):
                continue
            d = delta(fl["placement"], el["T"])
            if best_d is None or d < best_d:
                best, best_d = i, d
        if best is None or best_d > plc_tol:
            unmatched.append({"leaf": el["name"], "closest_delta": best_d})
            continue
        used.add(best)
        mapping[el["name"]] = best
    return mapping, unmatched, [i for i in range(len(fc_leaves)) if i not in used]


def do_import():
    _doc, leaves = import_leaves(JOB["step"])
    out = []
    for i, l in enumerate(leaves):
        path = os.path.join(JOB["workdir"], f"leaf_{i:03d}.brep")
        l["world"].exportBrep(path)
        out.append({k: l[k] for k in ("label", "name", "volume", "placement", "com", "bbox")} | {"brep": path})
    RES.update(leaves=out, ok=True)


def do_build():
    import FreeCAD as App
    import JointObject
    _doc, fl = import_leaves(JOB["step"])
    mapping, unmatched, extra = match(JOB["leaves"], fl, JOB["volume_rel_tol"], JOB["placement_tol"])
    RES.update(unmatched=unmatched, extra=[fl[i]["label"] for i in extra],
               mapping={k: fl[v]["label"] for k, v in mapping.items()})
    adoc = App.newDocument(JOB["doc_name"])
    asm = adoc.addObject("Assembly::AssemblyObject", "Assembly")
    jg = asm.newObject("Assembly::JointGroup", "Joints")
    objs = {}
    for name, idx in mapping.items():
        src = fl[idx]
        f = asm.newObject("Part::Feature", "L_" + name.replace("/", "__"))
        f.Label = name
        shp = src["obj"].Shape.copy()
        shp.Placement = App.Placement()
        f.Shape = shp
        f.Placement = src["obj"].getGlobalPlacement()
        objs[name] = f
    adoc.recompute()
    ground = JOB["ground"]
    if ground not in objs:
        raise RuntimeError(f"ground leaf {ground!r} was not matched in the STEP")
    g = jg.newObject("App::FeaturePython", "GroundedJoint")
    JointObject.GroundedJoint(g, objs[ground])
    fmt = JOB["ref_format"]
    made = []
    for j in JOB["joints"]:
        o1, o2 = objs.get(j["obj1"]), objs.get(j["obj2"])
        if o1 is None or o2 is None:
            made.append({"joint": j["name"], "skipped": "object not matched"})
            continue
        jo = jg.newObject("App::FeaturePython", "J_" + j["name"])
        JointObject.Joint(jo, JointObject.JointTypes.index(j["type"]))
        jo.Detach1 = True
        jo.Detach2 = True
        if fmt == "1.0":                                 # FreeCAD 1.0: (assembly, ["Obj.Face1", "Obj.Vertex1"])
            jo.Reference1 = (asm, [o1.Name + ".Face1", o1.Name + ".Vertex1"])
            jo.Reference2 = (asm, [o2.Name + ".Face1", o2.Name + ".Vertex1"])
        else:                                            # FreeCAD 1.1+: (object, ["Face1", "Vertex1"])
            jo.Reference1 = (o1, ["Face1", "Vertex1"])
            jo.Reference2 = (o2, ["Face1", "Vertex1"])
        W = placement_of(j["frame"])
        jo.Placement1 = o1.Placement.inverse().multiply(W)
        jo.Placement2 = o2.Placement.inverse().multiply(W)
        made.append({"joint": j["name"], "type": j["type"], "obj1": o1.Name, "obj2": o2.Name})
    params = JOB.get("params") or {}
    if params:
        v = adoc.addObject("App::VarSet", "Params")
        for k, val in params.items():
            prop = "p_" + "".join(c if c.isalnum() else "_" for c in k)
            v.addProperty("App::PropertyFloat", prop, "Params", k)
            setattr(v, prop, float(val))
    adoc.recompute()
    adoc.saveAs(JOB["out"])
    RES.update(ok=True, joints=made, n_parts=len(objs), saved=os.path.exists(JOB["out"]))


def do_check():
    import FreeCAD as App
    import JointObject  # noqa: F401 - restores the joint proxies
    doc = App.openDocument(JOB["fcstd"])
    asms = [o for o in doc.Objects if o.TypeId == "Assembly::AssemblyObject"]
    if not asms:
        raise RuntimeError("no Assembly::AssemblyObject in the document")
    asm = asms[0]
    parts = [o for o in asm.Group if o.TypeId == "Part::Feature"]
    joints = [o for o in doc.Objects if o.TypeId == "App::FeaturePython" and o.Name.startswith(("J_", "Grounded"))]
    grounded = set()
    moving_joint = {}
    for j in joints:
        if hasattr(j, "ObjectToGround") and j.ObjectToGround is not None:
            grounded.add(j.ObjectToGround.Name)
        elif hasattr(j, "JointType"):
            for ref in ("Reference1", "Reference2"):
                r = getattr(j, ref, None)
                if not r:
                    continue
                obj, subs = r[0], r[1]
                name = subs[0].split(".")[0] if (subs and "." in subs[0]) else obj.Name
                moving_joint.setdefault(name, set()).add(str(j.JointType))
    before = {o.Name: mat_of(o.Placement) for o in parts}
    rc = asm.solve()
    after = {o.Name: mat_of(o.Placement) for o in parts}
    moves = {n: delta(before[n], after[n]) for n in before}
    RES.update(solve_rc=rc, max_move=max(moves.values()) if moves else 0.0,
               moved=[n for n, d in moves.items() if d > JOB["move_tol"]], n_parts=len(parts),
               grounded=sorted(grounded), version=list(App.Version()[:3]))
    # perturbation self-test: move one part at a time, solve, it must come back (restored afterwards)
    tests = []
    for o in parts:
        if o.Name in grounded:
            continue
        kinds = moving_joint.get(o.Name, set())
        if not kinds:
            continue
        p0 = o.Placement
        m0 = mat_of(p0)
        if kinds <= {"Fixed"}:
            o.Placement = App.Placement(p0.Base + App.Vector(7.0, -5.0, 9.0),
                                        App.Rotation(20, 10, 5).multiply(p0.Rotation))
            rc2 = asm.solve()
            back = delta(mat_of(o.Placement), m0)
        else:
            # a moving joint keeps its free motion: perturb by a translation and require the part to return
            # onto the joint (positions restored up to the free coordinate is not testable generically, so the
            # check is that the solver changed the perturbed placement back toward the start)
            o.Placement = App.Placement(p0.Base + App.Vector(3.0, 3.0, 3.0), p0.Rotation)
            rc2 = asm.solve()
            back = delta(mat_of(o.Placement), m0)
        tests.append({"part": o.Label, "joint_types": sorted(kinds), "rc": rc2, "back_delta": back})
        o.Placement = p0
        asm.solve()
    RES.update(perturbation=tests, ok=True)


def do_version():
    import FreeCAD as App
    RES.update(version=list(App.Version()[:3]), ok=True)


try:
    {"import": do_import, "build": do_build, "check": do_check, "version": do_version}[JOB["mode"]]()
except Exception:
    RES["error"] = traceback.format_exc()[-3000:]
open(JOB["result"], "w", encoding="utf-8").write(json.dumps(RES, indent=1, default=str))
