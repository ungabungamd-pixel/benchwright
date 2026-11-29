"""Assembly-side internals (build step P1). The public seams stay where the skeleton put them:

  cadforge.place      closed-form placement from mates (A0)
  cadforge.features   interface feature stamping (AF-1)
  cadforge.stubs      neighbour interface stubs for independent part builds
  cadforge.assemble   the A0-A14 engine entry point (assemble())
  cadforge.export     STEP / BOM / print list / per-part files / views + A15 EXP-STEP-01
  cadforge.freecad    FCStd via freecadcmd + A16 EXP-FCSTD-01 (FreeCAD 1.0 reference format branch)

This package holds the shared machinery behind them:

  occ.py        OCP/CadQuery kernel: Mat4 <-> Location, interference (OCCT BOPAlgo COMMON fuzzy 1e-5 + HasErrors,
                manifold3d mesh fallback, else CHECK-FAIL), min distance, cylinder axes, ray casts
  sizes.py      table sizes for stamping/fasteners, read through cadforge.tables (the ONLY size source, AF-1)
  rulemeta.py   src/conf/thresholds for the ASM-*/EXP-* rule ids (from cadforge.rules when available)
  fasteners.py  installed-state ISO 4762 screw / insert / nut solids and AF-2 length selection
  dof.py        twist-space degree-of-freedom bookkeeping (A6 ASM-DOF-01)
  scene.py      a node loaded from disk: NodeSpec + contracts + leaf solids + fixed refs + frozen children
  engine.py     A0-A14 over a placed scene
  refs.py       hand-written reference projects (E1 standoff stack, E3 hinge, PCB tray) for C1/C6 tests
"""
