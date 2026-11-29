"""C0: every rule row's thresholds pinned (typed again by hand from CAD_RULES §3-§11), and every sev expression
exercised on both sides of its limit through cadforge.rules.classify - the same call the checks make.

PARAMS mirrors the YAML exactly (a changed or added threshold fails here). CASES gives, per rule, inputs at / just
past each limit and the expected severity; test_every_rule_and_severity_is_exercised proves no row or severity is
left untested. Source per rule: the `src` column of CAD_RULES (also asserted against the doc in ../rules/)."""
from __future__ import annotations

import copy

import pytest

from cadforge import profiles as P
from cadforge import rules as R
from forge_interfaces.findings import Conf, Severity

E, W, I = Severity.ERROR, Severity.WARN, Severity.INFO

PARAMS = {
    # §3 part (harness, assemcad)
    "PART-VALID-01": {"solids_required": 1, "tess_tol": 0.05},
    "PART-SPEC-01": {"tol": 0.05},
    "PART-SPEC-02": {"min_fill_default": 0.9, "volume_ratio_min": 0.5},
    "PART-PORT-01": {"face_normal_dot_min": 0.9999, "axis_offset_max": 0.02, "axis_angle_max_deg": 0.25,
                     "diameter_tol": 0.05, "keepout_volume_max_mm3": 1.0e-3},
    "PART-HYG-01": {"deprecated_api": ["Assembly.save"]},
    # §4 FDM
    "FDM-WALL-01": {"hard_min": 0.8, "warn_min": 1.2, "load_path_min": 1.5, "samples": 4000, "min_cluster_points": 5,
                    "methods": ["ray", "max_sphere"]},                      # hubs_fdm 0.8, xometry_fdm 1.2-1.5
    "FDM-OVH-01": {"max_deg_from_vertical": "${profile.overhang_max_deg}", "min_area_mm2": 1.0, "bed_tol": 0.05,
                   "ceiling_nz": -0.985},                                    # CAD_RULES §18 row
    "FDM-BRG-01": {"warn_span": "${profile.bridge_warn}", "max_span": "${profile.bridge_max}", "ceiling_nz": -0.985,
                   "min_opposite_supports": 2},                              # hubs_fdm < 5, hydra_fff < 10
    "FDM-HOLE-01": {"min_d": 2.0},                                           # hydra_fff, uzh_fdm
    "FDM-HOLE-02": {"perp_dot_max": 0.01, "warn_d": 5.0, "max_d": 8.0, "teardrop_deg": 45},   # printpal > 8
    "FDM-HOLE-03": {"hole_comp_radius": "${profile.hole_comp_radius}"},
    "FDM-PIN-01": {"hard_min_d": 1.8, "warn_min_d": 3.0, "load_path_min_d": 5.0},             # hydra 1.8, uzh 3, hubs 5
    "FDM-FEAT-01": {"min_feature": 2.0, "opening_radius": [0.9, 1.0], "voxel_pitch": 0.25},  # uzh_fdm 2.0
    "FDM-TEXT-01": {"emboss_min_stroke": 0.9, "emboss_stroke_uzh_xometry": 1.0, "engrave_min_stroke": 0.5,
                    "vertical_min_height": 2.0},                             # hydra_fff 0.9; UZH/Xometry say 1.0
    "FDM-BASE-01": {"chamfer_min": 0.3, "chamfer_max": 0.5, "chamfer_deg": 45, "base_corner_r_min": 4.0},
    "FDM-THR-01": {"min_thread_d": 5.0, "tap_factor": 0.90, "self_tap_factor": 0.96},        # hydra_fff
    "FDM-INS-01": {"hole_tol": 0.05, "depth_margin": 1.0},                                    # cnck; margin U
    "FDM-BED-01": {"build_volume": "${profile.build_volume}"},
    "FDM-SNAP-01": {"strain_coeff": 1.5, "deflection_coeff_tapered": 1.09, "repeated_factor": 0.6,  # bayer
                    "eps_perm": {"PC": 0.04, "PC/ABS": 0.025, "PC-GF10": 0.022, "PC-GF20": 0.020, "PLA": 0.015,
                                 "PETG": 0.015}},
    # §5 fasteners
    "FAST-CLR-01": {"tol": 0.05, "series_fdm_default": "medium", "hole_comp_radius": "${profile.hole_comp_radius}"},
    "FAST-TAP-01": {"tol": 0.05},
    "FAST-SELFTAP-01": {"pilot_factor": "${tables.self_tap.pilot_factor}",
                        "pilot_factor_high_strength": "${tables.self_tap.pilot_factor_high_strength}",
                        "pilot_tol": 0.05, "boss_od_factor": "${tables.self_tap.boss_od_factor}",
                        "engagement_factor": "${tables.self_tap.engagement_factor}"},          # ejot_pt, trf
    "FAST-CBORE-01": {"depth_margin": 0.4, "fdm_diameter": "max(din974, mh)"},
    "FAST-CSK-01": {},
    "FAST-NUT-01": {"af_tol": 0.05, "gap": "${profile.gap_per_side.tight}", "across_corners_factor": 1.1547},
    "FAST-ENG-01": {"min_engagement_d": {"steel": 1.0, "cast_iron": 1.5, "aluminium": 2.0, "plastic_selftap": 2.0},
                    "insert_margin": 0.5},                                   # nordlock, projmat, ejot_pt, trf
    "FAST-LEN-01": {"lengths": "${tables.fasteners.iso4762_lengths}", "tip_clear_d": 0.5},
    "FAST-BLIND-01": {"tip_clear_d": 0.5, "cnc_tapped_min_d": 1.5, "cnc_tapped_info_d": 3.0},  # xometry_cnc, hubs_cnc
    "FAST-BOSS-01": {"od_factor": 2.0},
    "FAST-EDGE-01": {"fdm_min_ligament": 0.8, "steel_edge_factor": 1.2},    # en1993 1.2 d0 is U
    "FAST-LT-01": {"d_factor": 2, "add_upto_125": 6, "add_upto_200": 12, "add_over_200": 25, "length_breaks": [125, 200]},
    "FAST-PRELOAD-01": {"fi_reusable": 0.75, "fi_permanent": 0.90, "torque_k": 0.2},
    # §6 fits
    "FIT-FDM-01": {"gap_per_side": "${profile.gap_per_side}", "tol": 0.02},
    "FIT-ISO286-01": {"coax_offset_max": 0.02, "coax_angle_max_deg": 0.1},
    "FIT-PRESS-01": {"safety_factor": 1.5},
    # §7 CNC (hubs_cnc)
    "CNC-WALL-01": {"metal_hard_min": 0.5, "metal_warn_min": 0.8, "plastic_hard_min": 1.0, "plastic_warn_min": 1.5},
    "CNC-POCKET-01": {"depth_width_max": 4},
    "CNC-CORNER-01": {"depth_divisor": 3},
    "CNC-HOLE-01": {"warn_depth_d": 4, "max_depth_d": 10, "min_d": 1.0, "special_tooling_depth_d": 40},
    "CNC-TOL-01": {"default_class": "m"},
    # §8 sheet metal (protolabs_sm, xometry_sm, sw_dfmx)
    "SM-BENDR-01": {"min_r_t": 1.0},
    "SM-HOLE-01": {"min_hole_t": 1.0, "xometry_ductile_t": 1.2, "xometry_stainless_t": 2.0, "min_slot_t": 1.5},
    "SM-HOLEEDGE-01": {"min_edge_t": 2.0, "protolabs_t_break": 0.914, "protolabs_min_thin": 1.574,
                       "protolabs_min_thick": 3.175},
    "SM-BEND-01": {"small_feature_max": 2.54, "small_t_factor": 2.0, "large_t_factor": 2.5, "distort_t_factor": 4.0},
    "SM-FLANGE-01": {"flange_t_factor": 4.0, "flange_t_factor_r": 2.5},
    "SM-RELIEF-01": {"relief_width_t": 2.0, "relief_corner_t": 0.5},
    "SM-TAB-01": {"tab_width_t": 2.0, "tab_width_min": 3.2, "notch_t": 1.0, "notch_min": 1.016,
                  "tab_length_width_max": 5.0, "hem_id_t": 1.0, "hem_return_t": 6.0,
                  "standard_radii": [0.762, 1.524, 2.286, 3.048]},
    # §9 injection moulding (wiki_plastic, protolabs_boss)
    "IM-DRAFT-01": {"min_draft_deg": 0.5, "typical_draft_deg": 1.0, "preferred_draft_deg": [2.0, 5.0]},
    "IM-RIB-01": {"rib_t_min": 0.4, "rib_t_max": 0.6, "height_max_t": 3.0, "root_r_min_t": 0.25, "root_r_max_t": 0.4,
                  "spacing_min_t": 2.0, "draft_min_deg": 0.5},
    "IM-BOSS-01": {"wall_max_t": 0.6, "protolabs_wall_t": [0.4, 0.6], "height_max_od": 3.0, "base_r_min_t": 0.25,
                   "base_r_max_t": 0.5, "outer_draft_min_deg": 0.5, "inner_draft_min_deg": 0.25},
    "IM-RAD-01": {"inside_r_min_t": 0.5, "abs_wall_max": 3.0},
    # §10 assembly A0-A14
    "ASM-PLACE-01": {},
    "ASM-INT-01": {"volume_max_mm3": 1.0e-3, "press_fit_ratio_min": 0.8, "press_fit_ratio_max": 1.2,
                   "fuzzy_value": 1.0e-5, "mesh_tess": 0.01},
    "ASM-CONTACT-01": {"origin_tol": 0.01, "antiparallel_dot_max": -0.99996, "distance_tol": 0.01},
    "ASM-CLR-01": {"c_static": "${profile.clearance_static}", "c_moving": "${profile.gap_per_side.running}",
                   "c_moving_target": 0.50, "c_pcb": "${profile.clearance_pcb}", "machined_margin": 0.1},
    "ASM-COAX-01": {"offset_max": 0.05, "angle_max_deg": 0.5},
    "ASM-HOLEPAT-01": {"fixed_divisor": 2},
    "ASM-FAST-01": {},
    "ASM-DOF-01": {},
    "ASM-SEQ-01": {"sweep_steps": 20, "max_insertion_dirs": 2, "axis_dirs": ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]},
    "ASM-ACCESS-01": {"tool_d_add": 2.0, "tool_length": 60.0, "volume_max_mm3": 1.0e-3},
    "ASM-MOTION-01": {"revolute_step_deg": 5, "slider_step_mm": 1.0},
    "ASM-KEEPOUT-01": {"volume_max_mm3": 1.0e-3},
    "ASM-ENV-01": {"tol": 0.05},
    "ASM-STACK-01": {"fdm_feature_tol": "${profile.accuracy}", "machined_class": "m"},
    "ASM-DFA-01": {"n_ratio_max": 1.5, "efficiency_factor": 3},             # bdk: E = 3 Nmin / t_m (reported)
    "ASM-PCB-01": {"wall_clearance": "${profile.clearance_pcb}", "keepout_center_tol": 0.3},
    # §11 export A15-A16
    "EXP-STEP-01": {"volume_rel_tol": 0.001, "placement_tol": 1.0e-4},
    "EXP-FCSTD-01": {"move_tol": 1.0e-6, "verified_freecad": ["1.0"]},
}
PARAM_CONF = {  # thresholds whose conf differs from the row's leading letter (CAD_RULES conf column)
    "FDM-INS-01": {"depth_margin": Conf.U},                                   # "U depth margin"
    "FDM-SNAP-01": {"deflection_coeff_tapered": Conf.S, "eps_perm.PLA": Conf.U, "eps_perm.PETG": Conf.U},
    "FAST-ENG-01": {"min_engagement_d.cast_iron": Conf.S, "insert_margin": Conf.D},
    "FAST-EDGE-01": {"steel_edge_factor": Conf.U},                            # "U (steel)"
    "IM-RAD-01": {"abs_wall_max": Conf.U},                                    # "~3 mm"
}
RESOLVED = {  # ${...} references resolved against the default profile and the tables
    "FDM-OVH-01": {"max_deg_from_vertical": 45}, "FDM-BRG-01": {"warn_span": 5, "max_span": 10},
    "FDM-HOLE-03": {"hole_comp_radius": 0.0}, "FDM-BED-01": {"build_volume": [256, 256, 256]},
    "FAST-CLR-01": {"hole_comp_radius": 0.0},
    "FAST-SELFTAP-01": {"pilot_factor": 0.8, "pilot_factor_high_strength": 0.88, "boss_od_factor": 2.0,
                        "engagement_factor": 2.0},
    "FAST-NUT-01": {"gap": 0.10}, "FAST-LEN-01": {"lengths": [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40]},
    "FIT-FDM-01": {"gap_per_side": {"press": 0.05, "tight": 0.10, "slip": 0.20, "running": 0.30,
                                    "print_in_place": 0.50}},
    "ASM-CLR-01": {"c_static": 0.30, "c_moving": 0.30, "c_pcb": 1.00}, "ASM-STACK-01": {"fdm_feature_tol": 0.2},
    "ASM-PCB-01": {"wall_clearance": 1.00},
}


@pytest.mark.parametrize("rid", sorted(PARAMS))
def test_params_pinned(rules, rid):
    assert rules[rid].params == PARAMS[rid]


def test_every_rule_is_pinned(rules):
    assert set(rules) == set(PARAMS)


@pytest.mark.parametrize("rid", sorted(PARAMS))
def test_param_conf_pinned(rules, rid):
    assert dict(rules[rid].param_conf) == PARAM_CONF.get(rid, {})


@pytest.mark.parametrize("rid", sorted(RESOLVED))
def test_references_resolve(rules, rid):
    th = R.thresholds(rules[rid])
    assert {k: th[k] for k in RESOLVED[rid]} == RESOLVED[rid]
    assert set(R.param_refs(rules[rid])) == set(RESOLVED[rid])


def test_rows_without_references(rules):
    assert {rid for rid, r in rules.items() if R.param_refs(r)} == set(RESOLVED)


def test_cross_rule_constants(rules):
    # FAST-EDGE-01's FDM ligament is "FDM-WALL-01 hard minimum (0.8)"; A8/A10 reuse the A1 volume threshold.
    assert rules["FAST-EDGE-01"].params["fdm_min_ligament"] == rules["FDM-WALL-01"].params["hard_min"]
    v = rules["ASM-INT-01"].params["volume_max_mm3"]
    assert rules["ASM-ACCESS-01"].params["volume_max_mm3"] == v == rules["ASM-KEEPOUT-01"].params["volume_max_mm3"]
    assert rules["FDM-OVH-01"].params["ceiling_nz"] == rules["FDM-BRG-01"].params["ceiling_nz"]
    assert R.EPS == 1.0e-6


# --------------------------------------------------------------------------- boundary cases
def _calibrated_profile():
    p = copy.deepcopy(P.load_profile())
    p["conf"]["build_volume"] = "V"                     # what a coupon/owner-set printer profile records
    p["calibrated"] = True
    return p


_PIN = dict(port_kind="hole", normal_dot=None, axis_offset=0.02, axis_angle_deg=0.25, diameter_error=0.05,
            depth_shortfall=0.0, common_volume_mm3=None)
_INS = dict(hole_d=4.05, table_hole=4.0, ligament=1.6, table_min_wall=1.6, depth=6.7, table_L=5.7, insert_od=None)
_INS_OD = dict(_INS, hole_d=4.0, insert_od=4.6)                  # M3x5.7: od_std 4.6 (U, CAD_RULES §12.3)
_U_OD = {"value_conf": {"insert_od": Conf.U}}
_SNAP = dict(h=2.0, l=12.0, tapered=False, material="PC", repeated=False)
_SELF = dict(pilot_d=2.4, d=3.0, high_strength=False, boss_od=6.0, engagement=6.0)
_LEN = dict(l=10, grip=3.0, engagement_min=6.0, d=3.0, blind=True, tip_clearance=1.5)
_RIB = dict(rib_t=1.0, height=6.0, root_r=0.6, spacing=4.0, draft_deg=0.5, t=2.0)
_BOSS = dict(wall=1.2, t=2.0, height=14.9, od=5.0, base_r=0.5, outer_draft_deg=0.5, inner_draft_deg=0.26)
_RAD = dict(inside_r=1.0, outside_r=3.0, t=2.0, abs_material=False, wall=2.0)
_EXP = dict(leaf_count_diff=0, max_volume_rel_err=0.001, max_placement_err=1e-4, verdict_changed=False)
_FC = dict(solve_rc=0, max_move=1e-6, perturbation_ok=True)

# (rule, inputs, expected severity, options). options: value_conf, method_conf, profile, conf (expected), capped
CASES = [
    ("PART-VALID-01", dict(n_solids=1, is_valid=True, watertight=True, volume_mm3=100.0), None, {}),
    ("PART-VALID-01", dict(n_solids=2, is_valid=True, watertight=True, volume_mm3=100.0), E, {}),
    ("PART-VALID-01", dict(n_solids=1, is_valid=False, watertight=True, volume_mm3=100.0), E, {}),
    ("PART-VALID-01", dict(n_solids=1, is_valid=True, watertight=False, volume_mm3=100.0), E, {}),
    ("PART-VALID-01", dict(n_solids=1, is_valid=True, watertight=True, volume_mm3=0.0), E, {}),
    ("PART-SPEC-01", dict(excess_mm=0.05), None, {}),
    ("PART-SPEC-01", dict(excess_mm=0.0501), E, {}),
    ("PART-SPEC-02", dict(features_missing=0, underfilled_axes=0, has_last_accepted=True, contract_changed=False,
                          volume_ratio=0.5), None, {}),
    ("PART-SPEC-02", dict(features_missing=0, underfilled_axes=0, has_last_accepted=True, contract_changed=False,
                          volume_ratio=0.49), E, {}),
    ("PART-SPEC-02", dict(features_missing=0, underfilled_axes=0, has_last_accepted=True, contract_changed=True,
                          volume_ratio=0.3), None, {}),
    ("PART-SPEC-02", dict(features_missing=0, underfilled_axes=0, has_last_accepted=False, contract_changed=False,
                          volume_ratio=None), None, {}),
    ("PART-SPEC-02", dict(features_missing=1, underfilled_axes=0, has_last_accepted=False), E, {}),
    ("PART-SPEC-02", dict(features_missing=0, underfilled_axes=1, has_last_accepted=False), E, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="face", normal_dot=0.9999), None, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="face", normal_dot=0.99989), E, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="face", normal_dot=-1.0), E, {}),                  # no face at the origin
    ("PART-PORT-01", dict(_PIN), None, {}),
    ("PART-PORT-01", dict(_PIN, axis_offset=0.0201), E, {}),
    ("PART-PORT-01", dict(_PIN, axis_offset=float("inf")), E, {}),                           # no cylinder at all
    ("PART-PORT-01", dict(_PIN, axis_angle_deg=0.2501), E, {}),
    ("PART-PORT-01", dict(_PIN, diameter_error=-0.0501), E, {}),
    ("PART-PORT-01", dict(_PIN, depth_shortfall=1e-7), None, {}),                            # float noise
    ("PART-PORT-01", dict(_PIN, depth_shortfall=0.001), E, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="shaft", diameter_error=0.06), E, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="keepout", common_volume_mm3=1e-3), None, {}),
    ("PART-PORT-01", dict(_PIN, port_kind="keepout", common_volume_mm3=1.1e-3), E, {}),
    ("PART-HYG-01", dict(param_literals=0, deprecated_calls=0), None, {}),
    ("PART-HYG-01", dict(param_literals=1, deprecated_calls=0), W, {}),
    ("PART-HYG-01", dict(param_literals=0, deprecated_calls=1), W, {}),
    # FDM
    ("FDM-WALL-01", dict(t=1.2, on_load_path=False), None, {}),
    ("FDM-WALL-01", dict(t=1.19, on_load_path=False), W, {}),
    ("FDM-WALL-01", dict(t=0.8, on_load_path=False), W, {}),
    ("FDM-WALL-01", dict(t=0.8 - 1e-7, on_load_path=False), W, {}),
    ("FDM-WALL-01", dict(t=0.79, on_load_path=False), E, {}),
    ("FDM-WALL-01", dict(t=0.6, on_load_path=False), E, {}),                                 # negative control: 0.6 fin
    ("FDM-WALL-01", dict(t=1.4, on_load_path=True), I, {}),
    ("FDM-WALL-01", dict(t=1.5, on_load_path=True), None, {}),
    ("FDM-OVH-01", dict(overhang_area_mm2=1.0), None, {}),
    ("FDM-OVH-01", dict(overhang_area_mm2=1.0001), E, {"conf": Conf.V}),
    ("FDM-BRG-01", dict(span_mm=5.0, opposite_supports=2), None, {}),
    ("FDM-BRG-01", dict(span_mm=5.01, opposite_supports=2), W, {}),
    ("FDM-BRG-01", dict(span_mm=10.0, opposite_supports=2), W, {}),
    ("FDM-BRG-01", dict(span_mm=10.01, opposite_supports=2), E, {}),
    ("FDM-BRG-01", dict(span_mm=30.0, opposite_supports=1), None, {}),                       # cantilever -> FDM-OVH-01
    ("FDM-HOLE-01", dict(d=2.0), None, {}),
    ("FDM-HOLE-01", dict(d=1.99), E, {}),
    ("FDM-HOLE-01", dict(d=1.5), E, {}),                                                     # negative control
    ("FDM-HOLE-02", dict(d=5.0, teardrop=False), None, {}),
    ("FDM-HOLE-02", dict(d=5.01, teardrop=False), W, {}),
    ("FDM-HOLE-02", dict(d=8.0, teardrop=False), W, {}),
    ("FDM-HOLE-02", dict(d=8.01, teardrop=False), E, {}),
    ("FDM-HOLE-02", dict(d=12.0, teardrop=True), None, {}),
    ("FDM-HOLE-03", dict(fit_critical=True), I, {}),
    ("FDM-HOLE-03", dict(fit_critical=False), None, {}),
    ("FDM-PIN-01", dict(d=3.0, on_load_path=False), None, {}),
    ("FDM-PIN-01", dict(d=2.99, on_load_path=False), W, {}),
    ("FDM-PIN-01", dict(d=1.8, on_load_path=False), W, {}),
    ("FDM-PIN-01", dict(d=1.79, on_load_path=False), E, {}),
    ("FDM-PIN-01", dict(d=4.9, on_load_path=True), I, {}),
    ("FDM-PIN-01", dict(d=5.0, on_load_path=True), None, {}),
    ("FDM-FEAT-01", dict(feature_size=2.0), None, {}),
    ("FDM-FEAT-01", dict(feature_size=1.99), W, {}),
    ("FDM-TEXT-01", dict(text_kind="embossed", stroke=0.9, on_vertical_face=False, height=5.0), None, {}),
    ("FDM-TEXT-01", dict(text_kind="embossed", stroke=0.89, on_vertical_face=False, height=5.0), W, {}),
    ("FDM-TEXT-01", dict(text_kind="engraved", stroke=0.5, on_vertical_face=False, height=5.0), None, {}),
    ("FDM-TEXT-01", dict(text_kind="engraved", stroke=0.49, on_vertical_face=False, height=5.0), W, {}),
    ("FDM-TEXT-01", dict(text_kind="engraved", stroke=0.6, on_vertical_face=True, height=1.99), W, {}),
    ("FDM-TEXT-01", dict(text_kind="engraved", stroke=0.6, on_vertical_face=True, height=2.0), None, {}),
    ("FDM-BASE-01", dict(unchamfered_mating_bed_edges=0, bed_or_down_fillets=0, large_part=False,
                         base_corner_r=0.0), None, {}),
    ("FDM-BASE-01", dict(unchamfered_mating_bed_edges=1, bed_or_down_fillets=0, large_part=False,
                         base_corner_r=0.0), W, {}),
    ("FDM-BASE-01", dict(unchamfered_mating_bed_edges=0, bed_or_down_fillets=2, large_part=False,
                         base_corner_r=0.0), W, {}),
    ("FDM-BASE-01", dict(unchamfered_mating_bed_edges=0, bed_or_down_fillets=0, large_part=True,
                         base_corner_r=3.9), I, {}),
    ("FDM-BASE-01", dict(unchamfered_mating_bed_edges=0, bed_or_down_fillets=0, large_part=True,
                         base_corner_r=4.0), None, {}),
    ("FDM-THR-01", dict(thread_d=5.0), None, {}),
    ("FDM-THR-01", dict(thread_d=4.0), W, {}),
    ("FDM-INS-01", dict(_INS), None, {}),
    ("FDM-INS-01", dict(_INS, hole_d=4.0501), E, {"conf": Conf.V}),
    ("FDM-INS-01", dict(_INS, hole_d=3.6), E, {}),                                           # C1 "insert hole 3.6"
    ("FDM-INS-01", dict(_INS, ligament=1.59), E, {}),
    ("FDM-INS-01", dict(_INS, depth=6.69), W, {"conf": Conf.U}),                             # U depth margin
    # §12.3 / §13: the boss wall against the real insert OD: 1.9 - (4.6 - 4.0) / 2 = 1.6 = min_wall passes ...
    ("FDM-INS-01", dict(_INS_OD, ligament=1.9), None, _U_OD),
    ("FDM-INS-01", dict(_INS_OD, ligament=1.89), W, {**_U_OD, "conf": Conf.U}),             # 1.59 < 1.6
    # ... the review case: 1.7 mm from the hole wall is 1.4 mm from the OD -> WARN (OD is U), never ERROR
    ("FDM-INS-01", dict(_INS_OD, ligament=1.7), W, {**_U_OD, "conf": Conf.U}),
    ("FDM-INS-01", dict(_INS_OD, ligament=1.7), W, {}),                     # WARN even if a check forgets the U conf
    ("FDM-INS-01", dict(_INS_OD, ligament=1.59), E, _U_OD),                 # the §4 hole-wall ERROR still wins
    # CAD_RULES conflict made visible (owner decision): FAST-BOSS-01 'boss: auto' = hole + 2 x min_wall = 7.2 for M3,
    # i.e. ligament 1.6 from the hole wall but 1.3 from the 4.6 OD -> every auto-stamped M3 insert boss WARNs.
    ("FDM-INS-01", dict(_INS_OD, ligament=(7.2 - 4.0) / 2), W, {**_U_OD, "conf": Conf.U}),
    ("FDM-BED-01", dict(bbox_x=256.0, bbox_y=256.0, bbox_z=256.0), None, {}),
    ("FDM-BED-01", dict(bbox_x=256.1, bbox_y=10.0, bbox_z=10.0), W, {"capped": True, "conf": Conf.U}),
    ("FDM-BED-01", dict(bbox_x=10.0, bbox_y=10.0, bbox_z=256.1), E, {"profile": "calibrated", "conf": Conf.V}),
    ("FDM-SNAP-01", dict(_SNAP, y=2.0), E, {"conf": Conf.V}),                                # 1.5*2*2/144 = 0.0417
    ("FDM-SNAP-01", dict(_SNAP, y=1.9), I, {}),                                              # 0.0396
    ("FDM-SNAP-01", dict(_SNAP, y=1.2, repeated=True), E, {}),                               # 0.025 > 0.6*0.04
    ("FDM-SNAP-01", dict(_SNAP, y=1.1, repeated=True), I, {}),                               # 0.0229
    ("FDM-SNAP-01", dict(_SNAP, y=1.0, material="PLA"), W, {"capped": True, "conf": Conf.U}),
    ("FDM-SNAP-01", dict(_SNAP, y=1.0, material="PETG"), W, {"capped": True, "conf": Conf.U}),
    ("FDM-SNAP-01", dict(_SNAP, y=0.7, material="PLA"), I, {}),                              # 0.0146 < 0.015
    # tapered (Bayer design type 2): y = 1.09 eps l^2 / h, so eps = h y / (1.09 l^2) - 1.09 divides, it is a
    # DEFLECTION coefficient like the 0.67 of y = 0.67 eps l^2 / h (= eps 1.5 h y / l^2).
    ("FDM-SNAP-01", dict(_SNAP, y=3.14, tapered=True), E, {"conf": Conf.S}),                # 2*3.14/(1.09*144) = 0.04001
    ("FDM-SNAP-01", dict(_SNAP, y=3.13, tapered=True), I, {}),                               # 0.03988
    ("FDM-SNAP-01", dict(_SNAP, y=2.7, tapered=True), I, {}),               # 0.0344 (1.09 as a multiplier gave 0.0409)
    ("FDM-SNAP-01", dict(_SNAP, y=1.4, material="PC/ABS"), E, {}),                           # 0.0292 > 0.025
    # fasteners
    ("FAST-CLR-01", dict(d=3.45, table_d=3.4, comp_d=0.0), None, {}),
    ("FAST-CLR-01", dict(d=3.4501, table_d=3.4, comp_d=0.0), E, {"conf": Conf.S}),
    ("FAST-CLR-01", dict(d=3.1, table_d=3.4, comp_d=0.0), E, {}),                            # C1 "hole shrunk by 0.3"
    ("FAST-CLR-01", dict(d=3.6, table_d=3.4, comp_d=0.2), None, {}),
    ("FAST-TAP-01", dict(d=2.55, table_d=2.5), None, {}),
    ("FAST-TAP-01", dict(d=2.5501, table_d=2.5), E, {}),
    ("FAST-TAP-01", dict(d=6.75, table_d=6.80), None, {}),                                   # M8 D - P vs table
    ("FAST-SELFTAP-01", dict(_SELF), None, {}),
    ("FAST-SELFTAP-01", dict(_SELF, pilot_d=2.4501), E, {}),
    ("FAST-SELFTAP-01", dict(_SELF, pilot_d=2.64, high_strength=True), None, {}),
    ("FAST-SELFTAP-01", dict(_SELF, boss_od=5.99), E, {}),
    ("FAST-SELFTAP-01", dict(_SELF, engagement=5.99), E, {}),
    ("FAST-CBORE-01", dict(cbore_d=6.5, table_cbore_d=6.5, depth=3.4, k=3.0), None, {}),
    ("FAST-CBORE-01", dict(cbore_d=6.5 - 1e-7, table_cbore_d=6.5, depth=3.4, k=3.0), None, {}),
    ("FAST-CBORE-01", dict(cbore_d=6.49, table_cbore_d=6.5, depth=3.4, k=3.0), E, {}),
    ("FAST-CBORE-01", dict(cbore_d=6.5, table_cbore_d=6.5, depth=3.39, k=3.0), E, {}),
    ("FAST-CSK-01", dict(has_csk_port=True), W, {"conf": Conf.U}),
    ("FAST-CSK-01", dict(has_csk_port=False), None, {}),
    ("FAST-NUT-01", dict(af=5.7, table_s=5.5, depth=2.4, table_m=2.4), None, {}),            # 5.5 + 2 x 0.10
    ("FAST-NUT-01", dict(af=5.7501, table_s=5.5, depth=2.4, table_m=2.4), E, {}),
    ("FAST-NUT-01", dict(af=5.5, table_s=5.5, depth=2.4, table_m=2.4), E, {}),               # no tight gap modelled
    ("FAST-NUT-01", dict(af=5.7, table_s=5.5, depth=2.39, table_m=2.4), E, {}),
    ("FAST-ENG-01", dict(hole_kind="insert", engagement=5.2, d=3.0, insert_L=5.7), None, {}),
    ("FAST-ENG-01", dict(hole_kind="insert", engagement=5.19, d=3.0, insert_L=5.7), E, {"conf": Conf.D}),
    ("FAST-ENG-01", dict(hole_kind="tapped", material_class="steel", engagement=3.0, d=3.0), None, {}),
    ("FAST-ENG-01", dict(hole_kind="tapped", material_class="steel", engagement=2.99, d=3.0), E, {"conf": Conf.V}),
    ("FAST-ENG-01", dict(hole_kind="tapped", material_class="cast_iron", engagement=4.5, d=3.0), None, {}),
    ("FAST-ENG-01", dict(hole_kind="tapped", material_class="cast_iron", engagement=4.49, d=3.0), E,
     {"conf": Conf.S}),
    ("FAST-ENG-01", dict(hole_kind="tapped", material_class="aluminium", engagement=5.99, d=3.0), E, {}),
    ("FAST-ENG-01", dict(hole_kind="selftap", material_class="plastic_selftap", engagement=6.0, d=3.0), None, {}),
    ("FAST-LEN-01", dict(_LEN), None, {}),
    ("FAST-LEN-01", dict(_LEN, l=9), E, {}),                                                 # not a series length
    ("FAST-LEN-01", dict(_LEN, l=8), E, {}),                                                 # 8 < 3 + 6
    ("FAST-LEN-01", dict(_LEN, tip_clearance=1.49), E, {}),
    ("FAST-LEN-01", dict(_LEN, blind=False, tip_clearance=None), None, {}),
    ("FAST-BLIND-01", dict(tip_clearance=1.5, d=3.0, cnc_tapped=False, tapped_length=0.0), None, {}),
    ("FAST-BLIND-01", dict(tip_clearance=1.49, d=3.0, cnc_tapped=False, tapped_length=0.0), E, {}),
    ("FAST-BLIND-01", dict(tip_clearance=2.0, d=3.0, cnc_tapped=True, tapped_length=4.5), I, {}),
    ("FAST-BLIND-01", dict(tip_clearance=2.0, d=3.0, cnc_tapped=True, tapped_length=4.49), E, {}),
    ("FAST-BLIND-01", dict(tip_clearance=2.0, d=3.0, cnc_tapped=True, tapped_length=9.0), None, {}),
    ("FAST-BOSS-01", dict(od=7.2, d=3.0, insert_hole=4.0, insert_min_wall=1.6), None, {}),
    ("FAST-BOSS-01", dict(od=7.19, d=3.0, insert_hole=4.0, insert_min_wall=1.6), E, {}),
    ("FAST-BOSS-01", dict(od=6.0, d=3.0, insert_hole=0.0, insert_min_wall=0.0), None, {}),
    ("FAST-BOSS-01", dict(od=5.99, d=3.0, insert_hole=0.0, insert_min_wall=0.0), E, {}),
    ("FAST-EDGE-01", dict(edge_class="fdm", ligament=0.8), None, {}),
    ("FAST-EDGE-01", dict(edge_class="fdm", ligament=0.79), E, {"conf": Conf.D}),
    ("FAST-EDGE-01", dict(edge_class="steel", e_min=7.92, d0=6.6), None, {}),
    ("FAST-EDGE-01", dict(edge_class="steel", e_min=7.9, d0=6.6), W, {"conf": Conf.U}),
    ("FAST-LT-01", dict(metal_bolted=True), I, {"conf": Conf.U}),
    ("FAST-LT-01", dict(metal_bolted=False), None, {}),
    ("FAST-PRELOAD-01", dict(metal_bolted=True), I, {"conf": Conf.U}),
    ("FAST-PRELOAD-01", dict(metal_bolted=False), None, {}),
    # fits
    ("FIT-FDM-01", dict(gap=0.22, fit="slip"), None, {}),
    ("FIT-FDM-01", dict(gap=0.2201, fit="slip"), E, {"conf": Conf.V}),
    ("FIT-FDM-01", dict(gap=0.30, fit="running"), None, {}),
    ("FIT-FDM-01", dict(gap=0.47, fit="print_in_place"), E, {}),
    ("FIT-FDM-01", dict(gap=0.10, fit="press"), W, {"capped": True, "conf": Conf.U}),        # press gap is U
    ("FIT-ISO286-01", dict(nominal_mismatch=0.0, axis_offset=0.02, axis_angle_deg=0.1, declared_category="clearance",
                           computed_category="clearance"), None, {}),
    ("FIT-ISO286-01", dict(nominal_mismatch=0.0, axis_offset=0.0201, axis_angle_deg=0.0,
                           declared_category="clearance", computed_category="clearance"), E, {}),
    ("FIT-ISO286-01", dict(nominal_mismatch=0.0, axis_offset=0.0, axis_angle_deg=0.11,
                           declared_category="clearance", computed_category="clearance"), E, {}),
    ("FIT-ISO286-01", dict(nominal_mismatch=0.01, axis_offset=0.0, axis_angle_deg=0.0,
                           declared_category="clearance", computed_category="clearance"), E, {}),
    ("FIT-ISO286-01", dict(nominal_mismatch=0.0, axis_offset=0.0, axis_angle_deg=0.0,
                           declared_category="interference", computed_category="transition"), E, {"conf": Conf.S}),
    ("FIT-PRESS-01", dict(hoop_stress=100.0, yield_strength=150.0), None, {}),
    ("FIT-PRESS-01", dict(hoop_stress=100.1, yield_strength=150.0), W, {}),
    # CNC
    ("CNC-WALL-01", dict(t=0.8, material_class="metal"), None, {}),
    ("CNC-WALL-01", dict(t=0.79, material_class="metal"), W, {}),
    ("CNC-WALL-01", dict(t=0.49, material_class="metal"), E, {}),
    ("CNC-WALL-01", dict(t=1.5, material_class="plastic"), None, {}),
    ("CNC-WALL-01", dict(t=1.49, material_class="plastic"), W, {}),
    ("CNC-WALL-01", dict(t=0.99, material_class="plastic"), E, {}),
    ("CNC-POCKET-01", dict(depth=40.0, width=10.0), None, {}),
    ("CNC-POCKET-01", dict(depth=40.1, width=10.0), W, {}),
    ("CNC-CORNER-01", dict(sharp=True, fillet_r=0.0, depth=10.0), E, {}),
    ("CNC-CORNER-01", dict(sharp=False, fillet_r=10 / 3, depth=10.0), None, {}),
    ("CNC-CORNER-01", dict(sharp=False, fillet_r=3.3, depth=10.0), W, {}),
    ("CNC-HOLE-01", dict(depth=12.0, d=3.0), None, {}),
    ("CNC-HOLE-01", dict(depth=12.1, d=3.0), W, {}),
    ("CNC-HOLE-01", dict(depth=30.0, d=3.0), W, {}),
    ("CNC-HOLE-01", dict(depth=30.1, d=3.0), E, {}),
    ("CNC-HOLE-01", dict(depth=1.0, d=0.99), E, {}),
    ("CNC-TOL-01", dict(), I, {"conf": Conf.S}),
    # sheet metal
    ("SM-BENDR-01", dict(r=1.0, t=1.0), None, {}),
    ("SM-BENDR-01", dict(r=0.99, t=1.0), E, {}),
    ("SM-HOLE-01", dict(feature="hole", size=1.0, t=1.0), None, {}),
    ("SM-HOLE-01", dict(feature="hole", size=0.99, t=1.0), E, {}),
    ("SM-HOLE-01", dict(feature="slot", size=1.5, t=1.0), None, {}),
    ("SM-HOLE-01", dict(feature="slot", size=1.49, t=1.0), E, {}),
    ("SM-HOLEEDGE-01", dict(edge_dist=2.0, t=1.0), None, {}),
    ("SM-HOLEEDGE-01", dict(edge_dist=1.99, t=1.0), E, {}),
    ("SM-BEND-01", dict(dist=4.0, feature_size=2.0, t=1.0, r=1.0), None, {}),
    ("SM-BEND-01", dict(dist=3.99, feature_size=2.0, t=1.0, r=1.0), W, {}),
    ("SM-BEND-01", dict(dist=2.99, feature_size=2.0, t=1.0, r=1.0), E, {}),                 # < 2 T + R
    ("SM-BEND-01", dict(dist=3.2, feature_size=2.0, t=1.0, r=1.0), W, {}),
    ("SM-BEND-01", dict(dist=3.49, feature_size=3.0, t=1.0, r=1.0), E, {}),                 # < 2.5 T + R
    ("SM-FLANGE-01", dict(flange_len=4.0, t=1.0, r=1.0), None, {}),
    ("SM-FLANGE-01", dict(flange_len=3.99, t=1.0, r=1.0), E, {}),
    ("SM-FLANGE-01", dict(flange_len=5.49, t=1.0, r=3.0), E, {}),                           # 2.5 T + R = 5.5
    ("SM-RELIEF-01", dict(relief_width=2.0, relief_length=2.0, corner_r=0.5, t=1.0, r=1.0), None, {}),
    ("SM-RELIEF-01", dict(relief_width=1.99, relief_length=2.0, corner_r=0.5, t=1.0, r=1.0), W, {}),
    ("SM-RELIEF-01", dict(relief_width=2.0, relief_length=1.99, corner_r=0.5, t=1.0, r=1.0), W, {}),
    ("SM-RELIEF-01", dict(relief_width=2.0, relief_length=2.0, corner_r=0.49, t=1.0, r=1.0), W, {}),
    ("SM-TAB-01", dict(feature="tab", width=3.2, length=16.0, t=1.0), None, {}),
    ("SM-TAB-01", dict(feature="tab", width=3.19, length=10.0, t=1.0), E, {}),
    ("SM-TAB-01", dict(feature="tab", width=3.2, length=16.1, t=1.0), E, {}),
    ("SM-TAB-01", dict(feature="tab", width=4.0, length=10.0, t=2.0), None, {}),
    ("SM-TAB-01", dict(feature="tab", width=3.99, length=10.0, t=2.0), E, {}),
    ("SM-TAB-01", dict(feature="notch", width=1.016, t=1.0), None, {}),
    ("SM-TAB-01", dict(feature="notch", width=1.0, t=1.0), E, {}),
    ("SM-TAB-01", dict(feature="hem", hem_id=1.0, hem_return=6.0, t=1.0), None, {}),
    ("SM-TAB-01", dict(feature="hem", hem_id=0.99, hem_return=6.0, t=1.0), E, {}),
    ("SM-TAB-01", dict(feature="hem", hem_id=1.0, hem_return=5.99, t=1.0), E, {}),
    ("SM-TAB-01", dict(feature="bend", bend_r=1.524, t=1.0), None, {}),
    ("SM-TAB-01", dict(feature="bend", bend_r=1.6, t=1.0), I, {}),
    # injection moulding
    ("IM-DRAFT-01", dict(draft_deg=0.5), None, {}),
    ("IM-DRAFT-01", dict(draft_deg=0.49), E, {}),
    ("IM-DRAFT-01", dict(draft_deg=0.0), E, {}),          # zero draft fails too (safe reading of "0 < draft < 0.5")
    ("IM-RIB-01", dict(_RIB), None, {}),
    ("IM-RIB-01", dict(_RIB, rib_t=0.79), W, {}),
    ("IM-RIB-01", dict(_RIB, rib_t=1.21), W, {}),
    ("IM-RIB-01", dict(_RIB, height=6.01), W, {}),
    ("IM-RIB-01", dict(_RIB, root_r=0.49), W, {}),
    ("IM-RIB-01", dict(_RIB, root_r=0.81), W, {}),
    ("IM-RIB-01", dict(_RIB, spacing=3.99), W, {}),
    ("IM-RIB-01", dict(_RIB, draft_deg=0.49), W, {}),
    ("IM-BOSS-01", dict(_BOSS), None, {}),
    ("IM-BOSS-01", dict(_BOSS, wall=1.21), W, {}),
    ("IM-BOSS-01", dict(_BOSS, height=15.0), W, {}),
    ("IM-BOSS-01", dict(_BOSS, base_r=0.49), W, {}),
    ("IM-BOSS-01", dict(_BOSS, base_r=1.01), W, {}),
    ("IM-BOSS-01", dict(_BOSS, outer_draft_deg=0.49), W, {}),
    ("IM-BOSS-01", dict(_BOSS, inner_draft_deg=0.25), W, {}),
    ("IM-RAD-01", dict(_RAD), None, {}),
    ("IM-RAD-01", dict(_RAD, inside_r=0.99, outside_r=2.99), W, {}),
    ("IM-RAD-01", dict(_RAD, outside_r=3.1), W, {}),
    ("IM-RAD-01", dict(_RAD, abs_material=True, wall=3.0), None, {}),
    ("IM-RAD-01", dict(_RAD, abs_material=True, wall=3.1), W, {"conf": Conf.U}),
    ("IM-RAD-01", dict(_RAD, abs_material=False, wall=3.1), None, {}),
    # assembly
    ("ASM-PLACE-01", dict(unreachable=0, loop_mismatch=0), None, {}),
    ("ASM-PLACE-01", dict(unreachable=1, loop_mismatch=0), E, {}),
    ("ASM-PLACE-01", dict(unreachable=0, loop_mismatch=1), E, {}),
    ("ASM-INT-01", dict(overlap_mm3=1e-3, press_fit=False, expected_overlap_mm3=0.0), None, {}),
    ("ASM-INT-01", dict(overlap_mm3=1.1e-3, press_fit=False, expected_overlap_mm3=0.0), E, {}),
    ("ASM-INT-01", dict(overlap_mm3=46.73, press_fit=False, expected_overlap_mm3=0.0), E, {}),  # standoff 2 mm low
    ("ASM-INT-01", dict(overlap_mm3=10.0, press_fit=True, expected_overlap_mm3=10.0), None, {}),
    ("ASM-INT-01", dict(overlap_mm3=8.0, press_fit=True, expected_overlap_mm3=10.0), None, {}),
    ("ASM-INT-01", dict(overlap_mm3=12.0, press_fit=True, expected_overlap_mm3=10.0), None, {}),
    ("ASM-INT-01", dict(overlap_mm3=7.99, press_fit=True, expected_overlap_mm3=10.0), E, {}),
    ("ASM-INT-01", dict(overlap_mm3=12.01, press_fit=True, expected_overlap_mm3=10.0), E, {}),
    ("ASM-INT-01", dict(overlap_mm3=10.0, press_fit=False, expected_overlap_mm3=10.0), E, {}),
    ("ASM-CONTACT-01", dict(declared=True, origin_dist=0.0099, z_dot=-1.0, min_dist=0.0), None, {}),
    ("ASM-CONTACT-01", dict(declared=True, origin_dist=0.01, z_dot=-1.0, min_dist=0.0), E, {}),
    ("ASM-CONTACT-01", dict(declared=True, origin_dist=0.0, z_dot=-0.99996, min_dist=0.0), E, {}),
    ("ASM-CONTACT-01", dict(declared=True, origin_dist=0.0, z_dot=-0.99997, min_dist=0.0), None, {}),
    ("ASM-CONTACT-01", dict(declared=True, origin_dist=0.0, z_dot=-1.0, min_dist=0.01), E, {}),
    ("ASM-CONTACT-01", dict(declared=False, min_dist=0.0), E, {}),
    ("ASM-CONTACT-01", dict(declared=False, min_dist=0.3), None, {}),
    ("ASM-CLR-01", dict(pair_class="static", min_dist=0.30), None, {}),
    ("ASM-CLR-01", dict(pair_class="static", min_dist=0.29), E, {"conf": Conf.D}),
    ("ASM-CLR-01", dict(pair_class="moving", min_dist=0.30), None, {}),
    ("ASM-CLR-01", dict(pair_class="moving", min_dist=0.29), E, {"conf": Conf.V}),
    ("ASM-CLR-01", dict(pair_class="pcb", min_dist=1.0), None, {}),
    ("ASM-CLR-01", dict(pair_class="pcb", min_dist=0.99), E, {}),
    ("ASM-CLR-01", dict(pair_class="machined", min_dist=0.5, machined_stack=0.4), None, {}),
    ("ASM-CLR-01", dict(pair_class="machined", min_dist=0.49, machined_stack=0.4), E, {}),
    ("ASM-COAX-01", dict(axis_offset=0.05, axis_angle_deg=0.5), None, {}),
    ("ASM-COAX-01", dict(axis_offset=0.0501, axis_angle_deg=0.0), E, {}),
    ("ASM-COAX-01", dict(axis_offset=0.0, axis_angle_deg=0.51), E, {}),
    ("ASM-HOLEPAT-01", dict(position_error=0.4, hole_d=3.4, fastener_d=3.0, floating=True), None, {}),
    ("ASM-HOLEPAT-01", dict(position_error=0.41, hole_d=3.4, fastener_d=3.0, floating=True), W, {"conf": Conf.U}),
    ("ASM-HOLEPAT-01", dict(position_error=0.2, hole_d=3.4, fastener_d=3.0, floating=False), None, {}),
    ("ASM-HOLEPAT-01", dict(position_error=0.21, hole_d=3.4, fastener_d=3.0, floating=False), W, {}),
    ("ASM-FAST-01", dict(length_violation=False, head_unseated=False, engagement_violation=False,
                         screw_clash=False), None, {}),
    ("ASM-FAST-01", dict(length_violation=True, head_unseated=False, engagement_violation=False,
                         screw_clash=False), E, {}),
    ("ASM-FAST-01", dict(length_violation=False, head_unseated=False, engagement_violation=False,
                         screw_clash=True), E, {}),
    ("ASM-DOF-01", dict(underconstrained_undeclared=0, contradictory=0), None, {}),
    ("ASM-DOF-01", dict(underconstrained_undeclared=1, contradictory=0), E, {}),
    ("ASM-SEQ-01", dict(stuck_parts=0, insertion_dirs=2), None, {}),
    ("ASM-SEQ-01", dict(stuck_parts=0, insertion_dirs=3), W, {}),
    ("ASM-SEQ-01", dict(stuck_parts=1, insertion_dirs=1), E, {}),
    ("ASM-ACCESS-01", dict(tool_overlap_mm3=1e-3), None, {}),
    ("ASM-ACCESS-01", dict(tool_overlap_mm3=0.002), W, {}),
    ("ASM-MOTION-01", dict(clash_poses=0, clearance_violations=0, missing_end_contacts=0), None, {}),
    ("ASM-MOTION-01", dict(clash_poses=1, clearance_violations=0, missing_end_contacts=0), E, {}),
    ("ASM-MOTION-01", dict(clash_poses=0, clearance_violations=0, missing_end_contacts=1), E, {}),
    ("ASM-KEEPOUT-01", dict(overlap_mm3=1e-3), None, {}),
    ("ASM-KEEPOUT-01", dict(overlap_mm3=1.1e-3), E, {}),
    ("ASM-ENV-01", dict(excess_mm=0.05, plan_overlaps=0), None, {}),
    ("ASM-ENV-01", dict(excess_mm=0.0501, plan_overlaps=0), E, {}),
    ("ASM-ENV-01", dict(excess_mm=0.0, plan_overlaps=1), E, {}),
    ("ASM-STACK-01", dict(nominal=0.4, sum_tol=0.4), I, {}),
    ("ASM-STACK-01", dict(nominal=0.3, sum_tol=0.1 + 0.2), I, {}),          # 0.3 - 0.30000000000000004 is float noise
    ("ASM-STACK-01", dict(nominal=0.39, sum_tol=0.4), E, {}),
    ("ASM-DFA-01", dict(n_parts=6, n_min=4), None, {}),
    ("ASM-DFA-01", dict(n_parts=7, n_min=4), W, {}),
    ("ASM-PCB-01", dict(min_wall_dist=1.0, keepout_center_offset=0.3, holes_not_coaxial=0), None, {}),
    ("ASM-PCB-01", dict(min_wall_dist=0.99, keepout_center_offset=0.0, holes_not_coaxial=0), E, {}),
    ("ASM-PCB-01", dict(min_wall_dist=2.0, keepout_center_offset=0.31, holes_not_coaxial=0), E, {}),
    ("ASM-PCB-01", dict(min_wall_dist=2.0, keepout_center_offset=0.0, holes_not_coaxial=1), E, {}),
    # export
    ("EXP-STEP-01", dict(_EXP), None, {}),
    ("EXP-STEP-01", dict(_EXP, leaf_count_diff=1), E, {}),
    ("EXP-STEP-01", dict(_EXP, max_volume_rel_err=0.0011), E, {}),
    ("EXP-STEP-01", dict(_EXP, max_placement_err=1.1e-4), E, {}),
    ("EXP-STEP-01", dict(_EXP, verdict_changed=True), E, {}),
    ("EXP-FCSTD-01", dict(_FC), None, {}),
    ("EXP-FCSTD-01", dict(_FC, solve_rc=1), E, {"conf": Conf.V}),
    ("EXP-FCSTD-01", dict(_FC, max_move=2e-6), E, {}),
    ("EXP-FCSTD-01", dict(_FC, perturbation_ok=False), E, {}),
    ("EXP-FCSTD-01", dict(_FC, perturbation_ok=False), W, {"method_conf": Conf.U, "capped": True,
                                                           "conf": Conf.U}),          # FreeCAD 1.1.4 is U
]


def _ids():
    seen: dict[str, int] = {}
    out = []
    for rid, _, sev, _ in CASES:
        seen[rid] = seen.get(rid, 0) + 1
        out.append(f"{rid}-{seen[rid]}-{sev.value if sev else 'ok'}")
    return out


@pytest.mark.parametrize("rid,inputs,expected,opt", CASES, ids=_ids())
def test_boundary(rules, rid, inputs, expected, opt):
    profile = _calibrated_profile() if opt.get("profile") == "calibrated" else None
    v = R.classify(rules[rid], inputs, profile=profile, value_conf=opt.get("value_conf"),
                   method_conf=opt.get("method_conf"))
    assert v.severity is expected, v
    assert v.capped is opt.get("capped", False)
    if "conf" in opt:
        assert v.conf is opt["conf"]


def test_every_rule_and_severity_is_exercised(rules):
    """Each row: every severity in its sev fires in some case (uncapped), and some case does not fire it."""
    by_rule: dict[str, set] = {}
    for rid, _, sev, opt in CASES:
        if not opt.get("capped"):
            by_rule.setdefault(rid, set()).add(sev)
    missing = {}
    for rid, row in rules.items():
        want = set(row.sev)
        always_info = row.sev.get(I) == "True"
        want.add(I if always_info else None)
        got = by_rule.get(rid, set())
        if not want <= got:
            missing[rid] = sorted(str(s) for s in want - got)
    assert not missing, missing


# --------------------------------------------------------------------------- Bayer snap-fit example I (bayer, p.16)
# Typed by hand from the Bayer guide: calculation example I, design type 2 (thickness tapering to h/2), PC,
# l = 19, h = 3.28, y = 2.4 -> eps = y h / (1.09 l^2) = 2.4 * 3.28 / (1.09 * 361) = 2.0005 %, which Bayer gives as
# 2.0 %. Reading 1.09 as a strain multiplier (1.09 h y / l^2) gives 2.38 % instead.
_BAYER_I = dict(h=3.28, l=19.0, y=2.4, tapered=True, repeated=False)


def test_bayer_example_1_strain_is_2_percent(rules):
    snap = rules["FDM-SNAP-01"]
    # eps(2.4) = 2.0005 % > 2.0 % (PC-GF20 limit) and < 2.2 % (PC-GF10 limit); the multiplier reading (2.38 %) would
    # exceed PC-GF10 too.
    assert R.classify(snap, dict(_BAYER_I, material="PC-GF20")).severity is E
    assert R.classify(snap, dict(_BAYER_I, material="PC-GF10")).severity is I
    # eps crosses 2.0 % at y = 0.02 * 1.09 * 361 / 3.28 = 2.39927: pins eps(2.4) to within 0.03 %
    assert R.classify(snap, dict(_BAYER_I, material="PC-GF20", y=2.399)).severity is I
    # and the PC example itself (eps_perm 4 %) passes with margin
    assert R.classify(snap, dict(_BAYER_I, material="PC")).severity is I


@pytest.mark.parametrize("y,sev", [(4.4, I),      # 3.67 % per Bayer, under PC's 4 % (the multiplier reading: 4.36 %)
                                   (4.79, I),     # 3.9934 %
                                   (4.80, E)])    # 4.0017 % > 4 %
def test_bayer_example_1_geometry_against_pc_limit(rules, y, sev):
    v = R.classify(rules["FDM-SNAP-01"], dict(_BAYER_I, material="PC", y=y))
    assert v.severity is sev and (sev is not E or v.conf is Conf.S)


def test_constant_section_is_the_067_deflection_form(rules):
    """1.5 h y / l^2 is y h / (0.67 l^2) to 0.5 % (CAD_RULES: 'equal to y·h/(0.67·l²)'); the tapered hook carries
    1.09 / 0.67 = 1.63 x the deflection of a constant one at the same strain."""
    snap = rules["FDM-SNAP-01"]
    base = dict(h=2.0, l=12.0, material="PC", repeated=False)
    y_const = 0.04 * 144 / (1.5 * 2.0)                      # strain exactly 4 % for the constant section: 1.92
    y_taper = 0.04 * 1.09 * 144 / 2.0                       # strain exactly 4 % for the tapered hook: 3.1392
    assert R.classify(snap, dict(base, tapered=False, y=y_const * 0.999)).severity is I
    assert R.classify(snap, dict(base, tapered=False, y=y_const * 1.001)).severity is E
    assert R.classify(snap, dict(base, tapered=True, y=y_taper * 0.999)).severity is I
    assert R.classify(snap, dict(base, tapered=True, y=y_taper * 1.001)).severity is E
    assert y_taper / y_const == pytest.approx(1.09 * 1.5, rel=1e-12)
