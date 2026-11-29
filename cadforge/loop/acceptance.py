"""Part acceptance records: parts/<p>/accepted.json is the ONE place that says "this build of this part passed its
part checks", and parts/<p>/part.brep is the file the core scene loader assembles and exports. They must agree.

  accept_build()     after a clean build: writes accepted.json {build, content_hash, engine, complete, summary,
                     volume_mm3, contract_hash, brep_sha256}, makes parts/<p>/part.brep the accepted build's solid
                     (history/<build>/part.brep) and mirrors it to every instance of the part
  retire()           before anything rebuilds the part (builder loop, ChangeOrder, re-run): accepted.json moves to
                     accepted_prev.json, so the part is not accepted until a new clean build is, while PART-SPEC-02
                     can still compare the new volume with the last accepted one
  last_accepted_volume()  that volume, only when the contract and its param values are unchanged (PART-SPEC-02:
                     "volume < 0.5 x the last accepted build with an unchanged contract")
  verify()           what the integrator trusts before it freezes a node: the record exists, the contract and
                     params still hash to what was accepted, the accepted build's report is clean, the content hash
                     still matches (when the accepted body is on disk) and parts/<p>/part.brep IS the accepted solid
  sync_instances()   instance parts (contract meta.instance_of) carry a copy of the prototype's current solid, because
                     the core scene loader reads parts/<instance>/part.brep and never resolves instance_of
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from forge_interfaces.cad import BuildReport, Contract
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import dump_model

from cadforge.loop import project as prj

ACCEPTED = "accepted.json"
ACCEPTED_PREV = "accepted_prev.json"


def sha_file(path: Path) -> str | None:
    p = Path(path)
    if not p.is_file():
        return None
    return "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()


def inputs_hash(contract: Contract, params: dict[str, float]) -> str:
    """sha256 of the contract and the param values the part reads (NOT the body): 'the contract is unchanged'."""
    blob = json.dumps({"contract": dump_model(contract), "params": {k: float(params[k]) for k in sorted(params)}},
                      sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def current_inputs_hash(layout: ProjectLayout, part: str) -> str:
    c = prj.load_contract(layout, part)
    params, _ = prj.resolve_params(layout, part, c)
    return inputs_hash(c, params)


def read(layout: ProjectLayout, part: str) -> dict | None:
    """The raw accepted.json of `part`'s prototype (no verification)."""
    return prj.read_json(layout.part_dir(prj.prototype(layout, part)) / ACCEPTED)


def _copy_if_different(src: Path, dst: Path) -> None:
    if sha_file(src) == sha_file(dst):
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def sync_instances(layout: ProjectLayout, proto: str) -> list[str]:
    """Copy parts/<proto>/part.brep to every instance of `proto` (or delete the instances' copies when the prototype
    has no solid). Returns the instances touched."""
    src = layout.part_dir(proto) / "part.brep"
    out = []
    for inst in prj.instances_of(layout, proto):
        dst = layout.part_dir(inst) / "part.brep"
        if src.is_file():
            _copy_if_different(src, dst)
        elif dst.is_file():
            dst.unlink()
        out.append(inst)
    return out


def accept_build(layout: ProjectLayout, part: str, rep: BuildReport, engine: str, complete: bool,
                 summary: str = "") -> dict:
    """Record `rep` (a CLEAN report of `part`) as accepted. The accepted solid is history/<build>/part.brep; it is
    copied to parts/<p>/part.brep (and to the instances) so the assembler can only ever load the accepted build."""
    if not rep.is_clean:
        raise ValueError(f"accept_build({part}): build {rep.build} is not clean")
    contract = prj.load_contract(layout, part)
    params, _ = prj.resolve_params(layout, part, contract)
    hist_brep = layout.history(part, rep.build) / "part.brep"
    live = layout.part_dir(part) / "part.brep"
    if hist_brep.is_file():
        _copy_if_different(hist_brep, live)
    rec = {"build": rep.build, "content_hash": rep.content_hash, "engine": engine, "complete": bool(complete),
           "summary": str(summary)[:500], "volume_mm3": rep.volume_mm3,
           "contract_hash": inputs_hash(contract, params), "brep_sha256": sha_file(hist_brep)}
    prj.write_json(layout.part_dir(part) / ACCEPTED, rec)
    prev = layout.part_dir(part) / ACCEPTED_PREV
    if prev.is_file():
        prev.unlink()
    sync_instances(layout, part)
    return rec


def retire(layout: ProjectLayout, part: str) -> bool:
    """The part (its prototype, for an instance) is about to be rebuilt: it is no longer accepted. accepted.json is
    kept as accepted_prev.json for PART-SPEC-02. Returns True if there was an acceptance to retire."""
    d = layout.part_dir(prj.prototype(layout, part))
    acc = d / ACCEPTED
    if not acc.is_file():
        return False
    os.replace(acc, d / ACCEPTED_PREV)
    return True


def last_accepted_volume(layout: ProjectLayout, part: str, contract: Contract,
                         params: dict[str, float]) -> float | None:
    """Volume of the last accepted build of `part`, only if it was accepted with this exact contract and params."""
    h = inputs_hash(contract, params)
    for name in (ACCEPTED, ACCEPTED_PREV):
        rec = prj.read_json(layout.part_dir(part) / name)
        if rec and rec.get("contract_hash") == h and isinstance(rec.get("volume_mm3"), (int, float)) \
                and rec["volume_mm3"] > 0:
            return float(rec["volume_mm3"])
    return None


def verify(layout: ProjectLayout, part: str) -> tuple[dict | None, str | None]:
    """(record, None) if `part` is accepted AND the files still are what was accepted; else (None, why)."""
    proto = prj.prototype(layout, part)
    rec = prj.read_json(layout.part_dir(proto) / ACCEPTED)
    if not rec:
        return None, "not accepted"
    if not isinstance(rec.get("build"), int):
        return None, "accepted.json has no build number"
    try:
        contract = prj.load_contract(layout, proto)
        params, _ = prj.resolve_params(layout, proto, contract)
    except Exception as e:   # noqa: BLE001 - unreadable inputs are never 'still accepted'
        return None, f"contract unreadable: {type(e).__name__}: {e}"[:200]
    if rec.get("contract_hash") != inputs_hash(contract, params):
        return None, (f"contract or params of {proto} changed after build {rec['build']} was accepted"
                      if rec.get("contract_hash") else "accepted.json has no contract_hash (cannot be verified)")
    hist = layout.history(proto, rec["build"])
    rep_p = hist / "report.json"
    if rep_p.is_file():
        try:
            rep = BuildReport.model_validate_json(rep_p.read_text(encoding="utf-8"))
        except Exception as e:   # noqa: BLE001
            return None, f"report of accepted build {rec['build']} unreadable: {type(e).__name__}"
        if not rep.is_clean:
            return None, (f"accepted build {rec['build']} of {proto} is not clean "
                          f"({[f.rule for f in rep.errors][:3]}, {len(rep.check_fail)} CHECK-FAIL)")
    body_p = hist / "body.py"
    if body_p.is_file():
        from cadforge.loop.engines import content_hash
        if content_hash(contract, params, body_p.read_text(encoding="utf-8")) != rec.get("content_hash"):
            return None, f"content hash of accepted build {rec['build']} no longer matches (rules/cadquery changed?)"
    want = rec.get("brep_sha256")
    have = sha_file(layout.part_dir(part) / "part.brep")
    if want is None and have is not None:
        return None, f"parts/{part}/part.brep is not the accepted build's solid (no accepted solid recorded)"
    if want is not None and have != want:
        return None, (f"parts/{part}/part.brep is not build {rec['build']} of {proto}"
                      + (" (missing)" if have is None else " (a later build overwrote it)"))
    return rec, None
