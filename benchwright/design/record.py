"""`benchwright record RUN_DIR -o demo.mp4`: turn a recorded run into a short demo video, no screen capture needed.

The video is the run's live view as it happened (each line at the time it appeared, model calls taking the seconds
they really took), sped up, then the renders, then pages of the build book, then the result. It needs ffmpeg on
PATH and Pillow (installed with matplotlib). The text and the timing come from events.jsonl alone, so the video
shows exactly what the run printed.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from pathlib import Path

from .console import Live

W, H = 1280, 720
BG = (18, 20, 24)
FG = (214, 218, 224)
COLORS = {"2": (120, 126, 138), "31": (240, 96, 96), "32": (110, 210, 130), "33": (235, 190, 90),
          "36": (110, 190, 230), "38;5;208": (255, 140, 40)}
ANSI = re.compile(r"\033\[([0-9;]*)m")


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    names = (["DejaVuSansMono-Bold.ttf", "consolab.ttf", "Menlo.ttc"] if bold else
             ["DejaVuSansMono.ttf", "consola.ttf", "Menlo.ttc"])
    for n in names + ["/usr/share/fonts/truetype/dejavu/" + names[0]]:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _segments(line: str):
    """[(text, color, bold)] from a line with the console's ANSI codes."""
    out, color, bold, pos = [], FG, False, 0
    for m in ANSI.finditer(line):
        if m.start() > pos:
            out.append((line[pos:m.start()], color, bold))
        code = m.group(1)
        if code in ("0", ""):
            color, bold = FG, False
        elif code == "1":
            bold = True
        elif code in COLORS:
            color = COLORS[code]
        pos = m.end()
    if pos < len(line):
        out.append((line[pos:], color, bold))
    return out


def timeline(run_dir: Path) -> list[tuple[float, str]]:
    """(seconds into the run, printed line). Model calls advance the clock by the seconds they took."""
    events = [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    lines: list[tuple[float, str]] = []
    clock = {"t": 0.0}

    class Sink:
        buf = ""

        def write(self, s):
            self.buf += s
            while "\n" in self.buf:
                part, self.buf = self.buf.split("\n", 1)
                lines.append((clock["t"], part))

        def flush(self):
            pass

    live = Live(out=Sink(), color=True)
    offset = 0.0
    for ev in events:
        if ev.get("kind") == "model":
            offset += float(ev.get("seconds") or 0)
        clock["t"] = float(ev.get("t", 0)) + offset
        live({**ev, "t": clock["t"]})
    return lines


class Encoder:
    def __init__(self, path: Path, fps: int):
        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg is not on PATH (Windows: winget install ffmpeg)")
        self.fps = fps
        self.p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-tune", "stillimage",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)

    def add(self, img, seconds: float = 0.0, frames: int | None = None):
        b = img.convert("RGB").tobytes()
        for _ in range(frames if frames is not None else max(1, round(seconds * self.fps))):
            self.p.stdin.write(b)

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        if self.p.returncode:
            raise RuntimeError(f"ffmpeg failed ({self.p.returncode})")


def _card(title: str, lines: list[str]):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((80, 230), title, font=_font(52, True), fill=COLORS["38;5;208"])
    y = 320
    for l in lines:
        d.text((80, y), l, font=_font(24), fill=FG)
        y += 40
    return im


def _picture(path: Path, caption: str, path2: Path | None = None):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), (245, 245, 242))
    paths = [p for p in (path, path2) if p]
    slot_w = W // len(paths)
    for i, p in enumerate(paths):
        src = Image.open(p).convert("RGBA")
        bg = Image.new("RGBA", src.size, (245, 245, 242, 255))
        src = Image.alpha_composite(bg, src).convert("RGB")
        src.thumbnail((slot_w - 40, H - 110))
        im.paste(src, (i * slot_w + (slot_w - src.width) // 2, 20 + (H - 110 - src.height) // 2))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H - 70, W, H], fill=BG)
    d.text((40, H - 52), caption, font=_font(24), fill=FG)
    return im


def record(run_dir: Path, out: Path, speed: float = 2.0, fps: int = 15, title: str = "", model_note: str = "") -> Path:
    from PIL import Image, ImageDraw
    run_dir = Path(run_dir)
    design = json.loads((run_dir / "design.json").read_text(encoding="utf-8"))
    request = design["spec"].get("request", "")
    lines = timeline(run_dir)
    enc = Encoder(Path(out), fps)

    general = "needs" in design.get("spec", {})       # the general path (any project that is not a drone or a car)
    enc.add(_card(title or "Benchwright on Lemonade", [f'"{request}"', model_note,
                                                       "one sentence -> sub-assemblies, parts, CAD, wiring, firmware, "
                                                       "build book" if general else
                                                       "one prompt -> parts, CAD, power board, harness, build book"]),
            3.5)

    f_txt, f_bold = _font(15), _font(15, True)
    lh, top, rows = 19, 56, (H - 56 - 10) // 19
    end_t = lines[-1][0] if lines else 0
    n_frames = int(end_t / speed * fps) + fps * 3
    shown = 0
    for fr in range(n_frames):
        t = fr / fps * speed
        while shown < len(lines) and lines[shown][0] <= t:
            shown += 1
        im = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, 40], fill=(32, 35, 42))
        d.text((16, 11), f'$ benchwright design "{request}"'[:118], font=f_txt, fill=FG)
        clock = f"run {min(t, end_t):5.1f} s   x{speed:g}"
        d.text((W - 16 - f_txt.getlength(clock), 11), clock, font=f_txt, fill=COLORS["2"])
        y = top
        for _, line in lines[max(0, shown - rows):shown]:
            x = 12
            for text, color, bold in _segments(line):
                text = text.replace("\t", " ")
                f = f_bold if bold else f_txt
                d.text((x, y), text, font=f, fill=color)
                x += f.getlength(text)
                if x > W:
                    break
            y += lh
        enc.add(im, frames=1)

    f = design.get("files", {})
    for key, cap in (("render_iso", "assembled, from the CAD"), ("render_exploded", "exploded"),
                     ("render_top", "top"), ("board_png", "power board (KiCad file in the output)")):
        if f.get(key) and Path(f[key]).exists():
            enc.add(_picture(Path(f[key]), cap), 2.2)
    pages = sorted((run_dir / "manual").glob("page_*.png"))
    if general and not pages:                         # the general build book's step pictures
        steps = sorted((run_dir / "manual").glob("step_*.png"))
        for i in range(0, min(len(steps), 8), 2):
            enc.add(_picture(steps[i], f"build book, steps", steps[i + 1] if i + 1 < len(steps) else None), 1.8)
    for i in range(0, min(len(pages), 12), 2):
        enc.add(_picture(pages[i], f"build book, pages {i + 1}-{i + 2} of {len(pages)}",
                         pages[i + 1] if i + 1 < len(pages) else None), 1.8)

    sc = design.get("scores", {})
    fails = [c["id"] for c in design.get("checks", []) if not c.get("ok") and c.get("severity") == "error"]
    warns = [c["id"] for c in design.get("checks", []) if not c.get("ok") and c.get("severity") != "error"]
    calcs = sum(1 for l in (run_dir / "calculations.jsonl").read_text(encoding="utf-8").splitlines()
                if '"kind": "calc"' in l)
    if general:
        reqs = design.get("numbers", {}).get("requirements", [])
        gap = next((r for r in reqs if "gap" in r), None)
        files = [n for n, ok in (("STEP and STL for every printed part", any(run_dir.glob("cad/*.step"))),
                                 ("wiring sheet", (run_dir / "wiring.md").exists()),
                                 ("firmware", any(run_dir.glob("firmware/*"))),
                                 ("build book", (run_dir / "manual" / "build_book.pdf").exists())) if ok]
        enc.add(_card("The build", [
            f"${design.get('cost_usd', 0):.2f} bill of materials, each part with the page its price came from"
            + (f" (${gap['gap']:.2f} above the ask: the cheapest design that meets the spec)" if gap else ""),
            f"{sum(r['ok'] for r in reqs)} of {len(reqs)} requirements met"
            + (", the budget shown as a gap" if gap else ""),
            f"{calcs} engineering calculations, each cited in calculations.md",
            (f"failing: {', '.join(fails)}" if fails else
             f"no check fails; warnings: {', '.join(warns)}" if warns else "all checks pass"),
            ", ".join(files)]), 4.0)
        enc.close()
        return Path(out)
    enc.add(_card(f"{design.get('variant')} variant chosen", [
        f"${design.get('cost_usd', 0):.0f} bill of materials, {design.get('mass_g', 0):.0f} g, "
        f"{sc.get('flight_min', 0):.1f} min flight, T/W {sc.get('tw', 0):.1f}",
        f"{calcs} engineering calculations, each cited in calculations.md",
        (f"failing: {', '.join(fails)}" if fails else
         f"no check fails; warnings: {', '.join(warns)}" if warns else "all checks pass"),
        f"{len(pages)}-page build book, STLs, STEP, KiCad board, ArduPilot params"]), 4.0)
    enc.close()
    return Path(out)
