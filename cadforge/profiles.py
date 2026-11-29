"""Process profiles (CAD_RULES §2): profiles/fdm_default.yaml and calibrated
profiles/printers/<printer>-<filament>.yaml (written after the coupon print). A calibrated profile overrides every
FDM guide default for gaps, overhang, bridge span and hole compensation. Reports state calibrated vs default.

Every value has a confidence (profile['conf'], dotted keys) and sources (profile['src']). The default profile's
`build_volume` and `gap_per_side.press` are U, so a rule that reads them can only WARN until the owner calibrates
(cadforge.rules.classify caps it)."""
from __future__ import annotations

import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from forge_interfaces.findings import Conf

PROFILES_DIR = Path(__file__).resolve().parent / "profiles"
VALUE_KEYS = ("nozzle", "line_width", "overhang_max_deg", "bridge_warn", "bridge_max", "accuracy", "gap_per_side",
              "hole_comp_radius", "build_volume", "clearance_static", "clearance_pcb")
GAP_KEYS = ("press", "tight", "slip", "running", "print_in_place")
META_KEYS = ("id", "version", "calibrated", "conf", "src", "printer", "filament", "note")
_RANK = {Conf.U: 0, Conf.D: 1, Conf.S: 2, Conf.V: 3}


class ProfileError(ValueError):
    pass


def _leaves(prefix: str, v: Any) -> list[str]:
    if isinstance(v, dict):
        return [p for k, sub in v.items() for p in _leaves(f"{prefix}.{k}", sub)]
    return [prefix]


def _check(p: dict, where: str) -> None:
    unknown = set(p) - set(VALUE_KEYS) - set(META_KEYS)
    if unknown:
        raise ProfileError(f"{where}: unknown keys {sorted(unknown)} (typo?)")
    if "gap_per_side" in p:
        bad = set(p["gap_per_side"]) - set(GAP_KEYS)
        if bad:
            raise ProfileError(f"{where}: unknown gap_per_side keys {sorted(bad)}")
    for k, c in p.get("conf", {}).items():
        Conf(c)


@lru_cache(maxsize=16)
def _read(path: str) -> dict:
    p = Path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ProfileError(f"{p}: top level must be a mapping")
    _check(data, str(p))
    return data


def load_profile(printer: str = "default", filament: str | None = None, profiles_dir: Path | None = None) -> dict:
    """Profile dict with keys line_width, overhang_max_deg, bridge_warn, bridge_max, accuracy, gap_per_side{...},
    hole_comp_radius, build_volume, clearance_static, clearance_pcb, plus 'id' and 'calibrated' (bool).
    Also 'version', 'conf' {dotted key: V|S|D|U} and 'src' {dotted key: [source keys]}.

    printer='default' -> fdm_default.yaml. Otherwise profiles/printers/<printer>-<filament>.yaml (or <printer>.yaml
    when filament is None) is merged over the default; its values count as calibrated (conf V, src 'coupon') unless
    the file states its own conf/src."""
    d = profiles_dir or PROFILES_DIR
    base = copy.deepcopy(_read(str((d / "fdm_default.yaml").resolve())))
    for k in VALUE_KEYS:
        if k not in base:
            raise ProfileError(f"fdm_default.yaml: missing {k}")
    if set(base["gap_per_side"]) != set(GAP_KEYS):
        raise ProfileError("fdm_default.yaml: gap_per_side needs exactly " + ", ".join(GAP_KEYS))
    missing = [p for k in VALUE_KEYS for p in _leaves(k, base[k]) if profile_conf(base, p, strict=True) is None]
    if missing:
        raise ProfileError(f"fdm_default.yaml: no conf for {missing}")
    base["id"] = f"{base['id']}@v{base['version']}"
    if printer == "default":
        return base
    name = f"{printer}-{filament}" if filament else printer
    path = d / "printers" / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"no calibrated profile {path} (run `cadforge coupon` and record the results)")
    cal = copy.deepcopy(_read(str(path.resolve())))
    out = base
    for k in VALUE_KEYS:
        if k not in cal:
            continue
        if k == "gap_per_side":
            for g, v in cal[k].items():
                out[k][g] = v
                out["conf"][f"{k}.{g}"] = cal.get("conf", {}).get(f"{k}.{g}", "V")
                out["src"][f"{k}.{g}"] = cal.get("src", {}).get(f"{k}.{g}", ["coupon"])
        else:
            out[k] = cal[k]
            out["conf"][k] = cal.get("conf", {}).get(k, "V")
            out["src"][k] = cal.get("src", {}).get(k, ["coupon"])
    out["id"] = f"{name}@v{cal.get('version', 1)}"
    out["version"] = cal.get("version", 1)
    out["calibrated"] = True
    out["printer"], out["filament"] = printer, filament
    return out


def profile_conf(profile: dict, path: str, *, strict: bool = False) -> Conf | None:
    """Confidence of a profile value by dotted path ('gap_per_side.press'). A dict path gives the weakest of its
    leaves; a list element ('build_volume.0') inherits the list's conf. strict=True returns None when unknown."""
    confs = profile.get("conf", {})
    p = path
    while p:
        if p in confs:
            return Conf(confs[p])
        subs = [Conf(c) for k, c in confs.items() if k.startswith(p + ".")]
        if subs:
            return min(subs, key=_RANK.__getitem__)
        if "." not in p:
            break
        p = p.rsplit(".", 1)[0]
    if strict:
        return None
    raise KeyError(f"no confidence recorded for profile value {path!r}")


def profile_src(profile: dict, path: str) -> list[str]:
    srcs = profile.get("src", {})
    p = path
    while p:
        if p in srcs:
            return list(srcs[p])
        subs = sorted({s for k, v in srcs.items() if k.startswith(p + ".") for s in v})
        if subs:
            return subs
        if "." not in p:
            break
        p = p.rsplit(".", 1)[0]
    return []


def profile_value(profile: dict, path: str) -> Any:
    v: Any = profile
    for tok in path.split("."):
        if isinstance(v, list) and tok.isdigit():
            v = v[int(tok)]
        elif isinstance(v, dict) and tok in v:
            v = v[tok]
        else:
            raise KeyError(f"unknown profile value {path!r}")
    return v


def profile_hash(profile: dict) -> str:
    """sha256 of the canonical profile (values + conf + src), for rules.lock."""
    body = json.dumps({k: profile[k] for k in sorted(profile)}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def profile_label(profile: dict) -> str:
    """'<id> calibrated' | '<id> default' - the CheckReport.profile string."""
    return f"{profile['id']} {'calibrated' if profile.get('calibrated') else 'default'}"
