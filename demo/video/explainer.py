"""The long explainer (about four minutes): what Benchwright is, how to install it, one general-path design end to end,
how it uses the models, what one run gives you, and how to change it. Six chapters with captions, in the Benchwright
video style. It reuses the scenes of general_explainer.py and adds the rest; every number on screen is read from the
run folder or the repo.

    python demo/video/explainer.py RUN_DIR OUT.mp4              # the whole video
    python demo/video/explainer.py RUN_DIR OUT.png SEGMENT T    # one still

RUN_DIR is a live general-path run (design.json, events.jsonl, calculations.jsonl, evidence/, the package folder) with
scene.pkl from dumpscene_general.py and the report's first pages as rep/p-1.png, rep/p-2.png. Environment as for
general_explainer.py (BW_FONTS, BW_NOTE, BW_SPREAD).
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RUN_A, OUT_A = sys.argv[1], sys.argv[2]
EXTRA = sys.argv[3:]
sys.argv = [sys.argv[0], RUN_A, OUT_A]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import general_explainer as G  # noqa: E402
from general_explainer import (Layer, F, W, H, FPS, WHITE, GREY, DIM, YEL, GRN, RED, HEAD, BOLD, BODY, MED, MONO,  # noqa: E402
                               fade, ease, inout, clamp, check, black, comp, wrap, fit, short_part)
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
RUN = Path(RUN_A)
D, N, REQS, EV = G.D, G.N, G.REQS, G.EV
REQUEST = G.REQUEST
MODEL = G.MODEL
PKG = next((p for p in sorted(RUN.glob("benchwright_*")) if p.is_dir()), RUN)


def cross(L, cx, cy, r, col, a):
    if a <= 0.003:
        return
    L.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (int(255 * a),)); w = max(2, int(r * 0.26)); q = r * .38
    L.d.line([(cx - q, cy - q), (cx + q, cy + q)], fill=(0, 0, 0, int(255 * a)), width=w)
    L.d.line([(cx - q, cy + q), (cx + q, cy - q)], fill=(0, 0, 0, int(255 * a)), width=w)


CAPF = F(MED, 31)


def caption(img, t, caps):
    L = Layer()
    for (a, b, s) in caps:
        if a - .3 <= t <= b + .3:
            al = fade(t, a, 0, b - .3, .3, k=.3)
            lines = wrap(s, CAPF, 1500)
            lh = 42; h = len(lines) * lh + 26
            wmax = max(CAPF.getlength(x) for x in lines)
            y1 = H - 34; y0 = y1 - h
            L.rrect((W / 2 - wmax / 2 - 26, y0, W / 2 + wmax / 2 + 26, y1), 14, fill=(0, 0, 0, 225), a=al)
            for i, x in enumerate(lines):
                L.text((W / 2, y0 + 13 + lh / 2 + i * lh), x, CAPF, WHITE, al)
    return comp(img, L)


SEGS = []


def seg(dur, caps=()):
    def deco(fn):
        SEGS.append((fn.__name__, dur, (lambda t, fn=fn: caption(fn(t), t, caps))))
        return fn
    return deco


def reuse(name, caps=(), dur=None):
    fn = dict((n, f) for n, d, f in G.SEG)[name]
    d = dur or dict((n, d) for n, d, f in G.SEG)[name]
    SEGS.append((name, d, (lambda t, fn=fn: caption(fn(t), t, caps))))


def chapter(n, title, sub=""):
    def fn(t):
        L = Layer(); a = fade(t, .2, 0, 2.9, .6, k=.7)
        L.text((W / 2, H / 2 - 70), f"{n:02d}", F(MED, 40), YEL, a, rise=12)
        L.text((W / 2, H / 2 + 10), title, F(HEAD, 96), WHITE, a, rise=16)
        if sub:
            L.text((W / 2, H / 2 + 100), sub, F(BODY, 36), GREY, fade(t, .6, 0, 2.9, .6, k=.7), rise=12)
        return comp(black(), L)
    SEGS.append((f"chapter{n}", 3.6, fn))


# ---------------------------------------------------------------- facts, all read from the run or the repo
sys.path.insert(0, str(REPO))
from engcalc.core.registry import default_registry as _dr  # noqa: E402
_reg = _dr()
NCALC, NTAB = len(_reg.calculators), len(_reg.tables)
N_RUNCALC = sum(1 for e in EV if e["kind"] == "calc")
N_MODEL = sum(1 for e in EV if e["kind"] == "model")
_evd = (RUN / "evidence" / "README.md").read_text(encoding="utf-8") if (RUN / "evidence" / "README.md").exists() else ""
_m = re.search(r"Wall time, whole run \| ([\d.]+) s", _evd)
WALL = float(_m.group(1)) if _m else None
BUDGET = next((r for r in REQS if r["id"] == "REQ-BUDGET"), None)
_bw = re.search(r"under \$?\s?\d[\d,.]*\s*(?:dollars|usd|\$)?", REQUEST, re.I)
BUDGET_WORDS = _bw.group(0).strip() if _bw else None
NOTES = [e["msg"] for e in EV if e["kind"] == "note"]
ANSWERS = {e["name"]: e.get("answer") or "" for e in EV if e["kind"] == "model"}

# ---------------------------------------------------------------- title and chapter 1: what it is
@seg(6.0, [(.8, 5.6, "This is a longer look at Benchwright: a hardware project builder that runs on your own machine.")])
def title(t):
    L = Layer(); a = fade(t, .2, 0, 5.3, .7, k=1.0)
    L.text((W / 2, H / 2 - 60), "Benchwright", F(BOLD, 150), WHITE, a, rise=20)
    L.d.rectangle((W / 2 - 60, H / 2 + 40, W / 2 + 60, H / 2 + 44), fill=YEL + (int(255 * fade(t, .8, 0, 5.3, .7)),))
    L.text((W / 2, H / 2 + 110), "A hardware project builder, start to finish.", F(BODY, 42), GREY, fade(t, 1.0, 0, 5.3, .7, k=.9), rise=14)
    return comp(black(), L)


chapter(1, "What it is", "and who it’s for")

WHAT = ["You describe a hardware project in one sentence.", "It designs it, checks the numbers,",
        "and writes the instructions to build it."]
ITEMS = ["CAD parts", "parts list", "wiring", "firmware", "where to buy", "build book"]


@seg(12.0, [(.6, 6.0, "Benchwright is an open-source hardware project builder. It runs on your own computer, with open models served by AMD Lemonade."),
            (6.2, 11.6, "Out come printable CAD parts, a priced parts list, wiring, firmware and a step-by-step build book.")])
def what(t):
    L = Layer()
    for i, s in enumerate(WHAT):
        L.text((W / 2, 330 + i * 120), s, F(HEAD, 74), WHITE if i < 2 else YEL, fade(t, .6 + i * .9, 0, 11.3, .6, k=.8), rise=18)
    xs = W / 2 - 5 * 140
    for i, s in enumerate(ITEMS):
        ai = fade(t, 6.4 + i * .3, 0, 11.3, .6, k=.5)
        L.rrect((xs + i * 280 - 120, 730, xs + i * 280 + 120, 800), 35, fill=(28, 28, 30, 255), a=ai)
        L.text((xs + i * 280, 765), s, F(MED, 30), WHITE, ai)
    return comp(black(), L)


WHO = [("Makers", "a first design you can actually build"), ("Students", "each calculation with its formula and source"),
       ("Engineers", "a first design you can check and change")]


@seg(9.0, [(.6, 8.6, "It’s for anyone who wants a first design they can verify, and wants to keep their project on their own machine.")])
def who(t):
    L = Layer()
    L.text((W / 2, 170), "Who it’s for", F(HEAD, 76), WHITE, fade(t, .3, 0, 8.3, .6, k=.8), rise=16)
    for i, (h, s) in enumerate(WHO):
        cx = W / 2 + (i - 1) * 560; a = fade(t, 1.0 + i * .5, 0, 8.3, .6, k=.7)
        L.rrect((cx - 250, 340, cx + 250, 680), 28, fill=(24, 24, 27, 255), a=a)
        L.text((cx, 450), h, F(HEAD, 60), YEL, a, rise=10)
        for j, ln in enumerate(wrap(s, F(BODY, 34), 400)):
            L.text((cx, 540 + j * 48), ln, F(BODY, 34), WHITE, a, rise=10)
    return comp(black(), L)


@seg(13.0, [(.6, 6.2, "Small local models are good at reading a request and planning. They are bad at arithmetic."),
            (6.4, 12.6, "So the model never decides a number that can be calculated. Every calculated value comes from engcalc, with its formula and source.")])
def why(t):
    L = Layer(); E = 12.3
    L.text((W / 2 - 430, 300), "Models", F(HEAD, 70), WHITE, fade(t, .5, 0, E, .6, k=.8), rise=14)
    for i, s in enumerate(["read the request", "break it into parts", "fill in tool calls", "review the renders"]):
        a = fade(t, 1.2 + i * .35, 0, E, .6, k=.5)
        check(L, W / 2 - 600, 420 + i * 80, 18, GRN, a)
        L.text((W / 2 - 565, 420 + i * 80), s, F(BODY, 40), WHITE, a, anchor="lm")
    a = fade(t, 3.0, 0, E, .6, k=.5)
    cross(L, W / 2 - 600, 420 + 4 * 80, 18, RED, a)
    L.text((W / 2 - 565, 420 + 4 * 80), "arithmetic and units", F(BODY, 40), RED, a, anchor="lm")
    a2 = fade(t, 6.4, 0, E, .6, k=.8)
    L.text((W / 2 + 430, 300), "engcalc", F(HEAD, 70), YEL, a2, rise=14)
    for i, (n, s) in enumerate([(str(NCALC), "engineering calculators"), (str(NTAB), "cited reference tables"),
                                ("every", "result carries its source")]):
        a = fade(t, 7.1 + i * .5, 0, E, .6, k=.6)
        L.text((W / 2 + 210, 430 + i * 110), n, F(BOLD, 64), WHITE, a, anchor="lm", rise=10)
        L.text((W / 2 + 210 + F(BOLD, 64).getlength(n) + 24, 438 + i * 110), s, F(BODY, 36), GREY, a, anchor="lm", rise=10)
    L.d.line([(W / 2, 290), (W / 2, 800)], fill=(50, 50, 54, int(255 * a2)), width=2)
    return comp(black(), L)


# ---------------------------------------------------------------- chapter 2: install
chapter(2, "Install it", "on Lemonade")

TERM = [("$ ", "lemonade status", "check Lemonade, AMD’s local model server, is running"),
        ("$ ", "git clone https://github.com/ungabungamd-pixel/benchwright && cd benchwright", ""),
        ("$ ", 'python -m pip install -e ".[cad,mcp]"', "Python 3.11 to 3.14, with the CAD and MCP extras"),
        ("$ ", "benchwright profiles", "which model plays each role"),
        ("$ ", "benchwright -p auto doctor --fix", "pull the models the profile needs"),
        ("$ ", f'benchwright design "{REQUEST}"', "run a design")]
TD = 18.0


@seg(TD, [(.5, 5.4, "Start Lemonade and check it is running. Then install Benchwright with its CAD and MCP extras."),
          (5.6, 11.6, "Pick a profile for your graphics card. doctor --fix pulls the models that profile needs and checks Lemonade can serve them."),
          (11.8, 17.6, "Then describe what you want. No GPU at hand? Add --offline and the rules decide every step.")])
def install(t):
    L = Layer()
    a = fade(t, .2, 0, TD - .7, .6, k=.6)
    L.rrect((160, 150, W - 160, 860), 22, fill=(18, 18, 20, 255), a=a)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        L.d.ellipse((200 + i * 34 - 9, 190 - 9, 200 + i * 34 + 9, 190 + 9), fill=c + (int(255 * a),))
    f = F(MONO, 30); starts = [.8, 2.8, 4.4, 6.2, 8.4, 11.8]
    for i, (pr, cmd, note) in enumerate(TERM):
        st = starts[i]; y = 270 + i * 92
        if t < st:
            continue
        n = int(len(cmd) * clamp((t - st) / 1.1))
        al = fade(t, st, 0, TD - .7, .6, k=.2)
        L.text((210, y), pr, f, YEL, al, anchor="lm")
        L.text((210 + f.getlength(pr), y), fit(cmd[:n], f, W - 420), f, WHITE, al, anchor="lm")
        if note:
            L.text((210 + f.getlength(pr), y + 36), "# " + note, F(MONO, 22), DIM, fade(t, st + 1.2, 0, TD - .7, .6, k=.4), anchor="lm")
    if t > 14.2:
        msg = f"DONE: {N_RUNCALC} engcalc calculations, ${G.COST:,.2f}, the package in its own folder"
        L.text((210, 270 + 6 * 92 + 6), fit(msg, f, W - 420), f, GRN, fade(t, 14.2, 0, TD - .7, .6, k=.4), anchor="lm")
    return comp(black(), L)


def _profiles():
    import tomllib
    rows = []
    for name, label in [("gpu-8gb", "8 GB card"), ("gpu-16gb", "16 GB card"), ("gpu-24gb", "24 GB card"),
                        ("gpu-32gb", "32 to 64 GB"), ("gpu-96gb", "96 GB"), ("strix-halo-128gb", "Ryzen AI Max+ 395, 128 GB"),
                        ("cpu-2b", "CPU only")]:
        p = REPO / "benchwright" / "configs" / f"{name}.toml"
        if not p.exists():
            continue
        c = tomllib.loads(p.read_text(encoding="utf-8"))
        roles = c.get("roles", {})
        gen = roles.get("general", {}).get("model", "").replace("-GGUF", "")
        hlp = roles.get("helper", {}).get("model", "").replace("-GGUF", "")
        mods = f"{gen} for every role" if hlp == gen else f"{gen} + {hlp.split('-Instruct')[0]} helper"
        tested = str(c.get("tested", ""))
        tag = "from published results" if "published" in tested else ("default" if name == "gpu-24gb" else "")
        rows.append((label, name, mods, tag))
    rows.append(("no model at all", "--offline", "the rules decide every step", ""))
    return rows


PROF = _profiles()
PD = 12.0


@seg(PD, [(.6, 6.2, "A profile says which model plays each role. Use -p auto to pick by your GPU memory, or name one."),
          (6.4, 11.6, "The 96 GB and Strix Halo profiles were picked from published results. The run in this video used the 8 GB profile.")])
def profiles(t):
    L = Layer()
    L.text((W / 2, 120), "One profile per machine", F(HEAD, 72), WHITE, fade(t, .3, 0, PD - .7, .6, k=.8), rise=16)
    for i, (m, p, mod, tag) in enumerate(PROF):
        y = 250 + i * 86; a = fade(t, .9 + i * .3, 0, PD - .7, .6, k=.6)
        L.text((160, y), m, F(MED, 34), WHITE, a, anchor="lm", rise=8)
        L.text((700, y), p, F(MONO, 28), YEL, a, anchor="lm", rise=8)
        L.text((1030, y), fit(mod, F(BODY, 28), 560), F(BODY, 28), (210, 210, 214), a, anchor="lm", rise=8)
        if tag:
            col = GRN if tag == "default" else GREY
            tw = F(MED, 22).getlength(tag) + 30
            L.rrect((W - 120 - tw, y - 19, W - 120, y + 19), 19, outline=col, a=a, width=2)
            L.text((W - 120 - tw / 2, y), tag, F(MED, 22), col, a)
        if i < len(PROF) - 1:
            L.d.line([(160, y + 43), (W - 120, y + 43)], fill=(40, 40, 44, int(255 * a)), width=1)
    return comp(black(), L)


# ---------------------------------------------------------------- chapter 3: one design
chapter(3, "One design, end to end", f"{MODEL} on Lemonade, sped up")
reuse("prompt", [(.4, 6.0, f"This is the request, typed the way anyone would ask it. {MODEL} answered every model call, served by Lemonade.")])
reuse("translate", [])          # carries its own caption
reuse("breakdown", [(.5, 7.0, "The model breaks the project into sub-assemblies. Each one is checked against published sources, and anything missing is added from the archetype notes.")])
reuse("engine", [(.5, 6.4, "Then the stages run: parts and what each does, sizing with engcalc, the CAD, the checks."),
                 (6.6, 12.4, f"Every line on the left is a model call or a calculation. This is the live run, sped up: {WALL:.1f} seconds start to finish." if WALL else
                  "Every line on the left is a model call or a calculation, from the live run, sped up.")])
reuse("reveal", [(.5, 6.5, "The design comes back finished, with every check that can stop a build passed.")])

STATS = [(G.COST, 2, "$", "", "in parts, every price with its page"), (N_RUNCALC, 0, "", "", "engineering calculations"),
         (N_MODEL, 0, "", "", "model calls, all through Lemonade")]
if WALL:
    STATS.append((WALL, 1, "", " s", "start to finish"))


@seg(8.0, [(.5, 7.6, "Each of these figures comes from the run itself: the calculators, the price pages and the timing log.")])
def numbers(t):
    im = G.render3d(G.MAXSTEP + 1, 25 + G.ENG_DUR * 5.5 + G.REV_DUR * 9 + t * 7, 16, 4.6, -0.2)
    base = Image.blend(black(), G.ImageChops.lighter(G.glow(), im), 1 - .7 * ease(t / 1.2))
    L = Layer()
    for i, (v, d, pre, suf, lab) in enumerate(STATS):
        cx = W / 2 + (-420 if i % 2 == 0 else 420); cy = 330 + (i // 2) * 360; a = fade(t, .8 + i * .45, 0, 7.2, .7, k=.8)
        cnt = v * ease((t - .8 - i * .45) / 1.4)
        L.text((cx, cy), pre + f"{cnt:,.{d}f}" + suf, F(BOLD, 150), YEL if i == 0 else WHITE, a, rise=20)
        L.text((cx, cy + 112), lab, F(BODY, 34), GREY, a, rise=20)
    return comp(base, L)


reuse("requirements", [(.5, 7.5, "Everything you asked for becomes a requirement, and each one is checked against the finished design.")])

BD_ = 8.0


@seg(BD_, [(.5, 7.6, "When the budget is the one thing out of reach, it builds the cheapest design that meets everything else and shows the difference.")])
def budget(t):
    L = Layer()
    L.text((W / 2, 170), "Over budget? It tells you by how much.", F(HEAD, 76), WHITE, fade(t, .3, 0, BD_ - .8, .7, k=.8), rise=16)
    if BUDGET:
        ask = "“" + (BUDGET_WORDS or f"under ${BUDGET.get('want', 0):,.0f}") + "”"
        L.text((W / 2, 400), ask, F(MED, 68), WHITE, fade(t, 1.0, 0, BD_ - .8, .7, k=.6), rise=14)
        L.text((W / 2, 540), f"${BUDGET['measured']:,.2f}: the cheapest design that meets the spec", F(MED, 46), YEL,
               fade(t, 2.0, 0, BD_ - .8, .7, k=.5))
        L.text((W / 2, 630), f"${BUDGET.get('gap', 0):,.2f} above the ask, written into the requirements trace",
               F(BODY, 36), GREY, fade(t, 3.0, 0, BD_ - .8, .7), rise=10)
    L.text((W / 2, 800), "Every other requirement is met. Letting one go is always your call.", F(MED, 38), WHITE,
           fade(t, 4.2, 0, BD_ - .8, .7), rise=10)
    return comp(black(), L)


# ---------------------------------------------------------------- chapter 4: the models
chapter(4, "How it uses the models", "and why it checks every answer")

FLOW = [("Benchwright", "asks one narrow question", WHITE), ("Lemonade", "loads that role’s model", YEL),
        ("The model", "answers in strict JSON", WHITE), ("The gate", "checks it against the rules", WHITE)]
FD_ = 11.0


@seg(FD_, [(.6, 5.6, "For each job, Benchwright asks Lemonade for the model the profile names for that role, and sends one narrow question."),
           (5.8, 10.6, "The answer is checked. If it passes, the design uses it. If not, the rule result is used, and the trace says so.")])
def flow(t):
    L = Layer(); E = FD_ - .7
    L.text((W / 2, 150), "One call, four steps", F(HEAD, 72), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    bw, gap = 340, 70; x0 = W / 2 - (4 * bw + 3 * gap) / 2
    for i, (h, s, col) in enumerate(FLOW):
        a = fade(t, .9 + i * .6, 0, E, .6, k=.6); x = x0 + i * (bw + gap)
        L.rrect((x, 330, x + bw, 520), 24, fill=(24, 24, 27, 255), a=a)
        L.text((x + bw / 2, 395), h, F(HEAD, 44), col, a)
        L.text((x + bw / 2, 460), s, F(BODY, 27), GREY, a)
        if i < 3:
            aa = fade(t, 1.3 + i * .6, 0, E, .6, k=.4)
            L.d.line([(x + bw + 12, 425), (x + bw + gap - 12, 425)], fill=(110, 110, 116, int(255 * aa)), width=4)
            L.d.polygon([(x + bw + gap - 12, 425), (x + bw + gap - 26, 415), (x + bw + gap - 26, 435)], fill=(110, 110, 116, int(255 * aa)))
    gx = x0 + 3 * (bw + gap) + bw / 2
    a1 = fade(t, 3.8, 0, E, .6, k=.6); a2 = fade(t, 4.5, 0, E, .6, k=.6)
    L.d.line([(gx, 520), (gx, 560), (W / 2 - 330, 560), (W / 2 - 330, 610)], fill=GRN + (int(255 * a1),), width=4)
    L.d.line([(gx, 560), (W / 2 + 330, 560), (W / 2 + 330, 610)], fill=YEL + (int(255 * a2),), width=4)
    L.rrect((W / 2 - 600, 620, W / 2 - 60, 760), 24, fill=(18, 40, 24, 255), a=a1)
    check(L, W / 2 - 540, 690, 22, GRN, a1); L.text((W / 2 - 500, 670), "passes", F(HEAD, 40), GRN, a1, anchor="lm")
    L.text((W / 2 - 500, 718), "the design uses the model’s answer", F(BODY, 28), WHITE, a1, anchor="lm")
    L.rrect((W / 2 + 60, 620, W / 2 + 600, 760), 24, fill=(44, 38, 12, 255), a=a2)
    cross(L, W / 2 + 120, 690, 22, YEL, a2); L.text((W / 2 + 160, 670), "fails", F(HEAD, 40), YEL, a2, anchor="lm")
    L.text((W / 2 + 160, 718), "the design uses the rule result", F(BODY, 28), WHITE, a2, anchor="lm")
    L.text((W / 2, 850), "Every call, answer and check goes in model_trace.md.", F(MED, 34), GREY, fade(t, 5.8, 0, E, .6, k=.6), rise=10)
    return comp(black(), L)


def _jsonish(s):
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        m = re.search(r"\{.*\}", s or "", re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None


def _gate_cards():
    """Three real answers from this run's model calls and what the gate did with each (from the run's own notes)."""
    cards = []
    req = _jsonish(ANSWERS.get("general_requirements", "")) or {}
    for msg in NOTES:
        m = re.search(r"the model calls it '([^']+)'; the rules read '([^']+)'", msg)
        if m and not any(c[0] == "title" for c in cards):
            cards.append(("title", "reading the request", f'"title": "{m.group(1)}"',
                          [(f"same words as the rules’ “{m.group(2)}”", True)], "used", GRN))
        m = re.search(r"the model added the feature '([^']+)', which the request has no words for", msg)
        if m and not any(c[0] == "feature" for c in cards):
            feats = req.get("features") if isinstance(req.get("features"), list) else [m.group(1)]
            cards.append(("feature", "reading the request", f'"features": {json.dumps(feats[:3])}',
                          [("words in the request for it", False)], "dropped", YEL))
    left = [re.search(r"the model left out '([^']+)'", m).group(1) for m in NOTES if "the model left out" in m]
    if left:
        bd = _jsonish(ANSWERS.get("breakdown", "")) or {}
        items = bd.get("items") or bd.get("subassemblies") or []
        names = [i.get("name") for i in items if isinstance(i, dict) and i.get("name")][:4]
        ans = ('"items": ' + json.dumps(names) + (" ..." if len(items) > 4 else "")) if names else "a breakdown without " + ", ".join(left)
        cards.append(("breakdown", "breaking it into parts", ans,
                      [("every sub-assembly a " + str(D["spec"].get("title", "project")) + " needs", False)],
                      ", ".join(left) + " added from the archetype", YEL))
    for msg in NOTES:
        m = re.search(r"^(\S+): the planner gave (\w+) = (.+?), outside (.+?); dropped", msg)
        if m and len(cards) < 3:
            cards.append(("arg", f"tool call for the {m.group(1)}", f"{m.group(2)} = {m.group(3)}",
                          [(f"inside {m.group(4)}", False)], "dropped, the default used", YEL))
    return cards[:3]


GATES = _gate_cards()
HW_DUR = 12.0


@seg(HW_DUR, [(.5, 6.0, f"These are {MODEL}’s real answers from this run, and what the gates did with each one."),
              (6.2, 11.6, "What the request says is kept. What it never said is dropped. What the project needs is added from the notes.")])
def harness(t):
    L = Layer(); E = HW_DUR - .8
    L.text((W / 2, 110), "Every model answer is checked.", F(HEAD, 72), WHITE, fade(t, .3, 0, E, .7, k=.8), rise=16)
    L.text((W / 2, 185), "Real answers from this run, through Lemonade, and what the rules did with them.", F(BODY, 32), GREY,
           fade(t, .9, 0, E, .7, k=.8), rise=10)
    for i, (_, job, ans, checks, verdict, vcol) in enumerate(GATES):
        y0 = 260 + i * 235; st = 1.4 + i * 2.4
        a = fade(t, st, 0, E, .7, k=.6)
        L.rrect((150, y0, W - 150, y0 + 205), 22, fill=(22, 22, 25, 255), a=a)
        L.text((190, y0 + 50), job, F(MED, 30), GREY, a, anchor="lm")
        L.text((190, y0 + 100), MODEL, F(HEAD, 38), WHITE, a, anchor="lm")
        L.text((190, y0 + 152), "POST /api/v1/chat/completions", F(MONO, 22), DIM, a, anchor="lm")
        L.text((640, y0 + 100), fit(ans, F(MONO, 24), 600), F(MONO, 24), (200, 200, 205), fade(t, st + .6, 0, E, .7, k=.5), anchor="lm")
        for k, (c, ok) in enumerate(checks):
            a3 = fade(t, st + 1.1 + k * .35, 0, E, .7, k=.4)
            (check if ok else cross)(L, 1290, y0 + 62 + k * 52, 16, GRN if ok else RED, a3)
            L.text((1320, y0 + 62 + k * 52), fit(c, F(BODY, 28), 420), F(BODY, 28), WHITE, a3, anchor="lm")
        L.text((1274, y0 + 160), fit(verdict, F(MED, 30), 480), F(MED, 30), vcol, fade(t, st + 1.7, 0, E, .7, k=.4), anchor="lm")
    return comp(black(), L)


def _bake():
    """Per-role results from the role bake-off (bench/roles/roles.md): each table's best pass count."""
    txt = (REPO / "bench" / "roles" / "roles.md").read_text(encoding="utf-8")
    tabs = {}
    for blk in re.split(r"\n## ", txt)[1:]:
        head = blk.split("\n", 1)[0].strip()
        rows = re.findall(r"^\| ([^|]+?) \| (\d+)/(\d+) \|", blk, re.M)
        if rows:
            tabs[head] = [(m.strip().replace("-GGUF", "").replace("user.", ""), int(p), int(n)) for m, p, n in rows]
    out = []
    pl = next((v for k, v in tabs.items() if k.lower().startswith("planner")), None)
    if pl:
        full = [m for m, p, n in pl if p == n]
        out.append(("Reading the request", f"{len(full)} of {len(pl)} models: {pl[0][2]} of {pl[0][2]}",
                    "the smallest that fits is used", GRN))
    cad = next((v for k, v in tabs.items() if k.lower().startswith("cad")), None)
    if cad:
        best = max(cad, key=lambda r: r[1])
        out.append(("Writing CAD code for a part", f"best: {best[0]}, {best[1]} of {best[2]}", "parametric parts fill in", YEL))
    if any(k.lower().startswith("board") for k in tabs):
        out.append(("Copper widths on a board", "engcalc gives them (IPC-2221)", "calculated, never guessed", YEL))
    if any(k.lower().startswith("firmware") for k in tabs):
        out.append(("Firmware settings", "the wiring rules write them", "from each part’s own data", YEL))
    return out


BAKE = _bake()
BKD = 11.0


@seg(BKD, [(.6, 5.6, "Every candidate model was tested for every role through Lemonade, on the same checks a design run uses."),
           (5.8, 10.6, "Where the rules or engcalc do a job better, they do it. That’s why a 4B model is enough to finish the whole design.")])
def bakeoff(t):
    L = Layer(); E = BKD - .7
    L.text((W / 2, 140), "What testing the models found", F(HEAD, 72), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    for i, (job, res, dec, col) in enumerate(BAKE):
        y = 320 + i * 150; a = fade(t, 1.0 + i * .5, 0, E, .6, k=.6)
        L.text((180, y - 22), job, F(MED, 40), WHITE, a, anchor="lm", rise=8)
        L.text((180, y + 30), res, F(BODY, 32), col, a, anchor="lm", rise=8)
        L.text((W - 180, y + 4), dec, F(MED, 34), GREY, a, anchor="rm", rise=8)
        if i < len(BAKE) - 1:
            L.d.line([(180, y + 75), (W - 180, y + 75)], fill=(40, 40, 44, int(255 * a)), width=1)
    return comp(black(), L)


# ---------------------------------------------------------------- chapter 5: what you get
chapter(5, "What you get", "from one run")
reuse("book", [(.5, 7.5, "The build book shows each step with its new parts in colour, the parts already built in grey, and what you need on every page.")])
reuse("checks", [(.5, 6.5, "Before any of it is written, the CAD passes hard geometry checks. The vision model’s review is advice on top.")])

STL = sorted((PKG / "04_3d" / "stl").glob("*.stl")); STEP = sorted((PKG / "04_3d" / "step").glob("*.step"))
FW = sorted(p.name for p in (PKG / "06_firmware").glob("*") if p.is_file())
EXPLODED = PKG / "04_3d" / "renders" / "assembly_exploded.png"
FILES = [(f"{len(STL)} STL files", "ready for your slicer"), (f"{len(STEP)} STEP files", "to open in any CAD program"),
         ("wiring.md", "every connection, pin by pin, with each part’s own I/O"),
         (", ".join(FW) or "firmware", "the program for the controller")]
_ex = {}


@seg(8.0, [(.5, 7.6, "Printable parts as STL and STEP, the wiring pin by pin, and the controller’s program.")])
def files(t):
    base = black(); L = Layer(); E = 7.3
    L.text((W / 2, 110), "Files to make it with", F(HEAD, 70), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    if EXPLODED.exists():
        if "im" not in _ex:
            im = Image.open(EXPLODED).convert("RGB"); im.thumbnail((760, 620), Image.LANCZOS); _ex["im"] = im
        a = fade(t, .7, 0, E, .6, k=.7); im = _ex["im"]
        if a < 1:
            im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, a)
        base.paste(im, (int(560 - im.width / 2), int(560 - im.height / 2)))
    for i, (h, s) in enumerate(FILES):
        a = fade(t, 1.2 + i * .45, 0, E, .6, k=.6); y = 330 + i * 130
        L.text((1040, y), h, F(MONO, 34), YEL, a, anchor="lm", rise=8)
        L.text((1040, y + 46), s, F(BODY, 30), WHITE, a, anchor="lm", rise=8)
    return comp(base, L)


def _carts():
    p = PKG / "02_bom" / "carts.md"
    rows = re.findall(r"^\| (.+?) \| (\d+) \| \$([\d,.]+) \| (https?://\S+) \|", p.read_text(encoding="utf-8"), re.M) if p.exists() else []
    shops = sorted({re.sub(r"^https?://(www\.)?", "", u).split("/")[0] for *_, u in rows})
    return rows, shops


CROWS, SHOPS = _carts()
CARDS = [("Bought parts", str(len(CROWS)), "each with the page its price came from"),
         ("Shops", str(len(SHOPS)), fit(", ".join(SHOPS[:3]) + (" ..." if len(SHOPS) > 3 else ""), F(BODY, 26), 440)),
         ("Design total", f"${G.COST:,.2f}", "printed parts priced by filament mass")]


@seg(7.6, [(.5, 7.2, "Every part is priced, and every price links to the page it was read from. Benchwright never signs in and never buys.")])
def carts(t):
    L = Layer(); E = 6.9
    L.text((W / 2, 130), "Every part priced.", F(HEAD, 76), WHITE, fade(t, .2, 0, E, .6, k=.7), rise=14)
    L.text((W / 2, 200), "02_bom/carts.md: what to order, how many, and where.", F(BODY, 30), GREY, fade(t, .6, 0, E, .6, k=.7), rise=12)
    for i, (name, tot, sub) in enumerate(CARDS):
        cx = W / 2 + (i - 1) * 520; a = fade(t, 1.0 + i * .35, 0, E, .6, k=.6)
        L.rrect((cx - 240, 330, cx + 240, 700), 26, fill=(28, 28, 30, 255), a=a)
        L.text((cx, 400), name, F(HEAD, 44), WHITE, a)
        L.text((cx, 500), tot, F(BOLD, 76), YEL if i == 2 else WHITE, a)
        L.text((cx, 580), fit(sub, F(BODY, 26), 440), F(BODY, 26), GREY, a)
    L.text((W / 2, 820), "You check the price and stock, and order there.", F(MED, 40), WHITE, fade(t, 3.4, 0, E, .6), rise=10)
    return comp(black(), L)


PRINTED = [b for b in D["bom"] if b.get("kind") == "print"]
BOUGHT = [b for b in D["bom"] if b.get("kind") == "buy"]
CHOOSE = [("It makes it", YEL, [re.sub(r"^printed ", "", b["name"]).split(" (")[0] for b in PRINTED][:4]),
          ("You buy it", WHITE, [short_part(b["name"]) for b in BOUGHT][:4])]
CD = 9.0


@seg(CD, [(.6, 8.6, "Parts that can be printed are designed to print. Everything else is a part you can buy, chosen as the cheapest that does the job.")])
def choose(t):
    L = Layer(); E = CD - .7
    L.text((W / 2, 150), "Make it, or buy it", F(HEAD, 76), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    for i, (h, col, rows) in enumerate(CHOOSE):
        cx = W / 2 + (i - .5) * 760; a = fade(t, 1.0 + i * .6, 0, E, .6, k=.7)
        L.rrect((cx - 340, 290, cx + 340, 760), 28, fill=(24, 24, 27, 255), a=a)
        L.text((cx, 370), h, F(HEAD, 60), col, a, rise=10)
        for j, r in enumerate(rows):
            L.text((cx, 470 + j * 70), fit(r, F(BODY, 34), 600), F(BODY, 34), WHITE, a, rise=10)
    L.text((W / 2, 860), f"{len(PRINTED)} printed parts  ·  {len(BOUGHT)} bought parts  ·  screws and inserts by the pack",
           F(MED, 34), GREY, fade(t, 3.6, 0, E, .6, k=.7), rise=10)
    return comp(black(), L)


ZIP_DESC = {"00_README.md": "what you asked, what came out, which model made it", "01_writeup": "project report and requirements trace",
            "02_bom": "bill of materials and where to buy", "03_assembly": "the build book", "04_3d": "STEP, STL and renders",
            "05_electronics": "wiring, pin by pin", "06_firmware": "the controller’s program",
            "07_calculations": "every calculation and model call"}
ZIP = [(k + ("" if k.endswith(".md") else "/"), v) for k, v in ZIP_DESC.items() if (PKG / k).exists()]
ZD = 8.0


@seg(ZD, [(.6, 7.6, "Every run ends with one organized folder and a zip, ready to send to a friend or a print shop.")])
def zipped(t):
    L = Layer(); E = ZD - .7
    L.text((W / 2, 140), "One folder to send", F(HEAD, 76), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    for i, (f, d) in enumerate(ZIP):
        a = fade(t, .9 + i * .3, 0, E, .6, k=.6); y = 280 + i * 80
        L.text((W / 2 - 560, y), f, F(MONO, 34), YEL, a, anchor="lm", rise=8)
        L.text((W / 2 - 60, y), d, F(BODY, 36), WHITE, a, anchor="lm", rise=8)
    return comp(black(), L)


_rp = {}


def rpage(i, h):
    if (i, h) not in _rp:
        p = RUN / "rep" / f"p-{i}.png"
        im = Image.open(p).convert("RGB") if p.exists() else Image.new("RGB", (int(h * .77), h), (40, 40, 44))
        _rp[(i, h)] = im.resize((int(h * im.width / im.height), h), Image.LANCZOS)
    return _rp[(i, h)]


def _calc_lines():
    out = []
    for l in (RUN / "calculations.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(l) if l.strip() else {}
        if e.get("kind") != "calc" or not e.get("outputs"):
            continue
        dom, name = e["calc"].split(".", 1)
        ins = ", ".join(f"{k}={v}" for k, v in list(e["inputs"].items())[:2])
        k, v = next(iter(e["outputs"].items()))
        out += [dom + ".", " " + name, "  " + ins, f"  -> {k}={v}"]
        if len(out) >= 8:
            break
    return [fit(s, F(MONO, 24), 470) for s in out]


CALC = _calc_lines()
RD = 9.0


@seg(RD, [(.6, 4.6, "The project report explains every choice and every check."),
          (4.8, 8.6, f"calculations.md lists all {N_RUNCALC} calculations with their inputs and outputs, so you can check any number yourself.")])
def report(t):
    base = black(); L = Layer(); E = RD - .7
    L.text((W / 2, 110), "A report you can audit", F(HEAD, 70), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    for k, i in enumerate((1, 2)):
        a = fade(t, .8 + k * .4, 0, E, .6, k=.7); im = rpage(i, 700)
        if a < 1:
            im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, a)
        base.paste(im, (170 + k * 540, 190 + int((1 - a) * 20)))
    a = fade(t, 4.8, 0, E, .6, k=.7)
    L.rrect((1290, 260, W - 110, 880), 22, fill=(18, 18, 20, 255), a=a)
    L.text((1330, 310), "calculations.md", F(MONO, 26), YEL, a, anchor="lm")
    for j, s in enumerate(CALC):
        L.text((1330, 380 + j * 54 + (40 if j >= 4 else 0)), s, F(MONO, 24),
               GRN if "->" in s else ((200, 200, 205) if s.startswith("  ") else WHITE), fade(t, 5.2 + j * .2, 0, E, .6, k=.4), anchor="lm")
    return comp(base, L)


# ---------------------------------------------------------------- chapter 6: make it yours
chapter(6, "Make it yours", "every value is in a file you can change")


def _code():
    import tomllib
    c = tomllib.loads((REPO / "benchwright" / "configs" / "gpu-8gb.toml").read_text(encoding="utf-8"))
    prof = ["[roles.general]", f'model = "{c["roles"]["general"]["model"]}"']
    parts = json.loads((REPO / "benchwright" / "design" / "data" / "general_parts.json").read_text(encoding="utf-8"))
    parts = parts.get("parts", parts) if isinstance(parts, dict) else parts
    sens = next((p for p in parts if isinstance(p, dict) and p.get("family") == "sensor" and "VL53L0X" in p.get("name", "")),
                next(p for p in parts if isinstance(p, dict)))
    part = [f'{{"id": "{sens["id"]}",', f' "price_usd": {sens.get("price_usd")},',
            f' "measures": {json.dumps((sens.get("specs") or {}).get("measures", []))}, ...}}']
    docs = [p.name for p in sorted((REPO / "docs").glob("*.md")) if p.name in
            ("getting-started.md", "how-it-works.md", "general-path.md", "value-sources.md", "tweaking.md", "mcp-tools.md")]
    return [("benchwright/configs/gpu-8gb.toml", prof, "swap the model for a role"),
            ("design/data/general_parts.json", part, "add a part, with its price page"),
            ("docs/", docs, "every page linked from the README")]


CODE = _code()
MD = 11.0


@seg(MD, [(.6, 5.6, "Profiles, parts, prices and rules all live in plain files. The docs say where each value comes from and how to change it."),
          (5.8, 10.6, "It also runs as an MCP server: an agent sees one design tool, and the rest appear when a design is asked for.")])
def yours(t):
    L = Layer(); E = MD - .7
    L.text((W / 2, 130), "Change anything", F(HEAD, 72), WHITE, fade(t, .3, 0, E, .6, k=.8), rise=16)
    for i, (fn, code, note) in enumerate(CODE):
        cx = W / 2 + (i - 1) * 580; a = fade(t, 1.0 + i * .6, 0, E, .6, k=.7)
        L.rrect((cx - 275, 260, cx + 275, 640), 22, fill=(18, 18, 20, 255), a=a)
        L.text((cx - 240, 305), fit(fn, F(MONO, 22), 480), F(MONO, 22), YEL, a, anchor="lm")
        for j, ln in enumerate(code):
            L.text((cx - 240, 370 + j * (40 if len(code) > 3 else 50)), fit(ln, F(MONO, 22), 480), F(MONO, 22), (210, 210, 214), a, anchor="lm")
        L.text((cx, 700), note, F(MED, 32), WHITE, a, rise=8)
    L.text((W / 2, 830), "benchwright install adds it to your agent; benchwright bench off switches it off.", F(BODY, 34), GREY,
           fade(t, 5.8, 0, E, .6, k=.7), rise=10)
    return comp(black(), L)


reuse("spread", [(.5, 9.4, "The same pipeline, six unlike requests: each one a full package, every stated requirement met.")])


@seg(8.0, [(1.2, 7.6, "Start with docs/getting-started.md in the repo.")])
def end(t):
    L = Layer(); E = 7.2
    L.text((W / 2, H / 2 - 80), "Benchwright", F(BOLD, 150), WHITE, fade(t, .4, 0, E, .8, k=1.2), rise=20)
    L.d.rectangle((W / 2 - 60, H / 2 + 22, W / 2 + 60, H / 2 + 26), fill=YEL + (int(255 * fade(t, 1.0, 0, E, .8, k=.8)),))
    L.text((W / 2, H / 2 + 90), "Describe a hardware project in one sentence. Get the whole build.", F(MED, 44), WHITE,
           fade(t, 1.3, 0, E, .8, k=.9), rise=14)
    L.text((W / 2, H / 2 + 160), "Open source. Runs on your machine. Built on Lemonade.", F(BODY, 36), GREY, fade(t, 1.9, 0, E, .8, k=.9), rise=14)
    return comp(black(), L)


# ---------------------------------------------------------------- render
XF = G.XF


def main():
    starts, t0 = [], 0.0
    for i, (n, d, f) in enumerate(SEGS):
        starts.append(t0); t0 += d - (XF if i < len(SEGS) - 1 else 0)
    nfr = int(t0 * FPS)
    print("total", round(t0, 1), "s", nfr, "frames", flush=True)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", OUT_A], stdin=subprocess.PIPE)
    tt = time.time()
    for fr in range(nfr):
        T = fr / FPS; act = [(i, T - s) for i, s in enumerate(starts) if s <= T < s + SEGS[i][1]]
        if len(act) == 1:
            img = SEGS[act[0][0]][2](act[0][1])
        else:
            (i, a), (j, b) = act[0], act[-1]
            img = Image.blend(SEGS[i][2](a), SEGS[j][2](b), inout(b / XF))
        ff.stdin.write(img.tobytes())
        if fr % 300 == 0:
            print(fr, round(T, 1), round(time.time() - tt), flush=True)
    ff.stdin.close(); ff.wait(); print("done", OUT_A, round(time.time() - tt), "s", flush=True)


if __name__ == "__main__":
    if EXTRA:
        name, t = EXTRA[0], float(EXTRA[1])
        dict((n, fn) for n, d, fn in SEGS)[name](t).save(OUT_A)
    elif OUT_A == "--list":
        pass
    else:
        print([(n, d) for n, d, f in SEGS]); main()
