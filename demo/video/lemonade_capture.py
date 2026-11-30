"""Screen-capture Benchwright running inside Lemonade's own chat, for the demo video.

    python demo/video/lemonade_capture.py OUT_DIR "request one" ["request two" ...] [--base http://localhost:13305]

Opens Lemonade's web app in a clean Edge profile (1920x1080), picks benchwright.Benchwright, types each request in
the chat, waits for the finished answer, scrolls through it, and records the page with Chromium's screencast. Frames
land in OUT_DIR/frames as JPEGs with their timestamps in OUT_DIR/frames.json, plus OUT_DIR/marks.json with the time
of each step (typed, sent, answer done, ...), which demo/video/lemonade_demo.py cuts the video from.

Needs `benchwright serve` running and registered, and `pip install playwright` (it drives the installed Edge).
"""
from __future__ import annotations

import argparse
import base64
import json
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

W, H = 1920, 1080
MODEL = "benchwright.Benchwright"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("requests", nargs="+")
    ap.add_argument("--base", default="http://localhost:13305")
    ap.add_argument("--timeout", type=float, default=1800, help="seconds to wait for each answer")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames: list[dict] = []
    marks: list[dict] = []
    t_start = time.time()

    def mark(name: str, **kw) -> None:
        marks.append({"name": name, "t": round(time.time() - t_start, 3), **kw})
        print(f"{time.time() - t_start:7.1f}s  {name}", flush=True)

    with sync_playwright() as p, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        ctx = p.chromium.launch_persistent_context(
            prof, channel="msedge", headless=not a.headed, viewport={"width": W, "height": H},
            device_scale_factor=1, color_scheme="dark", args=["--hide-scrollbars"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        cdp = ctx.new_cdp_session(page)

        def on_frame(ev):
            n = len(frames)
            (frames_dir / f"f{n:06d}.jpg").write_bytes(base64.b64decode(ev["data"]))
            frames.append({"i": n, "t": round(time.time() - t_start, 3)})
            try:
                cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception:
                pass

        cdp.on("Page.screencastFrame", on_frame)
        page.goto(a.base + "/#/chat")
        page.wait_for_selector("textarea, [role=textbox]", timeout=30000)
        page.wait_for_timeout(1500)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": W, "maxHeight": H,
                                          "everyNthFrame": 1})
        mark("start")
        page.wait_for_timeout(1500)
        pick_model(page)
        mark("model")
        for i, req in enumerate(a.requests):
            if i:
                page.get_by_role("button", name="New chat").first.click()
                page.wait_for_timeout(1200)
                pick_model(page)
            box = page.get_by_role("textbox", name="Message")
            box.click()
            mark("typing", request=req, n=i)
            box.press_sequentially(req, delay=38)
            page.wait_for_timeout(500)
            box.press("Enter")
            mark("sent", n=i)
            wait_answer(page, a.timeout)
            mark("done", n=i)
            page.wait_for_timeout(1500)
            tour(page)
            mark("toured", n=i)
        page.wait_for_timeout(1500)
        cdp.send("Page.stopScreencast")
        mark("end")
        ctx.close()
    (out / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
    (out / "marks.json").write_text(json.dumps(marks, indent=1), encoding="utf-8")
    print(f"{len(frames)} frames in {frames_dir}")


def pick_model(page) -> None:
    """Choose benchwright.Benchwright: the Use button on its loaded-model card, else the model picker."""
    card = page.locator("li", has_text=MODEL)
    use = card.get_by_role("button", name="Use")
    if use.count():
        use.first.click()
    else:
        page.locator("button", has_text="Chat").filter(has_text="(").first.click()
        page.wait_for_timeout(600)
        page.get_by_text(MODEL, exact=True).first.click()
    page.wait_for_timeout(800)
    ph = page.get_by_role("textbox", name="Message").get_attribute("placeholder") or ""
    if MODEL not in ph:
        raise SystemExit(f"could not select {MODEL} (placeholder: {ph!r})")


def wait_answer(page, timeout: float) -> None:
    """Until the reply ends with Benchwright's closing line, keeping the newest output in view."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        txt = page.locator("main").inner_text()
        if "Saved on this machine" in txt and "Response complete" in page.content():
            return
        if "The design run stopped" in txt or "already designing" in txt:
            return
        page.mouse.move(W / 2, H / 2)
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(700)
    raise SystemExit("no answer before the timeout")


def tour(page) -> None:
    """Scroll back to the top of the answer, then down through it slowly: price, requirements, render, files."""
    head = page.get_by_text("Benchwright:", exact=False).last
    head.scroll_into_view_if_needed()
    page.mouse.move(W / 2, H / 2)
    page.mouse.wheel(0, -260)
    page.wait_for_timeout(2200)
    for _ in range(14):
        page.mouse.wheel(0, 130)
        page.wait_for_timeout(260)
    page.wait_for_timeout(1500)
    for _ in range(14):
        page.mouse.wheel(0, 150)
        page.wait_for_timeout(240)
    page.wait_for_timeout(2000)


if __name__ == "__main__":
    main()
