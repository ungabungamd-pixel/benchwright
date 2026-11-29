"""cadforge: the CAD core and its LLM loops (HARNESS_DESIGN §3.3; rules in CAD_RULES.md).

Deterministic core (no LLM):
  rules.py tables.py profiles.py      rule rows + cited tables + printer profiles (P0, CAD_RULES §2, §12, §18)
  place.py features.py stubs.py       closed-form placement, interface feature stamping, neighbour stubs (P1)
  checks/                             one function per rule id (PART-*, FDM-*, FAST-*, FIT-*, CNC-*, SM-*, ASM-*, EXP-*)
  assemble.py autofix.py validate.py  A0-A14 engine, AF-1..AF-7, R-DEC-1..7 / I1-I8 / ChangeOrder policy
  export.py freecad.py coupon.py      STEP/BOM/3MF/views + A15, FCStd + A16 via freecadcmd, calibration coupon
  audit.py cli.py                     `cadforge check <file>` (P2) and the CLI build|check|coupon|rebuild
  sandbox.py runner.py cache.py       untrusted body.py execution (subprocess now, bwrap on the box), build cache
LLM loops (P3):
  loop/                               intake, planner, interface designer, builder, integrator, report, pipeline
All data types come from forge_interfaces (never redefine them here).
"""
__version__ = "0.0.1"
