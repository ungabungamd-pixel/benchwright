"""Build benchwright-submission.zip from the repository: the overview, the worked examples, the docs, the videos and the
source.

    python demo/make_submission.py --videos path/to/videos_dir_or_old_submission.zip -o benchwright-submission.zip

Layout (the same numbering as earlier submissions, plus the general-path examples and the source):
    00_README.md
    01_overview/            README, SUBMISSION, the one-page overview
    02_claw-drone_custom-board/, 03_claw-drone_bought-boards/, 04_camera-drone-300g/, 07_rc-car-dog-chase/
    05_videos/              the demo and explainer videos (copied from --videos)
    06_docs/                every page in docs/
    09_general/<project>/   one folder per general-path example (examples/general-*)
    08_source/              the repository at HEAD (git archive), so it runs before the repo is public
"""
from __future__ import annotations

import argparse
import io
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = "benchwright-submission"
EXAMPLES = {"02_claw-drone_custom-board": "claw-drone-custom-board", "03_claw-drone_bought-boards":
            "claw-drone-bought-boards", "04_camera-drone-300g": "camera-drone-300g",
            "07_rc-car-dog-chase": "rc-car-dog-chase"}


def add_dir(z: zipfile.ZipFile, src: Path, dst: str) -> int:
    n = 0
    for p in sorted(src.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            z.write(p, f"{TOP}/{dst}/{p.relative_to(src).as_posix()}")
            n += 1
    return n


def videos(z: zipfile.ZipFile, src: Path | None) -> int:
    if src is None:
        return 0
    n = 0
    if src.suffix == ".zip":
        with zipfile.ZipFile(src) as old:
            for name in old.namelist():
                if "/05_videos/" in name and name.endswith(".mp4"):
                    z.writestr(f"{TOP}/05_videos/{Path(name).name}", old.read(name))
                    n += 1
    else:
        for p in sorted(src.glob("*.mp4")):
            z.write(p, f"{TOP}/05_videos/{p.name}")
            n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default=str(ROOT.parent / "benchwright-submission.zip"))
    ap.add_argument("--videos", help="a folder of .mp4 files, or an earlier submission zip to take 05_videos from")
    a = ap.parse_args()
    out = Path(a.out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "demo" / "submission_README.md", f"{TOP}/00_README.md")
        for f in ("README.md", "SUBMISSION.md", "docs/submission-overview.md"):
            z.write(ROOT / f, f"{TOP}/01_overview/{Path(f).name}")
        counts = {}
        for dst, ex in EXAMPLES.items():
            counts[dst] = add_dir(z, ROOT / "examples" / ex, dst)
        for ex in sorted((ROOT / "examples").glob("general-*")):
            counts[ex.name] = add_dir(z, ex, f"09_general/{ex.name.removeprefix('general-')}")
        counts["06_docs"] = add_dir(z, ROOT / "docs", "06_docs")
        z.write(ROOT / "bench" / "results" / "small-models-8gb.md", f"{TOP}/06_docs/small-models-8gb.md")
        counts["05_videos"] = videos(z, Path(a.videos) if a.videos else None)
        src = subprocess.run(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT, capture_output=True, check=True)
        with zipfile.ZipFile(io.BytesIO(src.stdout)) as g:
            for name in g.namelist():
                if not name.endswith("/"):
                    z.writestr(f"{TOP}/08_source/{name}", g.read(name))
            counts["08_source"] = len(g.namelist())
    for k, v in counts.items():
        print(f"{k}: {v} files")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
