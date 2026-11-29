# cadforge/checks (build step P1: deterministic DFM and fitment checks)

One function per rule id, named by the rule row's `check:` path (`cadforge/rules/*.yaml`, build step P0).
Every check **measures** the row's declared `inputs` on CadQuery/OCCT solids. Then `cadforge.rules.classify`
evaluates the row's `sev` expressions and decides the severity. A U threshold, whether it comes from the row, the
profile or a table, caps an ERROR to WARN. Checks never compare against a threshold of their own. A check that cannot
evaluate is a **CHECK-FAIL**: a missing input or param, an OCCT boolean *and* the mesh fallback failing, a feature
kind nothing can count, or no material data. A CHECK-FAIL makes the report not clean. It is never a pass.
Checks that loop over ports, fastener stacks, stubs or required features judge **each item on its own**
(`base.each`): an item that cannot be evaluated is a CHECK-FAIL that carries the findings of the other items, so one
bad port never hides another port's ERROR.

| Module | Rules | Notes |
|---|---|---|
| `geom.py` | – | Measuring kernel. Per-face tessellation (trimesh + face map). `BRepAdaptor_Surface` cylinders with concave/convex sense from the oriented normal. The `harness/evals/cad.py` hole-axis method (canonical axis, centre projected onto the plane through the origin). `BRepAlgoAPI_Common` (fuzzy 1e-5, `IsDone`, result validity) with a manifold3d fallback marked `mesh-checked`. `BRepExtrema_DistShapeShape`, `BRepClass3d_SolidClassifier`, and exact B-rep rays (`IntCurvesFace_ShapeIntersector`). |
| `base.py` | – | `thresholds/param` (P0 `resolve_params`), `method` (measuring knobs with stated defaults), `judge/check` (classify → Finding), caches, print orientation. |
| `std.py` | – | The only place that knows `lookup_standard` table/key/value names; carries each value's conf into `classify`. |
| `part.py` | PART-VALID/SPEC-01/SPEC-02/PORT/HYG | |
| `fdm.py` | FDM-WALL/OVH/BRG/HOLE-01..03/PIN/FEAT/TEXT/THR/BASE/INS/BED/SNAP | |
| `fasteners.py` | FAST-CLR/TAP/SELFTAP/CBORE/CSK/NUT/BOSS/EDGE (part), ENG/LEN/BLIND/LT/PRELOAD (asm) | stack model in `fastener_stack` |
| `fits.py` | FIT-FDM-01, FIT-ISO286-01, FIT-PRESS-01 | FIT-PRESS-01 is always CHECK-FAIL: no materials table |
| `cnc.py` | CNC-WALL/HOLE/TOL/CORNER/POCKET | `BRepOffset_Analyse` + `ChFiDS_Concave` verified on OCP 7.9.3.1 |
| `asm.py` | ASM-PLACE/INT/CONTACT/CLR/COAX/HOLEPAT/FAST/DOF/SEQ/ACCESS/MOTION/KEEPOUT/ENV/STACK/DFA/PCB | A0-A14 on placed leaf solids |
| `export.py` | EXP-STEP-01, EXP-FCSTD-01 | judge the round trip / solve results that `cadforge.export` / `cadforge.freecad` produce |
| `sheet.py`, `im.py` | SM-*, IM-* | **not implemented**: those rows are CHECK-FAIL for sheet/IM parts |
| `refs/` | C1 suite | references E1-E7, 44 mutations, harness, independent table transcription |

Fast regressions for the review findings: `cadforge/tests/checks/test_checks_review_fixes.py` (not `slow`). The
unit-test `sev()` helpers fail on a CHECK-FAIL of the rule under test, so an unevaluable check can never read as an
empty, clean result.

Run: `.venv\Scripts\python.exe -m pytest cadforge/tests/checks -q` (about 4 min, most of it the C1 suite;
`-m "not slow"` skips C1), or `python -m cadforge.checks.refs.harness` for the C1 table.

## Method decisions (D) taken in the checks (each also stated in its docstring)
- **FDM-OVH-01** counts a horizontal ceiling held on fewer than 2 opposite sides as overhang. It exempts the roofs
  of round horizontal holes, which FDM-HOLE-02 judges; otherwise every horizontal M3 hole would fail.
- **FDM-BRG-01**: span = 2 × the largest distance from the ceiling to its *supported* boundary. This differs from
  P0's row text, which says `maximum_inscribed_circle` of the whole outline. The inscribed circle under-reads a
  20 × 8 roof held on its 8 mm ends as 8. Here it reads 20 (tested).
- **FDM-WALL-01 / CNC-WALL-01**: a sample counts only when both trimesh methods (ray and max_sphere) read thin.
  Sampling is allocated per B-rep face (budget clamp(area / 1 mm², 4000, 20000); faces that want more than a
  water-filled cap get the cap, every smaller face keeps 1 mm spacing), so a pocket floor on a 250 mm plate is
  sampled as densely as on a 60 mm one. Clustering is **per level**: the samples under `hard_min` form ERROR
  clusters first, then the remaining samples under `warn_min` (and `load_path_min`) form the next level; two samples
  join within max(1.5 mm, 1.5 × their local sample spacing). A cluster needs `min_cluster_points` samples and is
  judged on its median. The sampling seed is fixed. Tested: 0.5 mm floors of 5 to 20 mm pockets in 60 to 250 mm
  plates are ERRORs, and a 0.5 mm pocket in a 1.15 mm plate is an ERROR plus a WARN for the plate.
- **Ligaments** (FDM-INS-01, FAST-EDGE-01) are measured on exact B-rep rays through material: a coarse 24 × 5
  radial grid, then Nelder-Mead from the best samples over (angle, height), and over (angle, height, axial tilt up
  to 60°) for outer faces inclined to the hole. Tilted rays count only when they leave through a face that is not
  the hole's own face or its neighbour (mouth or floor). This replaces CAD_RULES' "BRepExtrema from the hole face
  to the outer skin": BRepExtrema measures straight through empty space (a counterbore, the rim in the top face),
  the rays measure material. A wall 1.57 mm away whose normal is 7.5° off a coarse ray reads 1.5700 (tested).
- **FDM-INS-01** passes `insert_od` = the real OD of the standard-length insert (`std.insert_od`, table key
  `M3:od`, 4.6, conf U). It is None for a short insert or a size CAD_RULES gives no OD for.
- **PART-PORT-01 face ports**: a coplanar group of planar faces with one outward normal supports the origin when
  the origin lies inside one face's outer boundary (a hole in that face is allowed: E1's seat around a clearance
  hole) or inside the convex hull of the group (the multi-boss PCB datum of the HARNESS_DESIGN §3.3.4 example). A
  plane that only passes the origin, with the material somewhere else, is an ERROR. FDM-BASE-01 uses the same faces.
- **One clearance-hole expectation** (`fasteners.clearance_expected`) for FAST-CLR-01, PART-PORT-01 and the cbore
  check: ISO 273 series + 2 × `hole_comp_radius` on FDM. This is CAD_RULES FAST-CLR-01 ("plus the profile
  hole_comp") and what features.py stamps. The default profile's 0.0 keeps compensation out of the CAD.
- **PART-SPEC-02 counts body geometry only**, never ports or the contract's declarations. Holes and bosses are
  round cylinders, and coaxial cylinders that touch along the axis are one feature (a counterbore with its clearance
  hole). Features that features.py stamped at ports (the `tags`) are excluded. Openings are counted as before. A lip
  counts when there is material beyond its lip port plane (the FIT-FDM-01 lip). A snap hook counts when the
  FDM-SNAP-01 beam measurement finds it. With no lip or snap_hook port there is nothing to measure
  from, so the count is CHECK-FAIL, as it is for any other kind. In audit mode (no tags) the body's port holes
  are body geometry.
- **FDM-SNAP-01 measures the hook**. The snap_hook port convention (the design fixes none) is: origin = centre of
  the beam's root section, z = root to tip, x = the thickness and deflection direction. The check measures l (+z
  from the root to where the material ends), the chord thickness along ±x at 25/50/75 % of l, and the free space
  beside the beam. It raises an ERROR when the hook is absent, when l or the thickness differs from `snap {l, h}`
  (tapered: h(s) = h (1 − s / 2l)) by more than max(0.1 mm, 10 %), or when there is less room than y on both
  sides. The strain is judged on the measured h and l. y cannot be measured on the unloaded part.
- **ASM-COAX-01**: a hole / bore / cbore / csk / shaft / boss port with no cylinder within 2 mm / 5° has an
  unknown axis, so the offset is infinite (ERROR). Only ports with no cylinder by nature (face, lip, groove, snap, a
  nut trap without a through hole) fall back to the declared port axis. ASM-PCB-01's coaxiality uses the same path.
- **Local fit** (part × stubs, HARNESS_DESIGN §3.3.6) runs ASM-INT-01, ASM-CONTACT-01, ASM-CLR-01 and
  ASM-COAX-01. Each stub compound is split into its solids. The part's declared-contact zone is the union of one
  zone per port, grown by the largest ASM-CLR-01 clearance + 0.1: a slab around a face / lip / groove plane, a
  cylinder around a hole / shaft axis wide enough for a screw head, the keepout prism, or a box around a snap port.
  Undeclared contact (≤ eps) and static clearance (< 0.3) are measured on each stub piece minus that zone. COAX
  compares the part's actual cylinder at each axis port with any coaxial stub cylinder (screw proxy, shaft). The
  optional `PartContext.stub_meta` can narrow a stub's declared ports, give its clearance class, or mark it a
  keepout (INT only). The callers (cadforge.loop) do not pass it yet, so every stub piece counts as a static body
  and every part port as declared.
- **EXP-STEP-01** placement error = max(centroid distance, symmetric surface deviation). The deviation is
  BRepExtrema from every vertex and every edge midpoint of one boundary to the other boundary. A leaf turned 90°
  about its own centroid reads 10 mm, not 0. A rotation that maps a shape onto itself reads 0, because it fills
  the same space.
- **FDM-FEAT-01** counts only protruding removed clusters (depth > 1 mm and ≥ 2 × thickness). It defers
  fastener-boss walls to FDM-INS-01 / FAST-BOSS-01, because the CNC Kitchen datasheet min_wall of 1.6 outranks
  the generic 2.0 guide value (CAD_RULES §0 source order).
- **PART-SPEC-02** counts vent slots and windows as non-circular through-openings: inner wires that appear on both
  sides of a wall. Keepout cut-outs are excluded. Blind pockets do not count.
- **ASM-ACCESS-01**: for a counterbored head the tool cylinder starts at the part surface. Starting it at the head
  would make the counterbore wall always block it.
- **ASM-CONTACT-01** also flags a `press_fit` mate whose modelled interference is below 0.8 × the engine-computed
  volume (a declared mate that is not realised). The row's `sev` cannot express this, so the finding is built in
  code using the ASM-INT-01 band.
- **ASM-SEQ-01**: a press-fit partner may be passed only while the overlap does not grow, i.e. moving out along
  the press axis.
- **ASM-MOTION-01**: the current placement is pose 0, and range values are relative to it.
- **Tool axis** for CNC-CORNER/POCKET is local +Z unless `contract.meta['tool_axis']` says otherwise.

## Design inconsistencies the references surfaced (for the owner / design doc)
1. **Heat-set insert stack window.** CAD_RULES requires an insert hole depth of L + 1.0. FAST-ENG-01 requires
   engagement ≥ L − 0.5. FAST-BLIND-01 requires the tip to sit ≥ 0.5 d above the hole bottom.
   - For **M3** (CNCK M3x5.7) the only valid engagement is exactly 5.2 mm. E4 uses a 2.8 mm grip with an M3x8 to
     hit it.
   - For **M4 and larger** no length can pass: the engagement would have to be ≤ L − 1.0 and ≥ L − 0.5 at once.
   - The §15 golden "M3 into CNCK M3x5.7, 3 mm grip → 8 mm" gives an engagement of 5.0 < 5.2, so it fails
     FAST-ENG-01.
2. **The §3.3.4 lip gap fails ASM-STACK-01.** The node.yaml example's `g_lip` (nominal 0.2) fails at the default
   accuracy: 0.2 − 2 × 0.2 < 0. E4 declares only the PCB-to-wall gap.
3. **The §3.3.4 USB-C keepout fails FDM-BRG-01.** With clearance 0.5 the opening is 10.5 mm wide, so its flat roof
   is a bridge longer than 10 mm and an ERROR. E4 uses clearance 0.2 plus a 45° pitched roof.
4. **FIT-PRESS-01 cannot be evaluated.** CAD_RULES has no E / ν / S_y table, so every machined press fit (E5) is
   a CHECK-FAIL.
5. **The design example's PCB boss is too short for its insert.** A boss of 8 − 2 = 6 mm above a 2 mm floor holds
   a 6.7 mm insert hole only by eating into the floor (1.3 mm left). E4 raises the PCB seat to z = 10.
6. **features.py's `boss: auto` (hole + 2 × min_wall = 7.2 for M3) leaves 1.3 mm around the real insert OD 4.6.**
   The P0 FDM-INS-01 row and CAD_RULES §12.3 / §13 judge the boss wall against that OD, so every auto-stamped M3
   insert boss gets the (non-blocking, U) FDM-INS-01 WARN. The references use 4.6 + 2 × 1.6 = 7.8 bosses. Either
   features.py stamps 7.8 or the owner accepts the WARN.
7. **The snap_hook port has no frame convention in the design.** The checks assume the one stated above. The
   interface designer prompt does not state it, so the LLM may write snap ports that the checks cannot read.
