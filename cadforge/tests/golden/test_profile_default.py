"""C0: CAD_RULES §2 default FDM profile (profiles/fdm_default.yaml), every value + its confidence pinned."""
from __future__ import annotations

import shutil

import pytest
import yaml

from cadforge import profiles as P
from cadforge import tables as T
from forge_interfaces.findings import Conf

# value, conf, sources (CAD_RULES §2 comments)
PINS = {
    "nozzle": (0.4, "D", ["harness"]),                                       # "(0.4 mm nozzle)"
    "line_width": (0.45, "V", ["prusa_kb"]),
    "overhang_max_deg": (45, "V", ["hubs_fdm", "uzh_fdm", "prusa_kb", "hydra_fff"]),   # from vertical
    "bridge_warn": (5, "V", ["hubs_fdm"]),
    "bridge_max": (10, "V", ["hydra_fff"]),                                  # "<10 mm starting point"
    "accuracy": (0.2, "V", ["prusa_kb"]),                                    # "accurate to at least 0.2 mm"
    "gap_per_side.press": (0.05, "U", ["harness"]),                          # derived, no source -> calibrate
    "gap_per_side.tight": (0.10, "V", ["hydra_fff"]),
    "gap_per_side.slip": (0.20, "V", ["hydra_fff"]),
    "gap_per_side.running": (0.30, "V", ["prusa_kb"]),                       # ">= 0.3 for moving parts"
    "gap_per_side.print_in_place": (0.50, "V", ["uzh_fdm"]),
    "hole_comp_radius": (0.0, "D", ["bambu_comp", "orca_tol"]),              # never baked into CAD by default
    "build_volume": ([256, 256, 256], "U", ["harness"]),                     # PLACEHOLDER (U)
    "clearance_static": (0.30, "D", ["harness", "prusa_kb"]),                # D from accuracy 0.2 + margin
    "clearance_pcb": (1.00, "D", ["harness"]),                               # ASM-PCB-01 (D)
}


@pytest.fixture(scope="module")
def prof():
    return P.load_profile()


@pytest.mark.parametrize("path", list(PINS))
def test_pinned_value_conf_src(prof, path):
    value, conf, src = PINS[path]
    assert P.profile_value(prof, path) == value
    assert P.profile_conf(prof, path) is Conf(conf)
    assert P.profile_src(prof, path) == src


def test_every_value_is_pinned(prof, leaves):
    values = {k: prof[k] for k in P.VALUE_KEYS}
    expected = {}
    for path, (v, _, _) in PINS.items():
        top, _, sub = path.partition(".")
        (expected.setdefault(top, {}).__setitem__(sub, v) if sub else expected.__setitem__(top, v))
    assert leaves(values) == leaves(expected)
    assert set(prof["conf"]) == {p for p in PINS}


def test_identity(prof):
    assert prof["id"] == "fdm_default@v1" and prof["calibrated"] is False
    assert P.profile_label(prof) == "fdm_default@v1 default"


def test_whole_gap_dict_is_as_weak_as_press(prof):
    assert P.profile_conf(prof, "gap_per_side") is Conf.U
    assert P.profile_conf(prof, "build_volume.0") is Conf.U       # a list element inherits the list's conf


@pytest.mark.parametrize("fit,gap,conf", [("press", 0.05, Conf.U), ("tight", 0.10, Conf.V), ("slip", 0.20, Conf.V),
                                          ("running", 0.30, Conf.V), ("print_in_place", 0.50, Conf.V)])
def test_fdm_fit_lookup(fit, gap, conf):
    r = T.lookup_standard("fdm_fit", fit)
    assert r.values["gap_per_side"] == gap and r.values["bore_add"] == round(2 * gap, 6) and r.conf is conf


# --------------------------------------------------------------------------- calibrated profiles override defaults
def _profiles_dir(tmp_path):
    d = tmp_path / "profiles"
    (d / "printers").mkdir(parents=True)
    shutil.copy(P.PROFILES_DIR / "fdm_default.yaml", d / "fdm_default.yaml")
    return d


def test_calibrated_profile_overrides_and_is_labelled(tmp_path):
    d = _profiles_dir(tmp_path)
    (d / "printers" / "mk4-PETG.yaml").write_text(yaml.safe_dump({
        "version": 2, "overhang_max_deg": 50, "bridge_max": 15, "gap_per_side": {"press": 0.05, "slip": 0.15},
        "build_volume": [250, 210, 220]}), encoding="utf-8")
    p = P.load_profile("mk4", "PETG", profiles_dir=d)
    assert p["calibrated"] is True and p["id"] == "mk4-PETG@v2"
    assert P.profile_label(p) == "mk4-PETG@v2 calibrated"
    assert p["overhang_max_deg"] == 50 and p["bridge_max"] == 15 and p["build_volume"] == [250, 210, 220]
    assert p["gap_per_side"]["slip"] == 0.15 and p["gap_per_side"]["tight"] == 0.10      # untouched default kept
    assert P.profile_conf(p, "gap_per_side.press") is Conf.V                              # measured on the coupon
    assert P.profile_conf(p, "build_volume") is Conf.V
    assert P.profile_src(p, "overhang_max_deg") == ["coupon"]
    assert P.profile_conf(p, "line_width") is Conf.V and P.profile_src(p, "line_width") == ["prusa_kb"]


def test_calibrated_profile_typo_is_an_error(tmp_path):
    d = _profiles_dir(tmp_path)
    (d / "printers" / "mk4-PLA.yaml").write_text("overhang_max_dg: 50\n", encoding="utf-8")
    with pytest.raises(P.ProfileError, match="unknown keys"):
        P.load_profile("mk4", "PLA", profiles_dir=d)


def test_missing_calibrated_profile(tmp_path):
    with pytest.raises(FileNotFoundError, match="coupon"):
        P.load_profile("nope", "PLA", profiles_dir=_profiles_dir(tmp_path))
