"""Make the run a video is drawn from, and its 3D scene: replay a recorded general-path run into RUN_DIR and write
RUN_DIR/scene.pkl (every printed part and bought part, placed, with its assembly step).

    python demo/video/dumpscene_general.py RUN_DIR "<request>" CASSETTE

With a live run folder that already holds design.json (your own run), pass "-" as CASSETTE: the run is repeated from
its own cassette.jsonl, so the scene matches it exactly.
"""
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchwright.design.general import pipeline as GP, review as RV  # noqa: E402
from benchwright.design.llm import ReplayLLM  # noqa: E402

run, request, cassette = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
if cassette == "-":
    cassette = run / "cassette.jsonl"
d, ledger, res = GP.run(request, run, llm=ReplayLLM(Path(cassette)), online=False)
items = RV.scene(res["info"])
out = [dict(name=i.name, group=i.group, color=i.color, step=i.step, tris=i.tris, line=i.line, width=i.width,
            alpha=i.alpha) for i in items]
pickle.dump(out, open(run / "scene.pkl", "wb"))
print("items", len(out), "cost", d.cost())
