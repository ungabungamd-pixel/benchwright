"""Trusted measurement entry point, run as a subprocess (timeout, scrubbed env) by the Phase-1 plumbing engines:

    python -I -m cadforge.loop.measure part <part.brep> <request.json> <out.json>
    python -I -m cadforge.loop.measure asm <request.json> <out.json>

No LLM-written code runs here: it only loads BREP files the untrusted step wrote and measures them (OCCT can crash
or hang on bad shapes, hence the subprocess). The parent turns the JSON into Findings (cadforge.loop.subset)."""
from __future__ import annotations

import json
import sys
import traceback


def measure_part(brep: str, req: dict) -> dict:
    from cadforge.loop import geom as G
    shape = G.load_brep(brep)
    out: dict = {"validity": G.validity(shape), "ports": {}, "port_origins": {}}
    if not out["validity"]["n_solids"]:
        return out
    for name, p in (req.get("ports") or {}).items():
        out["port_origins"][name] = p["origin"]
        t = p["type"]
        if t == "face":
            ok = G.face_port_evidence(shape, p["origin"], p["z"])
        elif t in ("shaft", "boss"):
            ok = G.cylinder_port_evidence(shape, p["origin"], p["z"], p.get("d"), "boss")
        else:
            out["ports"][name] = "not_evaluated"
            continue
        out["ports"][name] = "ok" if ok else "missing"
    if req.get("process", "fdm") == "fdm":
        prof = req.get("profile") or {}
        mesh = G.to_trimesh(shape)
        out["overhangs"] = G.overhang_regions(mesh, float(prof.get("overhang_max_deg", 45)))
        out["bridges"] = G.bridge_regions(mesh)
        out["vholes"] = G.vertical_cylinders(shape, "hole")
        if req.get("thin", True):
            out["thin"] = G.thin_wall_points(mesh, float(req.get("wall_warn", 1.2)), n=int(req.get("thin_n", 1500)))
    return out


def measure_asm(req: dict) -> dict:
    from cadforge.loop import geom as G
    shapes = {}
    for name, p in req["parts"].items():
        s = G.load_brep(p["brep"])
        shapes[name] = G.transformed(s, p["T"]) if p.get("T") else s
    boxes = {n: G.bbox(s) for n, s in shapes.items()}
    c_req = float(req.get("c_req", 0.3))
    names = sorted(shapes)
    pairs = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if not G.aabb_overlap(boxes[a], boxes[b], grow=c_req + 0.01):
                continue
            rec: dict = {"a": a, "b": b}
            try:
                rec.update(G.common_volume(shapes[a], shapes[b], fuzzy=float(req.get("fuzzy", 1e-5))))
            except G.CheckFailed as e:
                rec["check_fail"] = str(e)
            try:
                rec.update(G.min_distance(shapes[a], shapes[b]))
            except G.CheckFailed as e:
                rec.setdefault("check_fail", str(e))
            pairs.append(rec)
    return {"pairs": pairs, "bboxes": boxes, "n_parts": len(names),
            "pairs_checked": len(names) * (len(names) - 1) // 2}


def inspect_part(brep: str, what: str, z: str) -> dict:
    from cadforge.loop import geom as G
    shape = G.load_brep(brep)
    if what == "faces":
        faces = []
        for f in shape.Faces()[:60]:
            c = f.Center()
            row = {"type": f.geomType(), "area": round(f.Area(), 3), "center": [round(v, 3) for v in c.toTuple()]}
            if f.geomType() == "PLANE":
                row["normal"] = [round(v, 4) for v in f.normalAt().toTuple()]
            faces.append(row)
        return {"n_faces": len(shape.Faces()), "faces": faces}
    if what == "section":
        import cadquery as cq
        bb = shape.BoundingBox()
        zz = float(z) if z else (bb.zmin + bb.zmax) / 2
        faces = cq.Workplane().add(shape).section(zz).faces().vals()
        if not faces:
            return {"z": zz, "area_mm2": 0.0, "note": "no material at this height"}
        regions = []
        for f in faces[:20]:
            fb = f.BoundingBox()
            regions.append({"area_mm2": round(f.Area(), 3),
                            "bounds_xy": [round(v, 3) for v in (fb.xmin, fb.ymin, fb.xmax, fb.ymax)],
                            "n_holes": len(f.innerWires())})
        return {"z": zz, "area_mm2": round(sum(f.Area() for f in faces), 3), "regions": regions}
    return {"error": f"unknown inspect mode {what}"}


def export_step(req: dict) -> dict:
    import cadquery as cq
    from cadforge.loop import geom as G
    asm = cq.Assembly(name=req.get("name", "assembly"))
    for name, p in req["parts"].items():
        asm.add(G.load_brep(p["brep"]), name=name, loc=G.location(p["T"]))
    asm.export(req["step"])
    return {"written": req["step"]}


def core_part(raw_brep: str, req: dict) -> dict:
    """Hybrid engine: stamp the interface features (cadforge.features, AF-1) and run the CORE part checks
    (cadforge.checks.run_part_checks with cadforge.rules) on the stamped solid; write the stamped BREP."""
    from forge_interfaces.cad import Contract, NodeSpec
    from forge_interfaces.layout import ProjectLayout
    from forge_interfaces.yamlio import load_model

    from cadforge import checks, features, profiles, rules, stubs
    from cadforge.loop import geom as G
    layout = ProjectLayout(__import__("pathlib").Path(req["project"]))
    contract = load_model(layout.contract(req["part"]), Contract)
    params = {k: float(v) for k, v in req["params"].items()}
    prof = profiles.load_profile()
    shape = G.load_brep(raw_brep)
    stamped, tags = features.stamp_features(shape, contract, params, prof)
    stub_map = {}
    if req.get("node"):
        spec = load_model(layout.node_yaml(req["node"]), NodeSpec)
        cons = {p: load_model(layout.contract(p), Contract) for p in spec.parts if layout.contract(p).is_file()}
        stub_map = stubs.make_stubs(spec, req["part"], cons)
    ctx = checks.PartContext(shape=stamped, contract=contract, params=params, profile=prof, tags=tags,
                             stubs=stub_map, body_src=req.get("body"),
                             last_accepted_volume=req.get("last_accepted_volume"))
    rows = rules.load_rules()
    rep = checks.run_part_checks(ctx, rows, rules_version=req.get("rules_version"))
    stamped.exportBrep(req["stamped_out"])
    return {"report": json.loads(rep.model_dump_json()), "validity": G.validity(stamped), "tags": tags[:50],
            "stubs": sorted(stub_map), "profile": rep.profile}


def main(argv: list[str] | None = None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if a[0] == "part":
            brep, req_p, out_p = a[1:4]
            res = measure_part(brep, json.load(open(req_p, encoding="utf-8")))
        elif a[0] == "asm":
            req_p, out_p = a[1:3]
            res = measure_asm(json.load(open(req_p, encoding="utf-8")))
        elif a[0] == "inspect":
            brep, what, z, out_p = a[1:5]
            res = inspect_part(brep, what, z)
        elif a[0] == "export":
            req_p, out_p = a[1:3]
            res = export_step(json.load(open(req_p, encoding="utf-8")))
        elif a[0] == "corepart":
            brep, req_p, out_p = a[1:4]
            res = core_part(brep, json.load(open(req_p, encoding="utf-8")))
        else:
            print(f"unknown mode {a[0]!r}", file=sys.stderr)
            return 2
    except Exception:   # noqa: BLE001 - reported to the parent as a measurement failure (CHECK-FAIL)
        res = {"measure_error": traceback.format_exc()[-1500:]}
        out_p = a[-1]
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(res, f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
