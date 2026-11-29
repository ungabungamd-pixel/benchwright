# cadforge/tests/

Owned by the cadforge builders. Planned layout (CAD_RULES §15, HARNESS_DESIGN §6.1, §7.3):

- `golden/` C0: one test per table value with its source in the test; overhang 30/45/60 deg; ISO 286 examples;
  M3 into CNCK M3x5.7 with a 3 mm grip -> 8 mm.
- `negative/` the four verified negative controls (standoff 2 mm low -> 46.73 mm3 ASM-INT-01; 0.6 mm fin ->
  FDM-WALL-01; 8 mm lip -> FDM-OVH-01 240 mm2; 1.5 mm hole -> FDM-HOLE-01) and C1 mutations.
- C6 export fidelity (A15 round trip, A16 solve + perturbation; use the `freecadcmd_path` fixture).
- loop plumbing tests with `ScriptedLLM`; real-Ollama runs marked `@pytest.mark.ollama` (fixture `ollama_base`).

pytest runs in `--import-mode=importlib`, so no `__init__.py` is needed here; shared fixtures are in the repo-root
`conftest.py`.
