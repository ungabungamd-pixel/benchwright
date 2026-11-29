"""Assembly engine: place a node's leaf solids and run A0-A14 (CAD_RULES §10) - AABB + rtree broad phase, OCCT
narrow phase (BRepAlgoAPI_Common, fuzzy 1e-5, HasErrors), manifold3d mesh fallback marked 'mesh-checked'; both
failing -> CheckReport.check_fail (never a pass). finish('clean') is accepted only from the engine's own re-run.

The machinery lives in cadforge.assembly (occ, fasteners, dof, scene, engine); this module is the seam the
integrator loop calls:

  assemble(layout, node, round)        load nodes/<node>/node.yaml + contracts + part solids + fixed refs + frozen
                                       children, place, run A0-A14, write nodes/<node>/out/checks.json
  accept_clean(layout, node)           the engine's own re-run behind finish("clean"): True only with 0 ERROR,
                                       0 ASM-INT-01 overlap and 0 CHECK-FAIL

Sizes come from cadforge.tables (cadforge.assembly.sizes.default_sizes) and the profile from cadforge.profiles
unless the caller passes them (tests pass the CAD_RULES §2/§12 values explicitly).
"""
from __future__ import annotations

from forge_interfaces.cad import AssemblyReport
from forge_interfaces.findings import Severity
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import save_model

from cadforge.assembly.engine import run_engine
from cadforge.assembly.rulemeta import RuleMeta
from cadforge.assembly.scene import load_scene
from cadforge.assembly.sizes import Sizes, default_sizes


def _profile_for(printer: str) -> dict:
    from cadforge.profiles import load_profile
    return load_profile(printer)


def assemble(layout: ProjectLayout, node: str, round: int = 1, *, profile: dict | None = None,
             sizes: Sizes | None = None, rules: RuleMeta | None = None, write: bool = True,
             approved_waivers: list | None = None) -> AssemblyReport:
    """approved_waivers: forge's cad_waive ledger (only those node.yaml waivers apply); None = owner's own run."""
    scene = load_scene(layout, node)
    prof = profile if profile is not None else _profile_for(scene.node.defaults.printer)
    report, _engine = run_engine(scene, prof, sizes if sizes is not None else default_sizes(), rules, round,
                                 approved_waivers=approved_waivers)
    if write:
        save_model(layout.node_out(node) / "checks.json", report)
    return report


def accept_clean(layout: ProjectLayout, node: str, **kw) -> tuple[bool, AssemblyReport]:
    """finish('clean') gate: re-run assemble() and accept only 0 ERROR, 0 ASM-INT-01 and 0 CHECK-FAIL."""
    rep = assemble(layout, node, **kw)
    overlap = [f for f in rep.findings if f.rule == "ASM-INT-01" and f.severity is Severity.ERROR]
    return (rep.is_clean and not overlap), rep
