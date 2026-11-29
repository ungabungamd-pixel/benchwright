"""The two-minute demo, end to end. Run against a real Lemonade server, or with --mock to see the flow anywhere.

    python demo/run_demo.py           # needs Lemonade running and `benchwright router install`
    python demo/run_demo.py --mock    # built-in fake Lemonade with scripted model turns (no model, no GPU)

Scenes: 1 the Router picks a model per request; 2 a fastener question with a tool-call repair; 3 a PCB question;
4 a drawing of a bracket goes to the vision model and comes back as a cited pass/fail.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from benchwright.agent import Agent  # noqa: E402
from benchwright.config import load_profile  # noqa: E402
from benchwright.lemonade import Lemonade  # noqa: E402
from benchwright.router import build_policy  # noqa: E402
from benchwright.vision import photo_check  # noqa: E402
import mock_scripts  # noqa: E402


def banner(text: str) -> None:
    print("\n" + "=" * 78 + f"\n{text}\n" + "=" * 78)


def run(client: Lemonade, profile) -> int:
    policy = build_policy(profile, "rules")
    client.register_router(policy)

    banner("1. One Lemonade server, one Router: each request goes to the right model")
    for prompt, img in mock_scripts.ROUTE_PROMPTS:
        d = client.validate_route(policy, prompt, has_images=img)
        dec = d.get("decision", d)
        print(f"  {dec.get('matched_rule', '?'):<20} -> {dec.get('route_to'):<36} {prompt[:48]}")

    agent = Agent(profile, client, mode="router")
    for title, q in (("2. Fastener torque, with a tool-call repair", mock_scripts.ROUTE_PROMPTS[0][0]),
                     ("3. PCB trace width", mock_scripts.ROUTE_PROMPTS[1][0])):
        banner(title)
        print(f"Q: {q}")
        t0 = time.perf_counter()
        res = agent.run(q)
        print(res.render_trace())
        print(f"\nA: {res.answer}\n   ({time.perf_counter() - t0:.1f}s)")

    banner("4. Drawing -> vision model reads it -> engcalc checks it")
    img = ROOT / "examples" / "photo-check" / "bracket.png"
    chk = photo_check(client, profile, img)
    print(f"route: {chk.extraction.get('_route')}")
    print(chk.render())
    return 0


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):            # Windows consoles default to a code page without ×, ±, Ω
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="use the built-in fake Lemonade")
    ap.add_argument("-p", "--profile", default=None)
    a = ap.parse_args(argv)
    profile = load_profile(a.profile)
    if not a.mock:
        return run(Lemonade(profile.base, profile.api_key()), profile)
    from benchwright.mock_server import MockLemonade
    with MockLemonade() as mock:
        mock_scripts.install(mock)
        print(f"(mock Lemonade at {mock.base}: scripted model turns, real engcalc numbers)")
        return run(Lemonade(mock.base), profile)


if __name__ == "__main__":
    sys.exit(main())
