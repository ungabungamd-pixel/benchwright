"""Cut the demo video from a Lemonade screen capture (lemonade_capture.py): Benchwright designing inside Lemonade.

    python demo/video/lemonade_demo.py CAPTURE_DIR RUN_DIR OUT.mp4 [--n 0] [--fonts DIR] [--music]

    0-3 s    hook: the finished answer with its render, a punch-in and the headline
    typing   the request typed into Lemonade's chat, real time
    run      the design streaming in Lemonade's thinking panel, sped up to about 16 s, with a live timer
    answer   the reply: price, requirements, render, files
    end      logo, "runs inside Lemonade", the repo

Music comes from music.py (self-generated), with a whoosh into each cut.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
W, H, FPS = 1920, 1080, 30
YEL, WHITE, GREY, BG = (255, 194, 71), (245, 245, 245), (170, 170, 178), (17, 18, 22)


def font(fonts: Path, name: str, size: int):
    for cand in (fonts / name, fonts / "Inter-Regular.otf"):
        if cand.exists():
            return ImageFont.truetype(str(cand), size)
    return ImageFont.load_default()


class Capture:
    def __init__(self, d: Path, n: int):
        self.dir = d / "frames"
        self.frames = json.loads((d / "frames.json").read_text(encoding="utf-8"))
        self.marks = json.loads((d / "marks.json").read_text(encoding="utf-8"))
        self.ts = [f["t"] for f in self.frames]
        self.cache: dict[int, Image.Image] = {}
        m = {(x["name"], x.get("n")): x["t"] for x in self.marks}
        self.typing, self.sent = m[("typing", n)], m[("sent", n)]
        self.done, self.toured = m[("done", n)], m[("toured", n)]

    def at(self, t: float) -> Image.Image:
        import bisect
        i = max(0, bisect.bisect_right(self.ts, t) - 1)
        if i not in self.cache:
            if len(self.cache) > 64:
                self.cache.clear()
            im = Image.open(self.dir / f"f{self.frames[i]['i']:06d}.jpg").convert("RGB")
            self.cache[i] = im if im.size == (W, H) else im.resize((W, H), Image.LANCZOS)
        return self.cache[i]


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def pill(img: Image.Image, xy, text: str, f, fill=(0, 0, 0, 185), fg=WHITE, pad=(26, 14)) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    l, t_, r, b = d.textbbox((0, 0), text, font=f)
    x, y = xy
    d.rounded_rectangle((x, y, x + r - l + 2 * pad[0], y + b - t_ + 2 * pad[1]), radius=18, fill=fill)
    d.text((x + pad[0] - l, y + pad[1] - t_), text, font=f, fill=fg)


def caption(img: Image.Image, text: str, f, a: float) -> None:
    if a <= 0:
        return
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    l, t_, r, b = d.textbbox((0, 0), text, font=f)
    w = r - l + 64
    x, y = (W - w) // 2, H - 170
    d.rounded_rectangle((x, y, x + w, y + b - t_ + 40), radius=22, fill=(10, 10, 12, int(215 * a)))
    d.text((x + 32 - l, y + 20 - t_), text, font=f, fill=WHITE + (int(255 * a),))
    img.paste(layer, (0, 0), layer)


def punch(img: Image.Image, z: float, cx: float = .5, cy: float = .5) -> Image.Image:
    if z <= 1.001:
        return img
    w, h = W / z, H / z
    x0 = min(max(0, cx * W - w / 2), W - w)
    y0 = min(max(0, cy * H - h / 2), H - h)
    return img.crop((int(x0), int(y0), int(x0 + w), int(y0 + h))).resize((W, H), Image.LANCZOS)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("capture")
    ap.add_argument("run")
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=0, help="which request in the capture")
    ap.add_argument("--fonts", default=str(HERE / "fonts"))
    ap.add_argument("--headline", default="One sentence in. A whole drone out.")
    ap.add_argument("--run-seconds", type=float, default=16.0)
    a = ap.parse_args()
    cap = Capture(Path(a.capture), a.n)
    run = Path(a.run)
    fonts = Path(a.fonts)
    F_HEAD = font(fonts, "InterDisplay-Bold.otf", 92)
    F_SUB = font(fonts, "Inter-Medium.otf", 44)
    F_CAP = font(fonts, "Inter-Medium.otf", 40)
    F_PILL = font(fonts, "Inter-Medium.otf", 32)
    design = json.loads((run / "design.json").read_text(encoding="utf-8"))
    cost = design.get("cost_usd") or 0
    reqs = design.get("numbers", {}).get("requirements") or []
    met = sum(1 for r in reqs if r.get("ok"))
    request = next((m["request"] for m in cap.marks if m["name"] == "typing" and m.get("n") == a.n), "")
    logo = Image.open(REPO / "assets" / "logo" / "logo-512.png").convert("RGBA").resize((220, 220), Image.LANCZOS)

    run_real = cap.done - cap.sent
    tour_real = cap.toured - cap.done
    # timeline (seconds of output) -> segments
    HOOK, TYPE = 3.2, (cap.sent - cap.typing) + 0.6
    RUN, ANS, END = a.run_seconds, min(14.0, tour_real), 3.6
    t_type, t_run = HOOK, HOOK + TYPE
    t_ans, t_end = t_run + RUN, t_run + RUN + ANS
    total = t_end + END
    hits = [t_type, t_run, t_ans, t_end]
    hook_src = cap.done + tour_real * 0.62            # mid-tour: the render is on screen

    def frame(tau: float) -> Image.Image:
        if tau < t_type:                              # hook
            u = tau / HOOK
            img = punch(cap.at(hook_src), 1.0 + 0.10 * ease(u)).copy()
            dark = Image.new("RGBA", (W, H), (0, 0, 0, 120))
            img.paste(dark, (0, 0), dark)
            d = ImageDraw.Draw(img)
            a1 = ease(u * 4)
            y = 360 - 20 * (1 - a1)
            d.text((W / 2, y), a.headline, font=F_HEAD, fill=WHITE + (int(255 * a1),), anchor="mm")
            a2 = ease((u - .22) * 4)
            if a2 > 0:
                line = f"${cost:,.0f} build · {met} of {len(reqs)} requirements met · designed inside Lemonade"
                d.text((W / 2, y + 100), line, font=F_SUB, fill=YEL, anchor="mm")
            return img
        if tau < t_run:                               # typing, real time
            img = cap.at(cap.typing + (tau - t_type) - 0.3).copy()
            caption(img, "Pick Benchwright in Lemonade's model list. Type what you want built.", F_CAP,
                    ease((tau - t_type) * 3))
            return img
        if tau < t_ans:                               # the run, sped up
            u = (tau - t_run) / RUN
            t_cap = cap.sent + run_real * u
            img = cap.at(t_cap).copy()
            secs = run_real * u
            pill(img, (W - 520, 76), f"designing in Lemonade  {int(secs // 60)}:{int(secs % 60):02d}", F_PILL,
                 fill=(255, 194, 71, 235), fg=(20, 20, 20))
            pill(img, (W - 520, 140), f"{run_real / RUN:.0f}x speed", F_PILL)
            msgs = ["Qwen3.5-4B reads the request and plans the parts.",
                    "Every number comes from a cited engineering calculator.",
                    "CAD, circuit board, wiring, firmware: each one checked."]
            k = min(2, int(u * 3))
            caption(img, msgs[k], F_CAP, ease((u * 3 - k) * 4) * ease((1 - (u * 3 - k)) * 6 + .2))
            return img
        if tau < t_end:                               # the answer
            u = (tau - t_ans) / ANS
            img = cap.at(cap.done + tour_real * u * (tour_real / ANS) ** 0).copy()
            caption(img, "The finished build: price, every requirement, CAD, build book and files.", F_CAP,
                    ease((tau - t_ans) * 3) * ease((t_end - tau) * 3))
            return img
        u = (tau - t_end) / END                       # end card
        img = Image.new("RGB", (W, H), BG)
        a1 = ease(u * 4)
        L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        L.paste(logo, (W // 2 - 110, 250), logo)
        d = ImageDraw.Draw(L)
        d.text((W / 2, 560), "Benchwright", font=F_HEAD, fill=WHITE, anchor="mm")
        d.text((W / 2, 650), "Runs inside Lemonade. Describe it, get the whole build.", font=F_SUB, fill=GREY,
               anchor="mm")
        d.text((W / 2, 730), "github.com/ungabungamd-pixel/benchwright", font=F_SUB, fill=YEL, anchor="mm")
        L.putalpha(L.getchannel("A").point(lambda v: int(v * a1)))
        img.paste(L, (0, 0), L)
        return img

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "music.wav"
        subprocess.run([sys.executable, str(HERE / "music.py"), str(wav), f"{total:.2f}",
                        "--hits", ",".join(f"{h:.2f}" for h in hits)], check=True)
        n = int(total * FPS)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-i", str(wav),
                               "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                               "-c:a", "aac", "-b:a", "192k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                               "-shortest", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
        for i in range(n):
            ff.stdin.write(frame(i / FPS).tobytes())
        ff.stdin.close()
        ff.wait()
    print(f"wrote {a.out} ({total:.1f} s; run {run_real:.0f} s shown in {RUN:.0f} s)")


if __name__ == "__main__":
    main()
