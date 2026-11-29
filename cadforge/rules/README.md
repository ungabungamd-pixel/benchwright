# cadforge/rules/

One YAML file per rule family (`part`, `fdm`, `fasteners`, `fits`, `cnc`, `sheet`, `im`, `asm`, `export`), each a
list of rows in the CAD_RULES §18 schema (`forge_interfaces.cad.RuleRow`): 69 rows = every id in CAD_RULES §3-§11
(rules-2026.11.26-draft1). Loaded and validated by `cadforge.rules.load_rules()`. `_sources.yaml` is the citation
registry (CAD_RULES §1 keys plus four marked `cad_rules_s1: false`); files starting with `_` are not rule files.

## Row fields

| Field | Meaning |
|---|---|
| `id`, `alias` | CAD_RULES id; `A0`..`A16` for §10/§11 rows |
| `statement`, `conf`, `src` | copied verbatim from the CAD_RULES row (drift-tested against the markdown) |
| `level`, `process` | from "Applies to" (`metal` -> `[cnc, sheet]`; §10 rows `asm`, §11 rows `exp`) |
| `params` | thresholds. Literal numbers, or `${profile.<key>}` / `${tables.<path>}` resolved at check time |
| `param_conf` | per-threshold conf where it differs from the leading `conf` letter (dotted keys: `eps_perm.PLA`) |
| `inputs` | what the check must measure (name -> meaning/unit) |
| `enums` | allowed values of an enumerated input (`port_kind: [face, hole, shaft, keepout]`); required for every input a `sev` expression compares with a string constant, and every such constant must be listed |
| `sev` | `ERROR` / `WARN` / `INFO` -> expression over `params` + `inputs` |
| `check` | `cadforge.checks.<family>.<fn>` (names aligned with the P1 checks where they exist) |
| `waivable` | `false` only for ASM-INT-01 |

## How a check uses a row

```python
from cadforge import rules as R
rule = R.load_rules()["FDM-INS-01"]
lk = tables.lookup_standard("heat_set_insert", "CNCK-M3x5.7")
od = tables.lookup_standard("heat_set_insert", "M3:od")          # U; for sizes without an OD pass insert_od=None
v = R.classify(rule, {"hole_d": 4.31, "table_hole": lk.values["hole"], "ligament": 1.7,
                      "table_min_wall": lk.values["min_wall"], "depth": 6.7, "table_L": lk.values["L"],
                      "insert_od": od.values["od"]},
               value_conf={"table_hole": lk.conf, "table_min_wall": lk.conf, "table_L": lk.conf,
                           "insert_od": od.conf})
if not v.ok:
    findings.append(R.make_finding(rule, v, measured={...}, at=(x, y, z)))
```

`R.thresholds(rule)` gives the resolved params when a check needs a limit inside its method (e.g.
`R.overhang_facets(n_z, centroid_z, z_min, R.thresholds(rule), cantilever=mask)`, the single definition of the
FDM-OVH-01 facet test n_z < -sin(max_deg)). Ceilings held on fewer than 2 opposite sides are overhangs (CAD_RULES
FDM-BRG-01): `R.ceiling_regions(mesh, ceiling_nz, bed_tol)` gives each ceiling region's `opposite_supports`,
`R.cantilever_ceiling_facets` the mask, and `R.overhang_regions(mesh, ovh_params, min_opposite_supports)` runs the
whole FDM-OVH-01 path on a trimesh mesh (the §15 8 mm lip -> one 240 mm2 region -> ERROR, golden-tested).

## What classify refuses (RuleEvalError -> CHECK-FAIL, never a pass)

- an undeclared input name, or a declared input the fired path needs that is missing;
- a NaN anywhere in a value (nested lists/tuples/dicts/numpy arrays too), in a resolved threshold, or produced inside
  an expression (`inf - inf`, `0 * inf`); a division by zero or overflow. `+-inf` is allowed (e.g. `axis_offset = inf`
  when no cylinder exists) and judged normally;
- a value of an enumerated input outside its `enums` (case-sensitive; `None` only if listed). So a check that passes
  a PortType name (`bore`, `boss`, `hole_clear`) to PART-PORT-01 instead of the evidence class fails loudly instead of
  satisfying every branch.

## Confidence (CAD_RULES §0: U may only WARN or INFO)

Enforced three ways: (1) `RuleRow` refuses ERROR on a row whose conf starts with U; (2) `load_rules` refuses an
ERROR expression that reads a param whose `param_conf` is U; (3) `classify` caps an ERROR to WARN when the governing
conf of the condition that fired is U - a U profile value (`build_volume`, `gap_per_side.press` until the coupon
print), a U table cell (M8 insert row, ISO 286 s6 outside 10-18 mm, passed via `value_conf`), a U sub-value
(`eps_perm.PLA`) or `method_conf=U` (EXP-FCSTD-01 on an unverified FreeCAD version).

## `eps`

`eps` = 1e-6 (mm or deg), numerical noise floor: in comparisons of a measured length/angle with a limit, a value
exactly at the limit passes (`t < hard_min - eps`, `span > max_span + eps`, `abs(d - table) > tol + eps`). It is not
used on dimensionless dots/ratios/strains, volumes, inclusive `>=` limits, or the 1e-4 / 1e-6 export tolerances.

## Deliberate encoding choices (all tested; review them)

- IM-DRAFT-01: CAD_RULES says `0 < draft < 0.5° -> ERROR`; encoded `draft < 0.5` so a zero-draft wall also fails
  (the literal reading would exempt exactly the walls the rule targets).
- FAST-TAP-01, FAST-LT-01, FAST-PRELOAD-01: "metal" is encoded as process `[cnc, sheet]`.
- FAST-EDGE-01: the sheet-metal branch is SM-HOLEEDGE-01's job (as CAD_RULES says); the steel branch (U) only WARNs.
- FDM-BASE-01 `large_part`: CAD_RULES gives no size; the check decides and passes a boolean.
- FDM-SNAP-01 tapered hook: Bayer's design type 2 is the deflection form `y = 1.09·ε·l²/h`, so the row computes
  `ε = h·y / (1.09·l²)` (param `deflection_coeff_tapered: 1.09`, S), the same pattern as the constant section's
  `y = 0.67·ε·l²/h` (`ε = 1.5·h·y/l²`). Golden-tested on Bayer calculation example I (ε = 2.0 %).
- FDM-INS-01: §4 measures the ligament from the hole wall (ERROR); §12.3 / §13 judge the boss wall against the real
  insert OD - encoded as a WARN-only condition on input `insert_od` (None where CAD_RULES has no OD), because the only
  OD given (M3x5.7 ≈ 4.6) is U. Promoting it to ERROR when a verified OD exists is an owner decision.
- IM-RAD-01: the ABS wall limit reads a boolean `abs_material`, not a material-name string (no spelling of a
  material name can switch it off).
- FAST-EDGE-01 `edge_class: other` is an explicit "no FAST-EDGE-01 limit" class (e.g. machined aluminium).
- PART-PORT-01 `port_kind` is the evidence class (face | hole | shaft | keepout), not the PortType: the check maps
  bore / hole_* / cbore / nut_trap -> hole and shaft / boss -> shaft.
- Alternatives CAD_RULES quotes but does not enforce are kept as reference params (`emboss_stroke_uzh_xometry`,
  `xometry_ductile_t`, `protolabs_*`, `special_tooling_depth_d`, `boss_od_factor_trf_pilot`, ...).
