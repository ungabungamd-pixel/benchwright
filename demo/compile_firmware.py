"""Compile the firmware a design wrote, with arduino-cli, for the board the design chose.

    python demo/compile_firmware.py [--install-libs] runs/<project> examples/<example> ...

Takes a run folder (firmware/firmware.ino, design.json) or a package or example folder (06_firmware/firmware.ino,
01_writeup/design.json). Needs arduino-cli with the board's core; with --install-libs it installs the libraries each
sketch's header names ("// Libraries (Arduino Library Manager): A, B (maker)") first. Prints one line per design:
the board, the FQBN, and OK or the compiler's first error lines. Exits 1 when any sketch fails to compile; a design
with no Arduino sketch (a Raspberry Pi script, a flight controller's settings) or no known board id is skipped and
said so.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LIBS = re.compile(r"^//\s*Libraries \(Arduino Library Manager\):\s*(.+)$", re.M)


def find(d: Path) -> tuple[Path | None, Path | None]:
    """The sketch and the design record in a run, package or example folder."""
    ino = next((p for p in (d / "firmware" / "firmware.ino", d / "06_firmware" / "firmware.ino") if p.exists()), None)
    dj = next((p for p in (d / "design.json", d / "01_writeup" / "design.json") if p.exists()), None)
    return ino, dj


def libraries(ino: Path) -> list[str]:
    """The Library Manager names a sketch's header asks for, without the maker in brackets."""
    m = LIBS.search(ino.read_text(encoding="utf-8", errors="replace"))
    if not m or m.group(1).strip().lower() == "none":
        return []
    return [re.sub(r"\s*\([^)]*\)\s*$", "", x).strip() for x in m.group(1).split(",") if x.strip()]


def family(fq: str) -> list[str]:
    """The other boards of a sketch's family (a Nano: the classic, Every and R4), the ones whose cores are installed
    by name in --cores; a sketch for one should compile for each, since the design picks among them by listing."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from benchwright.design.general.electrical import FQBN_BY_CHIP
    for fam in FQBN_BY_CHIP.values():
        ids = [x for _, x in fam]
        if fq in ids:
            return [x for x in ids if ":".join(x.split(":")[:2]) in CORES]
    return [fq]


# the cores CI installs (vendor:architecture); Arduino's own esp32 core (Nano ESP32) and rp2040 (Pico) are not
CORES = {"arduino:avr", "arduino:megaavr", "arduino:renesas_uno", "esp32:esp32"}


def main(argv) -> int:
    install = "--install-libs" in argv
    variants = "--family-variants" in argv
    dirs = [Path(a) for a in argv if not a.startswith("--")]
    cli = shutil.which("arduino-cli") or r"C:\Program Files\Arduino CLI\arduino-cli.exe"
    bad, done, have = 0, 0, set()
    for d in dirs:
        ino, dj = find(d)
        if ino is None or dj is None:
            print(f"{d.name}: no Arduino sketch (no microcontroller, a Raspberry Pi script or flight settings)")
            continue
        pins = json.loads(dj.read_text(encoding="utf-8")).get("numbers", {}).get("pins") or {}
        fq = pins.get("fqbn")
        if not fq:
            print(f"{d.name}: {pins.get('board')}: no arduino-cli board id known, not compiled")
            continue
        if install:
            for lib in libraries(ino):
                if lib not in have:
                    have.add(lib)
                    r = subprocess.run([cli, "lib", "install", lib], capture_output=True, text=True)
                    if r.returncode:
                        print(f"  library {lib!r} would not install: {(r.stderr or r.stdout).strip()[:160]}")
        boards = [fq] + ([x for x in family(fq) if x != fq] if variants else [])
        for b in boards:
            with tempfile.TemporaryDirectory() as tmp:
                sk = Path(tmp) / "firmware"
                sk.mkdir()
                shutil.copy(ino, sk / "firmware.ino")
                r = subprocess.run([cli, "compile", "--fqbn", b, str(sk)], capture_output=True, text=True)
            done += 1
            tag = "" if b == fq else " (same family)"
            if r.returncode == 0:
                size = next((l for l in r.stdout.splitlines() if "Sketch uses" in l), "")
                print(f"{d.name}: {pins.get('board')} ({b}){tag}: OK. {size}")
            else:
                bad += 1
                err = [l for l in (r.stderr + r.stdout).splitlines() if "error" in l.lower()][:6]
                print(f"{d.name}: {pins.get('board')} ({b}){tag}: FAILED\n    " + "\n    ".join(err or [r.stderr[-300:]]))
    print(f"{done} sketches compiled, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
