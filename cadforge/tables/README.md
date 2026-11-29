# cadforge/tables/

Cited tables from CAD_RULES §12 (rules-2026.11.26-draft1): `fasteners.yaml` (§12.1 + the §12.3 insert OD),
`self_tap.yaml` (§12.2), `iso286.yaml` (§12.4), `iso2768.yaml` (§12.5). Every value has a golden test with its
source in the test (C0, `cadforge/tests/golden/`) and is drift-checked against the markdown table itself
(`cadforge/tests/rules/test_rules_drift.py`). The ONLY source of sizes: `features.py` stamps from here,
`lookup_standard` serves from here, LLMs never type a size.

Every value has a confidence: fasteners per column (`provenance`, row-level overrides - the M8 insert row is U),
ISO 286 per cell (`unverified:` s6 outside 10-18 mm), the others per file. A lookup reports the weakest conf of the
values it returns (V > S > D > U); pass it to `cadforge.rules.classify(..., value_conf=...)` so a U value can only
WARN.

API (`cadforge.tables`): `lookup_standard(table, key)` for the 12 HARNESS_DESIGN §3.3.6 tables;
`resolve_table_ref('fasteners.M3.insert.hole') -> 4.0` (param `table:` refs; `M2.5` works) and `table_value(ref)`
(value, conf, src); helpers `clearance_hole`, `tap_drill`, `shcs`, `counterbore`, `hex_nut`, `heat_set_insert`,
`insert_od` (U), `next_standard_length`, `self_tap`, `iso286_zone`, `iso286_fit`, `iso2768_tol`.
Keys are stripped before every lookup (`'H7/g6 @8'` finds the same preferred-fit row as `'H7/g6@8'`); `self_tap`
answers only for tabulated sizes (`M3` or `3`; NaN, inf, <= 0 or an untabulated diameter -> KeyError); ISO 286 /
ISO 2768 refuse a non-finite or non-positive size.

Not here: catalog seeds (§12.6, `cadforge/catalog/`, need STEP geometry + ports), synthetic fastener solids (§12.3,
built by the assembler), ISO 10642 countersinks (not yet tabulated: FAST-CSK-01 is WARN-only), ISO 286 H8/H9/H11,
c11/d9/u6 and anything over 50 mm, ISO 2768 classes c/v and > 1000 mm (lookups refuse them with the reason).
