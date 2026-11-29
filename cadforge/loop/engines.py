"""Engines: what the loops call to BUILD/MEASURE a part and to ASSEMBLE/CHECK a node. The loops only see these
protocols, so the same builder/integrator code runs against

  core      cadforge.runner inside cadforge.sandbox (untrusted), then the same trusted subprocess as hybrid
            (features + stubs + checks), assemble + autofix + validate + export + freeze through the core. Any
            NotImplementedError inside the core becomes a CHECK-FAIL entry in the report - never a pass.
            complete = True. UNVERIFIED against the real runner, so 'auto' never selects it (CORE_ADAPTER_VERIFIED).
  hybrid    the LLM body runs in the Phase-1 sandbox (this package), then the core stamping + part checks run in a
            trusted subprocess; assembly/export/freeze through the core. complete = True.
  plumbing  Phase-1 subset on REAL geometry (this package): the LLM body runs in a sandboxed subprocess, a separate
            trusted subprocess measures the BREP (cadforge.loop.measure), findings come from cadforge.loop.subset.
            No feature stamping, no fasteners/fits/stubs. complete = False: a plumbing report can make a part
            'accepted (subset)' but NEVER a node or job 'clean'.
  (tests)   scripted fakes implementing the same protocol (tests/…/fakes.py).

select_engines('auto') picks hybrid when the core part/assembly entry points answer, otherwise plumbing (core only
once its adapter is verified against the real runner)."""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import inspect
import json
import math
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from forge_interfaces.approval import split_waivers
from forge_interfaces.cad import (AssemblyReport, BuildReport, ChangeOp, ChangeOrder, Contract, MateType, NodeSpec,
                                  PrintInfo)
from forge_interfaces.findings import Finding, Level, Severity, ValidationResult
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.sandbox import SandboxSpec
from forge_interfaces.yamlio import dump_model

from cadforge.loop import acceptance
from cadforge.loop import project as prj
from cadforge.loop import subset
from cadforge.loop.sandbox_compat import SandboxUnavailable, python, run_subprocess, run_untrusted

Mat = list[list[float]]


class PartEngine(Protocol):
    name: str
    complete: bool

    def build(self, layout: ProjectLayout, part: str, code: str, build_n: int) -> BuildReport: ...
    def inspect(self, layout: ProjectLayout, part: str, what: str, z: float | None = None) -> dict: ...
    def lookup(self, table: str, key: str) -> dict: ...


class AssemblyEngine(Protocol):
    name: str
    complete: bool

    def assemble(self, layout: ProjectLayout, node: str, round: int = 1) -> AssemblyReport: ...
    def auto_fix(self, layout: ProjectLayout, node: str, report: AssemblyReport) -> list[ChangeOrder]: ...
    def validate_orders(self, layout: ProjectLayout, node: str, orders: list[ChangeOrder],
                        failing_rules: set[str]) -> ValidationResult: ...
    def apply_orders(self, layout: ProjectLayout, node: str, orders: list[ChangeOrder]) -> dict: ...
    def inspect_failure(self, layout: ProjectLayout, node: str, report: AssemblyReport, index: int) -> dict: ...
    def export(self, layout: ProjectLayout, node: str, formats: list[str]) -> dict: ...
    # export() -> {"written": {fmt: path}, "status": "clean" | "clean-no-fcstd" | "not-clean" | None (A15/A16 not
    #              evaluated), "blocking": [finding rows], "check_fail": [...], "error": str (optional)}
    def engcalc(self, name: str, args: dict) -> dict: ...
    # optional: freeze(layout, node, report) -> {"core": bool, "files": {...}} (cadforge.export.freeze_node for a
    # sub-assembly); engines without it get only the loop's freeze record (a parent cannot load such a child).


# --------------------------------------------------------------------------------------------- shared helpers
def rules_version() -> str:
    from cadforge.rules import RULES_VERSION
    return RULES_VERSION


def cq_version() -> str:
    try:
        return importlib.metadata.version("cadquery")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def content_hash(contract: Contract, params: dict[str, float], code: str) -> str:
    """HARNESS_DESIGN §3.3.2 caching key: sha256(contract + used param values + body.py + rules.lock + cq version).
    Uses cadforge.cache.build_key when the core implements it."""
    try:
        from cadforge.cache import build_key
        return build_key(contract, params, code, rules_version(), cq_version())
    except NotImplementedError:
        pass
    blob = json.dumps({"contract": dump_model(contract), "params": {k: params[k] for k in sorted(params)},
                       "body": code, "rules": rules_version(), "cq": cq_version()}, sort_keys=True)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def lookup_standard(table: str, key: str) -> dict:
    try:
        from cadforge.tables import lookup_standard as lk
        r = lk(table, key)
        return dump_model(r) if hasattr(r, "model_dump") else dict(r)
    except NotImplementedError:
        return {"error": "lookup_standard unavailable: cadforge/tables are not built yet (step P0). Do not guess "
                         "values; leave stamped sizes to the harness."}
    except KeyError as e:
        return {"error": f"unknown table/key: {e}"}


def _measure(args: list[str], files: dict[str, str] | None = None, timeout: float = 120,
             workdir: str | None = None) -> dict:
    """Run cadforge.loop.measure in a subprocess (trusted code; still timed out + scrubbed env)."""
    wd = workdir or tempfile.mkdtemp(prefix="cf_meas_")
    out = str(Path(wd) / "measure_out.json")
    spec = SandboxSpec(argv=[python(), "-I", "-m", "cadforge.loop.measure", *args, out], timeout_s=timeout,
                       workdir=wd, files=files or {})
    res = run_subprocess(spec)
    if res.timed_out:
        return {"measure_error": f"measurement timed out after {timeout} s"}
    try:
        return json.loads(Path(out).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"measure_error": f"measurement produced no result (rc={res.returncode}): {res.stderr[-600:]}"}


# --------------------------------------------------------------------------------------------- placement (A0)
def _port_matrix(origin, z, x) -> list[list[float]]:
    zx, zy, zz = z
    xx, xy, xz = x
    y = (zy * xz - zz * xy, zz * xx - zx * xz, zx * xy - zy * xx)
    return [[x[0], y[0], z[0], origin[0]], [x[1], y[1], z[1], origin[1]], [x[2], y[2], z[2], origin[2]],
            [0.0, 0.0, 0.0, 1.0]]


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv(m):
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [-sum(r[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def _apply(m, p):
    return [sum(m[i][k] * p[k] for k in range(3)) + m[i][3] for i in range(3)]


def _rot(m, v):
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


IDENTITY = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]


def mate_transform(T_a: Mat, pa, pb, offset: float = 0.0, alpha_deg: float = 0.0) -> Mat:
    """T_b = T_a * P_a * Tz(offset) * Rx(180) * Rz(alpha) * P_b^-1 (HARNESS_DESIGN §3.3.4)."""
    ca, sa = math.cos(math.radians(alpha_deg)), math.sin(math.radians(alpha_deg))
    tz = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, offset], [0, 0, 0, 1]]
    rx = [[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0], [0, 0, 0, 1]]
    rz = [[ca, -sa, 0, 0], [sa, ca, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    Pa = _port_matrix(pa.origin, pa.z, pa.x)
    Pb = _port_matrix(pb.origin, pb.z, pb.x)
    m = _mm(_mm(_mm(_mm(_mm(T_a, Pa), tz), rx), rz), _inv(Pb))
    return [[round(v, 12) for v in row] for row in m]


def place(spec: NodeSpec, contracts: dict[str, Contract]) -> tuple[dict[str, Mat], list[Finding], list[str]]:
    """cadforge.place.place_node when implemented; else closed-form BFS from ground over every mate (loop-closing
    mates are skipped for placement and verified by A2). Returns (placements, A0 findings, notes)."""
    try:
        from cadforge.place import place_node
        T, F = place_node(spec, contracts)
        return {k: [list(map(float, r)) for r in v] for k, v in T.items()}, list(F), ["placement: cadforge.place"]
    except NotImplementedError:
        pass
    T: dict[str, Mat] = {spec.assembly.ground: IDENTITY}
    ports = {p: c.ports for p, c in contracts.items()}
    pending = list(spec.assembly.mates)
    progress = True
    while progress:
        progress = False
        for m in list(pending):
            pa_part, pa_port = m.a.split(".", 1)
            pb_part, pb_port = m.b.split(".", 1)
            if pa_part in T and pb_part in T:
                pending.remove(m)
                continue
            if pa_part in T:
                src, sp, dst, dp = pa_part, pa_port, pb_part, pb_port
            elif pb_part in T:
                src, sp, dst, dp = pb_part, pb_port, pa_part, pa_port
            else:
                continue
            if sp not in ports.get(src, {}) or dp not in ports.get(dst, {}):
                pending.remove(m)
                continue
            off = m.axial_offset if m.type is MateType.coaxial else m.offset
            T[dst] = mate_transform(T[src], ports[src][sp], ports[dst][dp], off, m.alpha)
            pending.remove(m)
            progress = True
    F = []
    for p in spec.parts:
        if p not in T:
            F.append(subset.finding("ASM-PLACE-01", Severity.ERROR, f"{p} is not reachable from ground "
                                    f"{spec.assembly.ground} through mates", level=Level.asm, targets=[p],
                                    fix_hint="add a mate that connects it to the placed parts"))
    return T, F, ["placement: closed-form BFS (cadforge.loop.engines fallback)"]


# --------------------------------------------------------------------------------------------- plumbing part engine
EXEC_RUNNER = r'''
import json, sys, traceback
from types import MappingProxyType
body, params_p, brep_p, out_p = sys.argv[1:5]
res = {"ok": False}
try:
    import cadquery as cq
    from cadquery import Vector, Location
    P = MappingProxyType(json.load(open(params_p, encoding="utf-8")))
    ns = {"cq": cq, "Vector": Vector, "Location": Location, "P": P, "__name__": "body"}
    code = open(body, encoding="utf-8").read()
    exec(compile(code, "body.py", "exec"), ns)
    if "result" not in ns:
        raise NameError("the script must assign exactly ONE solid to `result`")
    r = ns["result"]
    if isinstance(r, cq.Workplane):
        vals = [v for v in r.vals() if isinstance(v, cq.Shape)]
        if not vals:
            raise TypeError("`result` is a Workplane without any solid")
        shape = vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
    elif isinstance(r, cq.Assembly):
        shape = r.toCompound()
    elif isinstance(r, cq.Shape):
        shape = r
    else:
        raise TypeError(f"`result` must be a cq.Workplane or cq.Shape, got {type(r).__name__}")
    res["n_solids"] = len(shape.Solids())
    shape.exportBrep(brep_p)
    res["ok"] = True
except BaseException as e:
    tb = traceback.extract_tb(e.__traceback__)
    line = next((f.lineno for f in reversed(tb) if f.filename == "body.py"), None)
    res["error"] = f"{type(e).__name__}: {e}"[:800]
    res["line"] = line
with open(out_p, "w", encoding="utf-8") as f:
    json.dump(res, f)
'''


def _exec_finding(part: str, msg: str, line: int | None) -> Finding:
    hint = "fix the exception" + (f" at body.py line {line}" if line else "")
    return subset.finding("PART-EXEC-01", Severity.ERROR, msg, targets=[part], measured={"line": line},
                          fix_hint=hint)


@dataclass
class ExecResult:
    """Outcome of running the untrusted body: ok + workdir holding part.brep, or an exec error, a timeout, or a
    CHECK-FAIL (the harness could not run it at all)."""
    ok: bool
    workdir: Path | None = None
    error: str = ""
    line: int | None = None
    timed_out: bool = False
    check_fail: str | None = None
    sandbox: dict = field(default_factory=dict)


@dataclass
class PlumbingPartEngine:
    name: str = "plumbing-subset"
    complete: bool = False
    exec_timeout: float = 120.0
    measure_timeout: float = 120.0
    thin_n: int = 1500
    last_brep: dict[str, str] = field(default_factory=dict)

    def _execute(self, code: str, params: dict) -> ExecResult:
        """EXEC_RUNNER in the Phase-1 sandbox (cadforge.sandbox when implemented, else sandbox_compat). A host that
        cannot make the filesystem read-only to the body runs nothing: CHECK-FAIL (SECURITY_FIXES 1b)."""
        spec = SandboxSpec(argv=[python(), "-I", "_exec.py", "body.py", "params.json", "part.brep", "exec.json"],
                           timeout_s=self.exec_timeout, files={"_exec.py": EXEC_RUNNER, "body.py": code,
                                                               "params.json": json.dumps(params)})
        try:
            res = run_untrusted(spec)
        except SandboxUnavailable as e:
            return ExecResult(False, None, check_fail=f"sandbox unavailable: {e}")
        sb = {"backend": res.backend, "enforced": res.enforced, "wall_s": res.wall_s}
        wd = Path(res.workdir)
        if res.timed_out:
            return ExecResult(False, wd, f"script timed out after {self.exec_timeout:.0f} s", timed_out=True,
                              sandbox=sb)
        try:
            ex = json.loads((wd / "exec.json").read_text(encoding="utf-8"))
            ok = ex.get("ok") is True
            err = str(ex.get("error", ""))[:800]
            line = ex.get("line") if isinstance(ex.get("line"), int) else None
        except (FileNotFoundError, json.JSONDecodeError):
            ok, err, line = False, f"script crashed the interpreter (rc={res.returncode}): {res.stderr[-400:]}", None
        if ok and not (wd / "part.brep").is_file():
            ok, err = False, "no part.brep written"
        return ExecResult(ok, wd, err, line, sandbox=sb)

    def build(self, layout: ProjectLayout, part: str, code: str, build_n: int) -> BuildReport:
        contract = prj.load_contract(layout, part)
        params, notes = prj.resolve_params(layout, part, contract)
        hist = layout.history(part, build_n).resolve()
        hist.mkdir(parents=True, exist_ok=True)
        (hist / "body.py").write_text(code, encoding="utf-8")
        layout.body(part).write_text(code, encoding="utf-8")
        chash = content_hash(contract, params, code)
        prof = subset.profile()
        meta: dict[str, Any] = {"engine": self.name, "complete": False, "notes": notes,
                                "rules_not_evaluated": subset.NOT_EVALUATED_PART}
        base = dict(subject=part, build=build_n, content_hash=chash, rules_version=rules_version(),
                    profile=subset.profile_label(prof))
        ex = self._execute(code, params)
        meta["sandbox"] = ex.sandbox
        wd = ex.workdir
        rep: BuildReport
        if ex.check_fail:
            rep = BuildReport(**base, valid=None, check_fail=[ex.check_fail], meta=meta,
                              next="CHECK-FAIL: the harness could not run the script.")
            return self._save(layout, part, hist, rep, wd)
        if ex.timed_out:
            rep = BuildReport(**base, exec_error=f"timeout after {self.exec_timeout:.0f} s", valid=False,
                              findings=[_exec_finding(part, f"script timed out after {self.exec_timeout:.0f} s",
                                                      None)], meta=meta, next="Fix PART-EXEC-01 first.")
            return self._save(layout, part, hist, rep, wd)
        if not ex.ok:
            rep = BuildReport(**base, exec_error=ex.error or "no part.brep written", valid=False,
                              findings=[_exec_finding(part, ex.error or "no solid produced", ex.line)], meta=meta,
                              next="Fix PART-EXEC-01 first.")
            return self._save(layout, part, hist, rep, wd)
        return self._measure_built(layout, part, code, build_n, hist, wd, contract, params, prof, base, meta)

    def _measure_built(self, layout, part, code, build_n, hist: Path, wd: Path, contract: Contract, params: dict,
                       prof: dict, base: dict, meta: dict) -> BuildReport:
        shutil.copyfile(wd / "part.brep", hist / "part.brep")
        shutil.copyfile(wd / "part.brep", layout.part_dir(part) / "part.brep")
        req = {"process": contract.process.value, "profile": prof, "thin_n": self.thin_n,
               "ports": {n: {"type": p.type.value, "origin": list(p.origin), "z": list(p.z), "d": p.d}
                         for n, p in contract.ports.items()}}
        meas = _measure(["part", str(hist / "part.brep"), str(hist / "measure_req.json")],
                        timeout=self.measure_timeout, workdir=str(hist)) if self._write(hist / "measure_req.json",
                                                                                         req) else {}
        if "measure_error" in meas:
            rep = BuildReport(**base, valid=None, check_fail=[f"measurement failed: {meas['measure_error'][-300:]}"],
                              meta=meta, next="The harness could not measure the part (CHECK-FAIL); rebuild it.")
            return self._save(layout, part, hist, rep, wd)
        F = subset.part_findings(part, meas, envelope={"min": list(contract.envelope.min),
                                                       "max": list(contract.envelope.max)},
                                 min_fill=list(contract.min_fill), process=contract.process.value, prof=prof)
        v = meas.get("validity") or {}
        ports = {}
        for n, st in (meas.get("ports") or {}).items():
            ports[n] = "ok" if st == "ok" else ("PART-PORT-01" if st == "missing" else "not_evaluated")
        ovh = sum(o["area_mm2"] for o in meas.get("overhangs") or [])
        bed = not any(f.rule == "FDM-BED-01" for f in F)
        env_ok = not any(f.rule == "PART-SPEC-01" for f in F)
        rep = BuildReport(**base, findings=F, valid=bool(v.get("valid")), solids=v.get("n_solids"),
                          bbox=v.get("bbox"), envelope_ok=env_ok, volume_mm3=v.get("volume_mm3"), ports=ports,
                          print=PrintInfo(up=contract.print_orientation.up, overhang_mm2=round(ovh, 3),
                                          bed_fit=bed), meta={**meta, "measure": _brief(meas)})
        first = rep.first_hard_failure()
        rep.next = (f"Fix {first.rule} first." if first else
                    "No hard failure on the evaluated subset; call submit_part.")
        return self._save(layout, part, hist, rep, wd)

    @staticmethod
    def _write(p: Path, data) -> bool:
        p.write_text(json.dumps(data), encoding="utf-8")
        return True

    def _save(self, layout: ProjectLayout, part: str, hist: Path, rep: BuildReport, wd: Path | None) -> BuildReport:
        txt = rep.model_dump_json(indent=1)
        (hist / "report.json").write_text(txt, encoding="utf-8")
        prj.atomic_write(layout.report(part), txt)
        if (hist / "part.brep").is_file():
            self.last_brep[part] = str(hist / "part.brep")
        if wd is not None:
            shutil.rmtree(wd, ignore_errors=True)
        return rep

    def inspect(self, layout: ProjectLayout, part: str, what: str, z: float | None = None) -> dict:
        brep = self.last_brep.get(part)
        if not brep or not Path(brep).is_file():
            return {"error": "no successful build to inspect yet"}
        rep = prj.read_json(Path(brep).parent / "report.json", {})
        meas = (rep.get("meta") or {}).get("measure") or {}
        if what in ("overhangs", "bridges", "ports", "thin_walls", "holes"):
            key = {"thin_walls": "thin", "holes": "vholes"}.get(what, what)
            return {what: meas.get(key), "note": "plumbing engine: measured values from the last build"}
        if what in ("faces", "section"):
            res = _measure(["inspect", brep, what, "" if z is None else str(z)], timeout=60,
                           workdir=tempfile.mkdtemp(prefix="cf_insp_"))
            return res
        return {"error": f"inspect_part({what}) is not available in the plumbing engine (needs the core: stubs)"}

    def lookup(self, table: str, key: str) -> dict:
        return lookup_standard(table, key)


@dataclass
class HybridPartEngine(PlumbingPartEngine):
    """Phase-1 sandboxed body execution (this package) + the CORE part pipeline: cadforge.features stamps the
    interface features (AF-1) and cadforge.checks.run_part_checks runs every part rule of cadforge.rules on the
    stamped solid (incl. local fit against cadforge.stubs), in a trusted subprocess. The stamped solid becomes
    parts/<p>/part.brep (what the core assembler loads). complete=True: the verdict is the core's; any check the
    core cannot evaluate is a CHECK-FAIL in its report (never a pass). Used until cadforge.runner/sandbox land."""
    name: str = "hybrid"
    complete: bool = True
    core_timeout: float = 300.0

    def _measure_built(self, layout, part, code, build_n, hist: Path, wd: Path, contract: Contract, params: dict,
                       prof: dict, base: dict, meta: dict) -> BuildReport:
        shutil.copyfile(wd / "part.brep", hist / "body_raw.brep")
        meta = {**meta, "engine": self.name, "complete": True}
        meta.pop("rules_not_evaluated", None)
        # PART-SPEC-02 volume clause: only against a build accepted with this exact contract + params
        req = {"project": str(layout.root.resolve()), "part": part, "node": prj.node_of_part(layout, part),
               "params": params, "body": code, "rules_version": rules_version(),
               "stamped_out": str(hist / "part.brep"),
               "last_accepted_volume": acceptance.last_accepted_volume(layout, part, contract, params)}
        meta["last_accepted_volume"] = req["last_accepted_volume"]
        (hist / "core_req.json").write_text(json.dumps(req), encoding="utf-8")
        res = _measure(["corepart", str(hist / "body_raw.brep"), str(hist / "core_req.json")],
                       timeout=self.core_timeout, workdir=str(hist))
        if "measure_error" in res or "report" not in res:
            rep = BuildReport(**base, valid=None, meta=meta,
                              check_fail=[f"core part checks failed to run: {res.get('measure_error', '')[-400:]}"],
                              next="The harness could not check the part (CHECK-FAIL); rebuild it.")
            return self._save(layout, part, hist, rep, wd)
        cr = res["report"]
        v = res.get("validity") or {}
        from forge_interfaces.findings import Finding as _F
        F = [_F.model_validate(f) for f in cr.get("findings", [])]
        env_ok = not any(f.rule == "PART-SPEC-01" and f.blocking for f in F)
        shutil.copyfile(hist / "part.brep", layout.part_dir(part) / "part.brep")
        rep = BuildReport(**{**base, "profile": res.get("profile") or base.get("profile")}, findings=F,
                          check_fail=list(cr.get("check_fail", [])), valid=bool(v.get("valid")),
                          solids=v.get("n_solids"), bbox=v.get("bbox"), envelope_ok=env_ok,
                          volume_mm3=v.get("volume_mm3"),
                          ports={n: next((f.rule for f in F if f.blocking and any(t.endswith("." + n) or t == n
                                                                                    for t in f.targets)), "ok")
                                 for n in contract.ports},
                          print=PrintInfo(up=contract.print_orientation.up, bed_fit=not any(
                              f.rule == "FDM-BED-01" and f.blocking for f in F)),
                          meta={**meta, "stubs": res.get("stubs"), "core_timings": (cr.get("meta") or {})})
        first = rep.first_hard_failure()
        rep.next = (f"Fix {first.rule} first." if first else
                    ("CHECK-FAIL: the harness could not verify the part." if rep.check_fail else
                     "Clean; call submit_part."))
        return self._save(layout, part, hist, rep, wd)


def _brief(meas: dict) -> dict:
    """The measurement JSON kept in report.meta (bounded)."""
    out = {k: meas.get(k) for k in ("validity", "ports", "overhangs", "bridges", "vholes")}
    th = meas.get("thin") or {}
    out["thin"] = {"n_sampled": th.get("n_sampled"), "min": th.get("min"), "below": (th.get("below") or [])[:20]}
    return out


# --------------------------------------------------------------------------------------------- plumbing asm engine
def part_brep(layout: ProjectLayout, part: str) -> Path | None:
    """The solid the assembler uses: the accepted build, else the latest build (diagnosis only: an unaccepted part
    keeps the node from being clean)."""
    c = prj.load_contract(layout, part) if layout.contract(part).is_file() else None
    src = (c.meta.get("instance_of") if c else None) or part
    acc = prj.read_json(layout.part_dir(src) / "accepted.json")
    if acc and (layout.history(src, int(acc["build"])) / "part.brep").is_file():
        return (layout.history(src, int(acc["build"])) / "part.brep").resolve()
    p = layout.part_dir(src) / "part.brep"
    return p.resolve() if p.is_file() else None


_MATED_TYPES_CONTACT = {MateType.face_to_face, MateType.seat, MateType.fit, MateType.press_fit, MateType.fastened,
                        MateType.coaxial, MateType.snap, MateType.revolute, MateType.slider}


def effective_spec(spec: NodeSpec, node: str, approved: list | None) -> NodeSpec:
    """`spec` with only the waivers that may take effect (forge_interfaces.approval.split_waivers: with forge's
    cad_waive ledger, its exact (rule_id, target, node) entries; approved=None = the owner's own run, all)."""
    if approved is None:
        return spec
    applied, _ignored = split_waivers(node, spec.waivers, approved)
    return spec if len(applied) == len(spec.waivers) else spec.model_copy(update={"waivers": applied})


def _ledger(engine: Any) -> list | None:
    """The engine's approved_waivers (None when it has none: an engine method borrowed by another class)."""
    return getattr(engine, "approved_waivers", None)


@dataclass
class PlumbingAssemblyEngine:
    name: str = "plumbing-subset"
    complete: bool = False
    timeout: float = 600.0
    # forge's cad_waive ledger (params['waivers'], set by pipeline.make_ctx): node.yaml is re-read every round and
    # model stages can write it, so only these waivers take effect (SECURITY 1b). None = no ledger (owner's run).
    approved_waivers: list | None = None

    def assemble(self, layout: ProjectLayout, node: str, round: int = 1) -> AssemblyReport:
        spec = prj.load_node(layout, node)
        contracts = prj.node_contracts(layout, spec)
        T, F, notes = place(spec, contracts)
        check_fail: list[str] = []
        meta: dict[str, Any] = {"engine": self.name, "complete": False, "notes": notes,
                                "rules_not_evaluated": subset.NOT_EVALUATED_ASM}
        for ref in spec.fixed_refs:
            check_fail.append(f"fixed ref {ref}: not loaded by the plumbing engine (needs the core)")
        for ch in spec.children:
            check_fail.append(f"child node {ch}: frozen sub-assemblies need the core assembler")
        parts_req = {}
        for p in spec.parts:
            b = part_brep(layout, p)
            if b is None:
                check_fail.append(f"{p}: no built solid")
            elif p in T:
                parts_req[p] = {"brep": str(b), "T": T[p]}
        prof = subset.profile()
        c_req = float(prof.get("clearance_static", 0.30))
        wd = tempfile.mkdtemp(prefix="cf_asm_")
        req_p = Path(wd) / "asm_req.json"
        req_p.write_text(json.dumps({"parts": parts_req, "c_req": c_req, "fuzzy": subset.LIMITS["fuzzy"]}),
                         encoding="utf-8")
        meas = _measure(["asm", str(req_p)], timeout=self.timeout, workdir=wd) if parts_req else {"pairs": []}
        if "measure_error" in meas:
            check_fail.append(f"ASM-INT-01 measurement failed: {meas['measure_error'][-300:]}")
            meas = {"pairs": []}
        mated: set[frozenset] = set()
        for m in spec.assembly.mates:
            if m.type in _MATED_TYPES_CONTACT:
                mated.add(frozenset((m.a.split(".")[0], m.b.split(".")[0])))
        for f in spec.assembly.fasteners:
            mated.add(frozenset((f.head_on.split(".")[0], f.thread_in.split(".")[0])))
        press = {frozenset((m.a.split(".")[0], m.b.split(".")[0])) for m in spec.assembly.mates
                 if m.type is MateType.press_fit}
        gaps: dict[frozenset, float] = {}
        mesh_pairs = []
        for rec in meas.get("pairs", []):
            a, b = rec["a"], rec["b"]
            if rec.get("check_fail"):
                check_fail.append(f"ASM-INT-01 {a}/{b}: {rec['check_fail'][:200]}")
                continue
            if rec.get("method") == "mesh-checked":
                mesh_pairs.append((a, b))
            key = frozenset((a, b))
            gaps[key] = rec.get("d")
            F += subset.pair_findings(a, b, rec, mated=key in mated, press_fit=key in press, c_req=c_req)
        for m in spec.assembly.mates:
            if m.type not in (MateType.face_to_face, MateType.seat):
                continue
            pa, pp = m.a.split(".", 1)
            pb, pq = m.b.split(".", 1)
            ca, cb = contracts.get(pa), contracts.get(pb)
            if pa not in T or pb not in T or ca is None or cb is None or pp not in ca.ports or pq not in cb.ports:
                continue
            A, B = ca.ports[pp], cb.ports[pq]
            za = _rot(T[pa], A.z)
            oa = _apply(T[pa], A.origin)
            frames = {"a_origin": [oa[i] + za[i] * m.offset for i in range(3)], "b_origin": _apply(T[pb], B.origin),
                      "a_z": za, "b_z": _rot(T[pb], B.z)}
            if pa in parts_req and pb in parts_req:
                d = gaps.get(frozenset((pa, pb)))
                d = 1e9 if d is None else d          # absent = farther apart than c_req (broad phase)
            else:
                d = None
            F += subset.mate_findings(m.id, pa, pb, frames, d)
        rep = AssemblyReport(subject=node, round=round, findings=F, check_fail=check_fail, placements=T,
                             pairs_checked=int(meas.get("pairs_checked", 0)), mesh_checked_pairs=mesh_pairs,
                             rules_version=rules_version(), profile=subset.profile_label(prof), meta=meta)
        out = layout.node_out(node)
        out.mkdir(parents=True, exist_ok=True)
        prj.atomic_write(out / "checks.json", rep.model_dump_json(indent=1))
        shutil.rmtree(wd, ignore_errors=True)
        return rep

    def auto_fix(self, layout: ProjectLayout, node: str, report: AssemblyReport) -> list[ChangeOrder]:
        try:
            from cadforge.autofix import auto_fix
            spec = prj.load_node(layout, node)
            return auto_fix(report, spec, prj.node_contracts(layout, spec))
        except NotImplementedError:
            return []

    def validate_orders(self, layout: ProjectLayout, node: str, orders: list[ChangeOrder],
                        failing_rules: set[str]) -> ValidationResult:
        spec = effective_spec(prj.load_node(layout, node), node, _ledger(self))
        contracts = prj.node_contracts(layout, spec)
        try:
            from cadforge.validate import validate_change_orders
            return validate_change_orders(orders, spec, contracts, failing_rules)
        except NotImplementedError:
            return lite_validate_orders(orders, node, spec, contracts, failing_rules)

    def apply_orders(self, layout: ProjectLayout, node: str, orders: list[ChangeOrder]) -> dict:
        return plumbing_apply(layout, node, orders)

    def inspect_failure(self, layout: ProjectLayout, node: str, report: AssemblyReport, index: int) -> dict:
        errs = sorted(report.errors, key=lambda f: (f.severity.rank, -float(f.measured.get("overlap_mm3", 0))))
        if not 0 <= index < len(errs):
            return {"error": f"index out of range (0..{len(errs) - 1})"}
        f = errs[index]
        spec = prj.load_node(layout, node)
        frames = {}
        for t in f.targets:
            part = t.split(".")[0]
            if layout.contract(part).is_file():
                c = prj.load_contract(layout, part)
                frames[part] = {n: {"origin": list(p.origin), "z": list(p.z)} for n, p in c.ports.items()}
        return {"failure": json.loads(f.model_dump_json(exclude_none=True)),
                "placements": {p: report.placements.get(p) for p in (t.split(".")[0] for t in f.targets)},
                "port_frames_local": frames, "mates": [dump_model(m) for m in spec.assembly.mates
                                                       if {m.a.split(".")[0], m.b.split(".")[0]} &
                                                       {t.split(".")[0] for t in f.targets}],
                "note": "plumbing engine: no section PNG / penetration depths (needs the core)"}

    def export(self, layout: ProjectLayout, node: str, formats: list[str]) -> dict:
        """cadforge.export.export_node when implemented: the written paths AND its A15/A16 verdict (export_checks.json
        meta.status + blocking findings). Any exception is returned as an error (never a written-and-clean result).
        Fallback (core not built): assembly STEP only, status None = A15/A16 not evaluated."""
        try:
            from cadforge.export import export_node
            paths = (export_node(layout, node, formats) if _ledger(self) is None
                     else export_node(layout, node, formats, approved_waivers=_ledger(self)))
        except NotImplementedError:
            paths = None
        except Exception as e:   # noqa: BLE001 - an export crash is a failed export, never a pass
            return {"written": {}, "status": "not-clean", "blocking": [], "check_fail": [],
                    "error": f"cadforge.export.export_node raised {type(e).__name__}: {e}"[:600]}
        if paths is not None:
            return {"written": {k: str(v) for k, v in paths.items()}, **export_verdict(paths.get("checks"))}
        out = {"written": {}, "unsupported": [f for f in formats if f != "step"], "status": None,
               "blocking": [], "check_fail": [], "note": "plumbing export: assembly STEP only; A15/A16 not evaluated"}
        if "step" in formats:
            spec = prj.load_node(layout, node)
            T, _, _ = place(spec, prj.node_contracts(layout, spec))
            parts = {p: {"brep": str(part_brep(layout, p)), "T": T[p]} for p in spec.parts
                     if p in T and part_brep(layout, p)}
            target = (layout.node_out(node) / "assembly.step").resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            wd = tempfile.mkdtemp(prefix="cf_exp_")
            req = Path(wd) / "export_req.json"
            req.write_text(json.dumps({"parts": parts, "name": node, "step": str(target)}), encoding="utf-8")
            res = _measure(["export", str(req)], timeout=180, workdir=wd)
            if res.get("written"):
                out["written"]["step"] = str(target)
            else:
                out["error"] = res.get("measure_error", "export failed")
        return out

    def engcalc(self, name: str, args: dict) -> dict:
        return {"error": f"engcalc({name}) unavailable in Phase 1 (no engtools calculators wired)"}


def export_verdict(checks_path) -> dict:
    """{status, blocking, check_fail, warnings} from export_checks.json (the CheckReport cadforge.export.export_node
    writes: meta.status clean | clean-no-fcstd | not-clean, A15 EXP-STEP-01 / A16 EXP-FCSTD-01 findings). A missing
    or unreadable file is status None (not verified), never clean."""
    from forge_interfaces.findings import CheckReport
    from forge_interfaces.yamlio import load_model
    if not checks_path or not Path(checks_path).is_file():
        return {"status": None, "blocking": [], "check_fail": [], "error": "export wrote no export_checks.json"}
    try:
        rep = load_model(Path(checks_path), CheckReport)
    except Exception as e:   # noqa: BLE001
        return {"status": None, "blocking": [], "check_fail": [],
                "error": f"export_checks.json unreadable: {type(e).__name__}: {e}"[:300]}
    rows = [{"rule": f.rule, "severity": f.severity.value, "targets": f.targets[:4], "msg": f.msg[:240]}
            for f in rep.findings if f.blocking]
    st = rep.meta.get("status")
    return {"status": st if st in ("clean", "clean-no-fcstd", "not-clean") else None, "blocking": rows,
            "check_fail": list(rep.check_fail),
            "warnings": [f"{f.rule}: {f.msg[:160]}" for f in rep.findings if not f.blocking][:6],
            "checks": str(checks_path)}


# --------------------------------------------------------------------------------------------- change orders (lite)
def point_in_envelope(env, p, tol: float = 0.05) -> bool:
    return all(env.min[i] - tol <= float(p[i]) <= env.max[i] + tol for i in range(3))


_SUPPORTED_PLUMBING_OPS = {ChangeOp.set_param, ChangeOp.move_port, ChangeOp.rebuild_part}


def lite_validate_orders(orders: list[ChangeOrder], node: str, spec: NodeSpec, contracts: dict[str, Contract],
                         failing_rules: set[str]) -> ValidationResult:
    """ChangeOrder policy items 1, 2, 5, 6 (HARNESS_DESIGN §3.3.7) + 'op supported by this engine'. Items 3-4
    (fewer interfaces, preference order) need the core's interface counts and are reported as WARN-free gaps."""
    F: list[Finding] = []

    def bad(o: ChangeOrder, msg: str, hint: str | None = None, item: int = 0):
        # CO-POLICY-0n = HARNESS_DESIGN §3.3.7 ChangeOrder policy item n; CO-POLICY-00 = op not supported here.
        F.append(Finding(rule=f"CO-POLICY-0{item}", severity=Severity.ERROR, src=["harness"], conf="D",
                         level=Level.plan, targets=[o.target], msg=f"{o.op.value} {o.target}: {msg}",
                         fix_hint=hint))

    fixed = set(spec.fixed_refs)
    for o in orders:
        if o.rule_id not in failing_rules and not (o.rule_id == "CHECK-FAIL" and o.op is ChangeOp.rebuild_part
                                                    and "CHECK-FAIL" in failing_rules):
            bad(o, f"rule_id {o.rule_id} is not in the failing report (policy 6)",
                f"cite one of {sorted(failing_rules)}", 6)
            continue
        tgt_part = o.target.split(".")[0]
        if tgt_part in fixed or o.target in fixed:
            bad(o, "fixed_refs are never edited (policy 1)", item=1)
            continue
        if any(w.target == o.target or w.target.split("|")[0] == o.target for w in spec.waivers):
            bad(o, "waived items are never edited (policy 1)", item=1)
            continue
        if o.op is ChangeOp.add_expected_overlap:
            mate = next((m for m in spec.assembly.mates if m.id == o.target), None)
            if mate is None or mate.type is not MateType.press_fit:
                bad(o, "add_expected_overlap is only allowed for press_fit mates (policy 5)", item=5)
                continue
        if o.op not in _SUPPORTED_PLUMBING_OPS:
            bad(o, "op not supported by the Phase-1 plumbing engine (needs the core)",
                "use set_param, move_port or rebuild_part")
            continue
        if o.op is ChangeOp.set_param:
            prm = spec.params.get(o.target)
            if prm is None:
                bad(o, "unknown param", f"params: {sorted(spec.params)}")
            elif prm.locked:
                bad(o, "locked param (policy 1)", item=1)
            elif prm.owner not in (None, node, spec.project):
                bad(o, f"param owned by {prm.owner}, not this node (policy 2)", "use request_child_change", 2)
            elif prm.table:
                bad(o, "table params are injected from the tables, never set")
            elif not isinstance(o.value, (int, float)):
                bad(o, "value must be a number")
            elif (prm.min is not None and o.value < prm.min) or (prm.max is not None and o.value > prm.max):
                bad(o, f"value outside [{prm.min}, {prm.max}]")
        elif o.op is ChangeOp.move_port:
            part, _, port = o.target.partition(".")
            proto = contracts[part].meta.get("instance_of") if part in contracts else None
            if part not in contracts or port not in contracts[part].ports:
                bad(o, "target must be part.port of this node")
            elif proto:
                bad(o, f"{part} is an instance of {proto} and shares its solid: move the port on {proto} "
                       f"(it applies to every instance)", f"target {proto}.{port}")
            elif not (isinstance(o.value, list) and len(o.value) == 3
                      and all(isinstance(v, (int, float)) for v in o.value)):
                bad(o, "value must be the new origin [x, y, z] in the part's LOCAL frame")
            elif not point_in_envelope(contracts[part].envelope, o.value):
                bad(o, "new origin is outside the part envelope (I2)")
        elif o.op is ChangeOp.rebuild_part:
            if o.target not in spec.parts:
                bad(o, "target must be a part of this node")
            elif not isinstance(o.value, str) or not o.value.strip():
                bad(o, "value must be an instruction for the builder")
    return ValidationResult(findings=F)


def plumbing_apply(layout: ProjectLayout, node: str, orders: list[ChangeOrder]) -> dict:
    """Apply validated set_param / move_port / rebuild_part orders to the files; return the dirty BUILD TARGETS
    (an instance maps to its prototype: one rebuild per prototype) + instructions. The acceptance of every dirty
    part is retired (accepted_prev.json) until it is rebuilt clean. A move_port on a prototype is applied to its
    instances' contracts too (they share its solid). Every applied order is appended to
    nodes/<n>/out/change_orders.jsonl."""
    spec = prj.load_node(layout, node)
    dirty: dict[str, str | None] = {}

    def mark(part: str, instr: str | None = None) -> None:
        tgt = prj.prototype(layout, part)
        if instr is not None:
            dirty[tgt] = instr if dirty.get(tgt) is None else f"{dirty[tgt]}; {instr}"
        else:
            dirty.setdefault(tgt, None)

    log = layout.node_out(node) / "change_orders.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    for o in orders:
        if o.op is ChangeOp.set_param:
            prm = spec.params[o.target]
            spec.params[o.target] = prm.model_copy(update={"value": float(o.value)})
            for p in spec.parts:
                if layout.contract(p).is_file() and o.target in prj.load_contract(layout, p).params:
                    mark(p)
        elif o.op is ChangeOp.move_port:
            part, _, port = o.target.partition(".")
            for q in [part] + prj.instances_of(layout, part):
                c = prj.load_contract(layout, q)
                if port in c.ports:
                    c.ports[port] = c.ports[port].model_copy(update={"origin": tuple(float(v) for v in o.value)})
                    prj.save_contract(layout, c)
            mark(part)
        elif o.op is ChangeOp.rebuild_part:
            mark(o.target, str(o.value))
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(dump_model(o)) + "\n")
    prj.save_node(layout, node, spec)
    for p in dirty:
        acceptance.retire(layout, p)
    return {"dirty": dirty}


# --------------------------------------------------------------------------------------------- core adapters
def _core_fail(part_or_node: str, what: str) -> str:
    return f"core not implemented: {what} (CHECK-FAIL; never a pass)"


@dataclass
class CorePartEngine(HybridPartEngine):
    """The core part pipeline: body.py runs through `python -I -m cadforge.runner body.py report.json` inside
    cadforge.sandbox.run_sandboxed (bwrap on the box), then - exactly like the hybrid engine - the core feature
    stamping and part checks run in a TRUSTED subprocess (cadforge.loop.measure corepart, timed out), never in this
    process, and the stamped solid becomes history/<n>/part.brep and parts/<p>/part.brep (what the core assembler
    loads). Any NotImplementedError (runner or sandbox not built) is a CHECK-FAIL, never a pass.
    UNVERIFIED against the real runner (its report.json keys are coded to the stub docstring: exec_error, line), so
    select_engines('auto') does not pick it until CORE_ADAPTER_VERIFIED is set."""
    name: str = "core"
    complete: bool = True

    def _execute(self, code: str, params: dict) -> ExecResult:
        try:
            from cadforge.sandbox import run_sandboxed
            res = run_sandboxed(SandboxSpec(argv=[python(), "-I", "-m", "cadforge.runner", "body.py", "report.json"],
                                            timeout_s=self.exec_timeout, files={"body.py": code,
                                                                           "params.json": json.dumps(params)}))
        except NotImplementedError as e:
            return ExecResult(False, None, check_fail=_core_fail("", str(e) or "cadforge.sandbox/cadforge.runner"))
        sb = {"backend": res.backend, "enforced": res.enforced, "wall_s": res.wall_s}
        wd = Path(res.workdir)
        if res.timed_out:
            return ExecResult(False, wd, f"script timed out after {self.exec_timeout:.0f} s", timed_out=True,
                              sandbox=sb)
        try:
            raw = json.loads((wd / "report.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return ExecResult(False, wd, f"cadforge.runner wrote no report.json (rc={res.returncode}): "
                                         f"{res.stderr[-400:]}", sandbox=sb)
        if not isinstance(raw, dict):
            return ExecResult(False, wd, "cadforge.runner report.json is not an object", sandbox=sb)
        if raw.get("exec_error"):
            line = raw.get("line") if isinstance(raw.get("line"), int) else None
            return ExecResult(False, wd, str(raw["exec_error"])[:800], line, sandbox=sb)
        if not (wd / "part.brep").is_file():
            return ExecResult(False, wd, "cadforge.runner wrote no part.brep", sandbox=sb)
        return ExecResult(True, wd, sandbox=sb)


@dataclass
class CoreAssemblyEngine(PlumbingAssemblyEngine):
    """assemble() through cadforge.assemble (P1); the rest falls back like the plumbing engine (each core call is
    tried first). NotImplementedError in assemble -> CHECK-FAIL report. freeze() of a sub-assembly goes through
    cadforge.export.freeze_node (assembly.step + the NodeInterface interface.json + swept.step the parent's scene
    loader needs)."""
    name: str = "core"
    complete: bool = True

    def assemble(self, layout: ProjectLayout, node: str, round: int = 1) -> AssemblyReport:
        try:
            from cadforge.assemble import assemble
            rep = assemble(layout, node, round, approved_waivers=_ledger(self))
            rep.meta = {**rep.meta, "engine": self.name}
            return rep
        except NotImplementedError as e:
            return AssemblyReport(subject=node, round=round, check_fail=[_core_fail(node, str(e) or "assemble")],
                                  meta={"engine": self.name})

    def freeze(self, layout: ProjectLayout, node: str, report: AssemblyReport) -> dict:
        """Sub-assembly: cadforge.export.freeze_node (raises if the node is not clean). Root: nothing to freeze for a
        parent (S6 exports it). {"core": False} when freeze_node is not implemented: the parent then cannot load the
        child and CHECK-FAILs it (never a pass)."""
        if prj.parent_of(layout, node) is None:
            return {"core": False, "note": "root node: no parent loads it (S6 exports it)"}
        try:
            from cadforge.export import freeze_node
            files = (freeze_node(layout, node) if _ledger(self) is None
                     else freeze_node(layout, node, approved_waivers=_ledger(self)))
        except NotImplementedError:
            return {"core": False, "note": "cadforge.export.freeze_node not implemented: the parent cannot load "
                                           "this child"}
        return {"core": True, "files": {k: str(v) for k, v in files.items()}}


# --------------------------------------------------------------------------------------------- selection
_CORE_PROBES = [("cadforge.rules", "load_rules", ()), ("cadforge.tables", "load_tables", ()),
                ("cadforge.profiles", "load_profile", ()), ("cadforge.checks", "resolve", ("cadforge.checks.x.y",))]
_CORE_SOURCE = [("cadforge.runner", "main"), ("cadforge.features", "stamp_features"),
                ("cadforge.stubs", "make_stubs"), ("cadforge.checks", "run_part_checks"),
                ("cadforge.assemble", "assemble"), ("cadforge.sandbox", "run_sandboxed")]


def core_status() -> dict[str, bool]:
    """Which core entry points answer (True) vs still raise NotImplementedError (False)."""
    st: dict[str, bool] = {}
    for mod, fn, args in _CORE_PROBES:
        try:
            getattr(importlib.import_module(mod), fn)(*args)
            st[f"{mod}.{fn}"] = True
        except NotImplementedError:
            st[f"{mod}.{fn}"] = False
        except Exception:   # noqa: BLE001 - got past the stub
            st[f"{mod}.{fn}"] = True
    for mod, fn in _CORE_SOURCE:
        try:
            src = inspect.getsource(getattr(importlib.import_module(mod), fn))
            st[f"{mod}.{fn}"] = "raise NotImplementedError" not in src
        except (OSError, TypeError, AttributeError):
            st[f"{mod}.{fn}"] = False
    return st


_HYBRID_NEEDS = ("cadforge.rules.load_rules", "cadforge.profiles.load_profile", "cadforge.features.stamp_features",
                 "cadforge.stubs.make_stubs", "cadforge.checks.run_part_checks", "cadforge.assemble.assemble")


# The core part adapter is coded to the cadforge.runner / cadforge.sandbox stub signatures and has NOT been run
# against a real runner. Set True only when an adapter test against the real runner passes; until then 'auto' pins
# hybrid even if every core entry point answers.
CORE_ADAPTER_VERIFIED = False


def auto_kind(st: dict[str, bool] | None = None) -> str:
    st = core_status() if st is None else st
    if CORE_ADAPTER_VERIFIED and all(st.values()):
        return "core"
    return "hybrid" if all(st.get(k) for k in _HYBRID_NEEDS) else "plumbing"


def select_engines(kind: str = "auto") -> tuple[PartEngine, AssemblyEngine]:
    """auto: hybrid when the core stamping/checks/assembler answer (core only once CORE_ADAPTER_VERIFIED); else
    plumbing. 'core' can still be asked for explicitly."""
    if kind == "auto":
        kind = auto_kind()
    if kind == "core":
        return CorePartEngine(), CoreAssemblyEngine()
    if kind == "hybrid":
        return HybridPartEngine(), CoreAssemblyEngine()
    if kind == "plumbing":
        return PlumbingPartEngine(), PlumbingAssemblyEngine()
    raise ValueError(f"unknown engine kind {kind!r} (auto|core|hybrid|plumbing)")
