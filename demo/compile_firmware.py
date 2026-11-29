"""Compile the firmware a general-path run wrote, with arduino-cli, for the board the design chose.

    python demo/compile_firmware.py runs/<project> [runs/<other> ...]

Needs arduino-cli with the board's core and the libraries the sketch's header names. Prints one line per run:
the board, the FQBN, and OK or the compiler's first error lines.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main(dirs) -> int:
    cli = shutil.which("arduino-cli") or r"C:\Program Files\Arduino CLI\arduino-cli.exe"
    bad = 0
    for d in map(Path, dirs):
        ino = d / "firmware" / "firmware.ino"
        if not ino.exists():
            print(f"{d.name}: no firmware.ino (no microcontroller, or a Raspberry Pi script)")
            continue
        pins = json.loads((d / "design.json").read_text(encoding="utf-8"))["numbers"]["pins"]
        fq = pins.get("fqbn")
        if not fq:
            print(f"{d.name}: {pins.get('board')}: no arduino-cli board id known")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            sk = Path(tmp) / "firmware"
            sk.mkdir()
            shutil.copy(ino, sk / "firmware.ino")
            r = subprocess.run([cli, "compile", "--fqbn", fq, str(sk)], capture_output=True, text=True)
        if r.returncode == 0:
            size = next((l for l in r.stdout.splitlines() if "Sketch uses" in l), "")
            print(f"{d.name}: {pins.get('board')} ({fq}): OK. {size}")
        else:
            bad += 1
            err = [l for l in (r.stderr + r.stdout).splitlines() if "error" in l.lower()][:4]
            print(f"{d.name}: {pins.get('board')} ({fq}): FAILED\n    " + "\n    ".join(err))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
