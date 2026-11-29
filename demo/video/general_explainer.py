"""Explainer video for one general-path run: black ground, Inter type, one idea per scene, crossfades,
code-drawn 1920x1080 frames at 30 fps, piped to ffmpeg. Every number on screen comes from the run folder.

    python demo/video/general_explainer.py RUN_DIR OUT.mp4                 # the whole video
    python demo/video/general_explainer.py RUN_DIR OUT.png SEGMENT T       # one still, to check a frame

RUN_DIR is a run folder (design.json, events.jsonl, calculations.jsonl, manual/, renders/) with scene.pkl from
dumpscene_general.py. Environment:
    BW_FONTS    folder holding InterDisplay-SemiBold.otf, InterDisplay-Bold.otf, Inter-Regular.otf, Inter-Medium.otf
    BW_NOTE     the grey line under the request (how the answers were made: model, machine)
    BW_SPREAD   the examples folder, for the closing montage of every general-*/ project (optional)
"""
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchwright.design import record as REC  # noqa: E402
import scene3d  # noqa: E402

RUN, OUT = Path(sys.argv[1]), Path(sys.argv[2])
W, H, FPS = 1920, 1080, 30
WHITE, GREY, DIM = (245, 245, 247), (134, 134, 139), (72, 72, 76)
YEL, GRN, RED = (255, 214, 10), (48, 209, 88), (255, 69, 58)
FD = Path(os.environ.get("BW_FONTS", Path(__file__).parent / "fonts"))
import matplotlib  # noqa: E402
MONO = str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSansMono.ttf")
HEAD, BOLD, BODY, MED = "InterDisplay-SemiBold.otf", "InterDisplay-Bold.otf", "Inter-Regular.otf", "Inter-Medium.otf"
_fc = {}


def F(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(name if os.path.isabs(name) else str(FD / name), size)
    return _fc[k]


def clamp(x, a=0., b=1.): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def inout(x): x = clamp(x); return x * x * (3 - 2 * x)


def fade(t, a, b=0, c=None, d=None, k=0.6):
    v = ease((t - a) / k) if t >= a else 0
    if c is not None and t >= c:
        v *= 1 - ease((t - c) / (d or k))
    return v


class Layer:
    def __init__(self):
        self.im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, font, col=WHITE, a=1.0, anchor="mm", rise=0, spacing=8, align="center"):
        if a <= 0.003:
            return
        x, y = xy
        self.d.text((x, y + (1 - a) * rise), s, font=font, fill=col + (int(255 * a),), anchor=anchor,
                    spacing=spacing, align=align)

    def rrect(self, box, r, fill=None, outline=None, a=1.0, width=2):
        if a <= 0.003:
            return
        f = fill[:3] + (int(a * (fill[3] if len(fill) > 3 else 255)),) if fill else None
        o = outline[:3] + (int(255 * a),) if outline else None
        self.d.rounded_rectangle(box, r, fill=f, outline=o, width=width)


def black(): return Image.new("RGB", (W, H), (0, 0, 0))


def comp(base, layer):
    b = base.convert("RGBA")
    b.alpha_composite(layer.im)
    return b.convert("RGB")


def check(L, cx, cy, r, col, a):
    if a <= 0.003:
        return
    L.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (int(255 * a),))
    w = max(2, int(r * 0.28))
    L.d.line([(cx - r * .45, cy + r * .02), (cx - r * .12, cy + r * .35), (cx + r * .48, cy - r * .32)],
             fill=(0, 0, 0, int(255 * a)), width=w, joint="curve")


def ring(L, cx, cy, r, col, a):
    if a > 0.003:
        L.d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col + (int(255 * a),), width=2)


def wrap(s, font, width):
    out, line = [], ""
    for w in s.split(" "):
        tl = (line + " " + w).strip()
        if font.getlength(tl) > width and line:
            out.append(line)
            line = w
        else:
            line = tl
    return out + [line]


def fit(s, font, width):
    """s cut to a word boundary with an ellipsis so it fits width pixels."""
    if font.getlength(s) <= width:
        return s
    while s and font.getlength(s + "…") > width:
        s = s[:-1]
    return s.rstrip(" ,:-(") + "…"


def short_part(s):
    """A bought part's name up to its first qualifier: 'Raspberry Pi Camera Module 3 (standard, ...)' -> its head."""
    import re
    head = re.split(r"\s[(\[]|:\s|\s-\s|,\s", s, maxsplit=1)[0].strip()
    return head if len(head) >= 8 else s


def caption(L, s, a):
    """Bottom caption: Inter Medium 31, wrapped at 1500 px, black rounded box at alpha 225."""
    if a <= 0.003 or not s:
        return
    f = F(MED, 31)
    lines = wrap(s, f, 1500)
    h = 46 * len(lines) + 28
    w = max(f.getlength(x) for x in lines) + 64
    L.rrect((W / 2 - w / 2, H - 70 - h, W / 2 + w / 2, H - 70), 18, fill=(0, 0, 0, 225), a=a)
    for i, ln in enumerate(lines):
        L.text((W / 2, H - 70 - h + 14 + 23 + i * 46), ln, f, WHITE, a)


# ---------------------------------------------------------------- data, all from the run
D = json.loads((RUN / "design.json").read_text(encoding="utf-8"))
N = D["numbers"]
REQS = N.get("requirements", [])
EV = [json.loads(x) for x in (RUN / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
REQUEST = next(e["request"] for e in EV if e["kind"] == "run")
ANSI = re.compile(r"\033\[([0-9;]*)m")
TL = REC.timeline(RUN)
T_END = max([t for t, _ in TL] + [1.0])
CALC_T = sorted(e["t"] for e in EV if e["kind"] == "calc")
STAGE_EV = [(e["t"], e.get("title") or e.get("name")) for e in EV if e["kind"] == "stage"]
STAGES = list(dict.fromkeys(t for _, t in STAGE_EV))
MODEL_EV = [e for e in EV if e["kind"] == "model"]
MODEL = next((str(e.get("model")).replace("replay of ", "").replace("-GGUF", "") for e in MODEL_EV if e.get("model")),
             "no model")
REPLAY = any(str(e.get("model", "")).startswith("replay of") for e in MODEL_EV)
TOOLS = [e for e in EV if e["kind"] == "tool_call"]
GATED = [e["msg"] for e in EV if e["kind"] == "note" and re.search(r"\b(?:model|planner)\b", e["msg"])
         and "(same words)" not in e["msg"]]       # an answer the rules agreed with is not a correction
BD = next((e for e in EV if e["kind"] == "breakdown"), {"items": [], "sources": []})
NOTE = os.environ.get("BW_NOTE", f"{MODEL}, served by Lemonade" + (": its recorded answers, replayed" if REPLAY else ""))
COST = D.get("cost_usd", 0.0)
N_OK = sum(1 for r in REQS if r.get("ok"))
N_GAP = sum(1 for r in REQS if not r.get("ok") and "gap" in r)


def src_title(u):
    m = re.search(r"wikipedia\.org/wiki/([^#?]+)", u)
    return (m.group(1).replace("_", " ") + " (Wikipedia)") if m else re.sub(r"^https?://(www\.)?", "", u).split("/")[0]


# ---------------------------------------------------------------- 3D
SC = scene3d.Scene(str(RUN / "scene.pkl"), W, H)
SC_S = None
GLOW = None


def glow():
    global GLOW
    if GLOW is None:
        y, x = np.mgrid[0:H, 0:W]
        r = np.sqrt(((x - W * .5) / (W * .55)) ** 2 + ((y - H * .52) / (H * .62)) ** 2)
        g = (np.clip(1 - r, 0, 1) ** 1.6 * 30).astype(np.uint8)
        GLOW = Image.fromarray(np.dstack([g, g, (g * 1.12).clip(0, 255).astype(np.uint8)]), "RGB")
    return GLOW


def render3d(progress, az, el, dist, look_dz=0., size=None):
    global SC_S
    s = SC
    if size:
        if SC_S is None:
            SC_S = scene3d.Scene(str(RUN / "scene.pkl"), *size)
        s = SC_S
    s.build(progress)
    s.pose(az, el, dist, look_dz)
    return s.snap()


MAXSTEP = max(SC.steps) if SC.steps else 1

# ---------------------------------------------------------------- segments
SEG = []
XF = 0.7


def seg(dur):
    def deco(fn):
        SEG.append((fn.__name__, dur, fn))
        return fn
    return deco


@seg(4.0)
def intro(t):
    L = Layer()
    L.text((W / 2, H / 2), "Say what you want built.", F(HEAD, 96), WHITE, fade(t, .3, 0, 3.1, .8, k=1.0), rise=18)
    return comp(black(), L)


PROMPT = "“" + REQUEST[0].upper() + REQUEST[1:] + ".”"


@seg(6.5)
def prompt(t):
    L = Layer()
    f = F(MED, 62)
    n = int(len(PROMPT) * clamp((t - .4) / 2.4))
    lines = wrap(PROMPT, f, 1500)
    y0 = H / 2 - 70 - (len(lines) - 1) * 40
    k = 0
    for i, ln in enumerate(lines):
        part = PROMPT[:n][k:k + len(ln)]
        k += len(ln) + 1
        L.text((W / 2 - f.getlength(ln) / 2, y0 + i * 82), part, f, WHITE, 1, anchor="lm")
    yb = y0 + len(lines) * 82 + 70
    L.text((W / 2, yb), "One sentence. Nothing else.", F(MED, 40), YEL, fade(t, 3.2, 0, k=.8), rise=14)
    L.text((W / 2, yb + 56), NOTE, F(BODY, 32), GREY, fade(t, 3.8, 0, k=.8), rise=14)
    return comp(black(), L)


@seg(9.0)
def translate(t):
    L = Layer()
    L.text((W / 2, 120), "The model has one job.", F(HEAD, 76), WHITE, fade(t, .2, 0, 8.3, .7, k=.8), rise=16)
    L.text((W / 2, 196), "Turn the sentence into tool calls. Every value is checked for its unit and range first.",
           F(BODY, 32), GREY, fade(t, .7, 0, 8.3, .7, k=.8), rise=10)
    shown = [e for e in TOOLS if e.get("args")][:4]
    for i, e in enumerate(shown):
        x0 = 150 + (i % 2) * 820
        y0 = 290 + (i // 2) * 300
        a = fade(t, 1.2 + i * .5, 0, 8.3, .7, k=.6)
        L.rrect((x0, y0, x0 + 790, y0 + 270), 22, fill=(22, 22, 25, 255), a=a)
        L.text((x0 + 36, y0 + 44), e["tool"] + "(", F(MONO, 30), WHITE, a, anchor="lm")
        for j, (k_, v) in enumerate(list(e["args"].items())[:4]):
            val = v["value"]
            val = ", ".join(val) if isinstance(val, list) else f"{val:g}"
            y = y0 + 96 + j * 42
            L.text((x0 + 70, y), f"{k_} = {val}", F(MONO, 26), (200, 200, 205), a, anchor="lm")
            tag = "from your words" if v["source"] == "request" else "model's estimate"
            L.text((x0 + 760, y), tag, F(MED, 24), GRN if v["source"] == "request" else YEL, a, anchor="rm")
    if GATED:
        L.text((W / 2, 900), f"{len(GATED)} of the model's answers corrected or dropped by the gates",
               F(MED, 36), WHITE, fade(t, 3.6, 0, 8.3, .7), rise=10)
    caption(L, "Small local models read requests well and do arithmetic badly, so the numbers are left to the tools.",
            fade(t, 1.0, 0, 8.3, .7))
    return comp(black(), L)


@seg(7.5)
def breakdown(t):
    L = Layer()
    items = BD.get("items", [])[:10]
    L.text((W / 2, 120), f"Broken into {len(BD.get('items', []))} sub-assemblies.", F(HEAD, 72), WHITE,
           fade(t, .2, 0, 6.8, .7, k=.8), rise=16)
    srcs = ", ".join(src_title(u) for u in BD.get("sources", [])[:2])
    L.text((W / 2, 196), "Each one checked against " + (srcs or "the archetype notes"), F(BODY, 32), GREY,
           fade(t, .7, 0, 6.8, .7, k=.8), rise=10)
    for i, it in enumerate(items):
        y = 290 + i * min(74, 620 / max(1, len(items) - 1))
        a = fade(t, 1.1 + i * .25, 0, 6.8, .7, k=.5)
        named = it.get("source") == "named in source"
        (check if named else ring)(L, 470, y, 20, GRN if named else DIM, a)
        L.text((516, y), it["name"].replace("_", " "), F(MED, 40), WHITE, a, anchor="lm", rise=10)
        L.text((1450, y), it["block"].replace("_", " "), F(BODY, 30), GREY, a, anchor="rm", rise=10)
    return comp(black(), L)


ENG_DUR = 13.0


@seg(ENG_DUR)
def engine(t):
    rt = T_END * clamp((t - .6) / (ENG_DUR - 2.2))
    prog = MAXSTEP * clamp(rt / T_END) ** 0.8
    im = render3d(prog, 25 + t * 5.5, 27, 3.6, -0.05, size=(1100, 1080))
    base = black()
    base.paste(ImageChops.lighter(glow().crop((410, 0, 1510, 1080)), im), (820, 0))
    L = Layer()
    x0 = 96
    L.text((x0, 92), (f"{MODEL.upper()}  ·  LEMONADE" + ("  ·  RECORDED ANSWERS REPLAYED" if REPLAY else "")),
           F(MED, 22), GREY, fade(t, 0, 0, k=.6), anchor="lm")
    L.text((x0, 140), f"{len(STAGES)} stages. Every number from a calculator.", F(HEAD, 46), WHITE, fade(t, .1, 0, k=.6),
           anchor="lm")
    cur = None
    for st, title in STAGE_EV:
        if st <= rt:
            cur = title
    done_upto = STAGES.index(cur) if cur in STAGES else -1
    for i, name in enumerate(STAGES):
        y = 214 + i * 46
        a = fade(t, .25 + i * .05, 0, k=.5)
        if i < done_upto or (rt >= T_END * .999):
            check(L, x0 + 12, y, 12, GRN, a)
            col = (200, 200, 205)
        elif i == done_upto:
            p = .55 + .45 * math.sin(t * 7)
            L.d.ellipse((x0, y - 12, x0 + 24, y + 12), fill=YEL + (int(255 * a * p),))
            col = WHITE
        else:
            L.d.ellipse((x0 + 1, y - 11, x0 + 23, y + 11), outline=DIM + (int(255 * a),), width=2)
            col = DIM
        L.text((x0 + 44, y), name, F(MED if i == done_upto else BODY, 28), col, a, anchor="lm")
    lines = [x for tt, x in TL if tt <= rt and ANSI.sub("", x).strip()]
    lf = F(MONO, 19)
    for j, x in enumerate(lines[-9:]):
        y = 778 + j * 27
        a = (0.25 + 0.75 * (j + 1) / 9) * fade(t, .6, 0)
        L.d.text((x0, y), ANSI.sub("", x).replace("replay of ", "").replace("        ", "  ")[:82], font=lf, fill=(200, 200, 205, int(255 * a)),
                 anchor="lm")
    n = sum(1 for c in CALC_T if c <= rt)
    L.text((W - 90, 96), f"{n:,}", F(BOLD, 84), WHITE, fade(t, .6, 0), anchor="rm")
    L.text((W - 90, 152), "engineering calculations", F(BODY, 26), GREY, fade(t, .6, 0), anchor="rm")
    nm = sum(1 for e in MODEL_EV if e["t"] <= rt)
    pa = fade(t, .8, 0)
    pill = f"Lemonade  ·  {MODEL}  ·  {nm} model call" + ("" if nm == 1 else "s")
    pw = F(MED, 25).getlength(pill) + 90
    L.rrect((W - 70 - pw, H - 96, W - 70, H - 40), 28, fill=(28, 28, 30, 235), a=pa)
    L.d.ellipse((W - 46 - pw, H - 78, W - 26 - pw, H - 58), fill=GRN + (int(255 * pa),))
    L.text((W - 12 - pw, H - 68), pill, F(MED, 25), WHITE, pa, anchor="lm")
    return comp(base, L)


REV_DUR = 7.0


@seg(REV_DUR)
def reveal(t):
    u = inout(t / REV_DUR)
    im = render3d(MAXSTEP + 1, 25 + ENG_DUR * 5.5 + t * 9, 26 - 10 * u, 5.4 - 0.8 * u, -0.22)
    L = Layer()
    L.text((W / 2, 120), "Designed. Checked. Ready for your review.", F(HEAD, 70), WHITE, fade(t, 1.0, 0, 5.2, .8, k=1.0), rise=16)
    L.text((W / 2, H - 110), f"${COST:,.2f} of parts, every price with its page.", F(MED, 44), GREY,
           fade(t, 3.0, 0, 6.2, .7, k=.9), rise=14)
    return comp(ImageChops.lighter(glow(), im), L)


def _req_row(r):
    m = r.get("measured")
    left = ("“" + r["words"] + "”") if r["id"].startswith("REQ-") and r.get("words") else r["label"]
    if r["id"] == "REQ-BUDGET" and isinstance(m, (int, float)):
        val = f"${m:,.2f}" + (f", ${r['gap']:,.2f} over: the cheapest that meets the spec" if "gap" in r and not r.get("ok") else "")
    else:
        val = (f"{m:,.4g} {r.get('unit', '')}".strip() if isinstance(m, (int, float)) else short_part(str(m or "")))
    return left.replace("_", " "), val, ("warn" if "gap" in r and not r.get("ok") else r.get("ok"))


@seg(8.0)
def requirements(t):
    L = Layer()
    rows = [_req_row(r) for r in REQS][:7]
    L.text((W / 2, 140), "Every requirement is a rule it must pass.", F(HEAD, 72), WHITE, fade(t, .3, 0, 7.3, .7, k=.8),
           rise=16)
    L.text((W / 2, 214), (f"{N_OK} met, {N_GAP} shown with its gap, each traced to the part or calculation behind it" if N_GAP else f"{N_OK} of {len(REQS)} met, each traced to the part or calculation that meets it"),
           F(BODY, 32), GREY, fade(t, .8, 0, 7.3, .7, k=.8), rise=10)
    for i, (q, v, ok) in enumerate(rows):
        y = 320 + i * 92
        a = fade(t, 1.2 + i * .35, 0, 7.3, .7, k=.6)
        L.text((200, y), fit(q, F(MED, 40), 800), F(MED, 40), WHITE, a, anchor="lm", rise=12)
        col = YEL if ok == "warn" else GRN if ok else RED
        (check if ok else ring)(L, 1040, y, 20, col, a)
        L.text((1084, y), fit(v, F(BODY, 32), 1720 - 1084), F(BODY, 32), col, a, anchor="lm", rise=12)
    return comp(black(), L)


CHECK_LABELS = [("REV-BED", "every part fits a 220 x 220 x 250 mm print bed"),
                ("REV-WALL", "walls 3 print lines thick, measured by ray casting"),
                ("REV-SOLID", "every part one valid solid"),
                ("REV-INT", "no two parts overlap"),
                ("REV-FIT", "boards clear the walls and the lid"),
                ("REV-HOLES", "mounting holes land on standoffs"),
                ("REV-SHAFT", "the hub fits the motor shaft"),
                ("STRUCT", "frames sized by beam bending at the load")]


@seg(7.0)
def checks(t):
    L = Layer()
    cs = D.get("checks", [])
    rows = []
    for pre, label in CHECK_LABELS:
        mine = [c for c in cs if c["id"].startswith(pre)]
        if mine:
            rows.append((label, all(c["ok"] for c in mine), len(mine)))
    L.text((W / 2, 140), "Then the CAD is checked.", F(HEAD, 72), WHITE, fade(t, .3, 0, 6.3, .7, k=.8), rise=16)
    L.text((W / 2, 214), "Hard geometry checks decide. The vision model's score is only advice.", F(BODY, 32), GREY,
           fade(t, .8, 0, 6.3, .7, k=.8), rise=10)
    for i, (label, ok, n) in enumerate(rows):
        y = 320 + i * 84
        a = fade(t, 1.1 + i * .3, 0, 6.3, .7, k=.5)
        (check if ok else ring)(L, 380, y, 20, GRN if ok else RED, a)
        L.text((424, y), label, F(MED, 38), WHITE, a, anchor="lm", rise=10)
        L.text((1560, y), f"{n} check" + ("" if n == 1 else "s"), F(BODY, 28), GREY, a, anchor="rm", rise=10)
    return comp(black(), L)


STEPS = sorted((RUN / "manual").glob("step_*.png"))
_st = {}


def step_img(i, w):
    k = (i, w)
    if k not in _st:
        im = Image.open(STEPS[i]).convert("RGB")
        _st[k] = im.resize((w, int(w * im.height / im.width)), Image.LANCZOS)
    return _st[k]


BK_DUR = 8.0


@seg(BK_DUR)
def book(t):
    base = black()
    L = Layer()
    L.text((W / 2, 96), "A step-by-step build book.", F(HEAD, 64), WHITE, fade(t, .2, 0, 7.3, .6, k=.7), rise=14)
    L.text((W / 2, 160), "New parts in colour, built parts in grey, what you need on every page.", F(BODY, 34), GREY,
           fade(t, .6, 0, 7.3, .6, k=.7), rise=14)
    if STEPS:
        pos = clamp((t - .8) / (BK_DUR - 1.6)) * (len(STEPS) - 1)
        for j in sorted(range(len(STEPS)), key=lambda j: -abs(j - pos)):
            d = j - pos
            if abs(d) > 2.2:
                continue
            s = 1 - min(1, abs(d)) * .32 - max(0, abs(d) - 1) * .12
            im = step_img(j, int(900 * s))
            dim = 1 - min(1, abs(d)) * .6
            if dim < .99:
                im = im.point(lambda v: int(v * dim))
            a = fade(t, .4, 0, 7.3, .6, k=.8)
            if a < 1:
                im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, a)
            base.paste(im, (int(W / 2 + d * 600 - im.width / 2), int(620 - im.height / 2)))
    return comp(base, L)


SPREAD = []
if os.environ.get("BW_SPREAD"):
    for p in sorted(Path(os.environ["BW_SPREAD"]).glob("general-*")):
        try:
            dj = json.loads((p / "01_writeup" / "design.json").read_text(encoding="utf-8"))
            rq = dj["numbers"].get("requirements", [])
            SPREAD.append((dj["spec"]["title"], dj["cost_usd"], sum(1 for r in rq if r["ok"]), len(rq),
                           p / "04_3d" / "renders" / "assembly_iso.png"))
        except (OSError, KeyError, ValueError):
            pass


@seg(10.0 if SPREAD else 0.01)
def spread(t):
    base = black()
    L = Layer()
    L.text((W / 2, 96), "Not just this one.", F(HEAD, 70), WHITE, fade(t, .2, 0, 9.3, .7, k=.8), rise=14)
    L.text((W / 2, 166), "Six unlike requests, one pipeline, every stated requirement met.", F(BODY, 34), GREY,
           fade(t, .6, 0, 9.3, .7, k=.8), rise=10)
    for i, (title, cost, ok, n, img) in enumerate(SPREAD[:6]):
        cx, cy = W / 2 + ((i % 3) - 1) * 600, 420 + (i // 3) * 380
        a = fade(t, 1.0 + i * .35, 0, 9.3, .7, k=.6)
        if img.exists() and a > 0.01:
            im = Image.open(img).convert("RGB")
            im.thumbnail((520, 300), Image.LANCZOS)
            im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, a)
            base.paste(im, (int(cx - im.width / 2), int(cy - 150)))
        L.text((cx, cy + 170), title[:1].upper() + title[1:], F(MED, 34), WHITE, a, rise=10)
        L.text((cx, cy + 212), f"${cost:,.2f}  ·  {ok} of {n} requirements", F(BODY, 26), GREY, a, rise=10)
    return comp(base, L)


@seg(6.5)
def end(t):
    L = Layer()
    L.text((W / 2, H / 2 - 40), "Benchwright", F(BOLD, 150), WHITE, fade(t, .4, 0, 5.7, .8, k=1.2), rise=20)
    L.d.rectangle((W / 2 - 60, H / 2 + 62, W / 2 + 60, H / 2 + 66), fill=YEL + (int(255 * fade(t, 1.0, 0, 5.7, .8)),))
    L.text((W / 2, H / 2 + 130), "Describe a hardware project in one sentence. Get the whole build.", F(MED, 44), WHITE,
           fade(t, 1.3, 0, 5.7, .8, k=.9), rise=14)
    L.text((W / 2, H / 2 + 200), "Open source. Runs on your machine. Built on Lemonade.", F(BODY, 36), GREY,
           fade(t, 1.9, 0, 5.7, .8, k=.9), rise=14)
    return comp(black(), L)


def main():
    segs = [s for s in SEG if s[1] > 0.1]
    starts, t0 = [], 0.0
    for i, (n, d, f) in enumerate(segs):
        starts.append(t0)
        t0 += d - (XF if i < len(segs) - 1 else 0)
    nfr = int(t0 * FPS)
    print("total", round(t0, 1), "s", nfr, "frames", flush=True)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt",
                           "yuv420p", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
    tt = time.time()
    for fr in range(nfr):
        T = fr / FPS
        act = [(i, T - s) for i, s in enumerate(starts) if s <= T < s + segs[i][1]]
        if len(act) == 1:
            img = segs[act[0][0]][2](act[0][1])
        else:
            (i, a), (j, b) = act[0], act[-1]
            img = Image.blend(segs[i][2](a), segs[j][2](b), inout(b / XF))
        ff.stdin.write(img.tobytes())
        if fr % 300 == 0:
            print(fr, round(T, 1), round(time.time() - tt), flush=True)
    ff.stdin.close()
    ff.wait()
    print("done", OUT, round(time.time() - tt), "s", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 4:
        name, t = sys.argv[3], float(sys.argv[4])
        dict((n, fn) for n, d, fn in SEG)[name](t).save(OUT)
    else:
        main()
