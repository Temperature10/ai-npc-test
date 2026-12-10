"""Diagnostic: screenshot each camera mode and report the camera's world position."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playwright.sync_api import sync_playwright  # noqa: E402

from browser_playthrough import Harness, Server, free_port  # noqa: E402

OUT = ROOT / "results" / "camera"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with Server(port), sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        harness = Harness(page, base)
        page.goto(f"{base}/3d/", wait_until="networkidle")
        page.wait_for_selector("[data-testid=topbar]", timeout=30000)
        page.wait_for_timeout(4000)

        for label, action in (("follow", None), ("sandbox", "Tab")):
            if action:
                page.keyboard.press(action)
                page.wait_for_timeout(2500)
            page.screenshot(path=str(OUT / f"{label}.png"))
            state = harness.state()
            print(f"{label}: player=({state['player']['x']:.2f}, {state['player']['z']:.2f}) "
                  f"rot={state['player']['rot_y']:.2f}")

        page.keyboard.press("Tab")
        page.wait_for_timeout(1500)
        harness.walk_to_landmark("fountain")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "follow_fountain.png"))
        state = harness.state()
        print(f"fountain: player=({state['player']['x']:.2f}, {state['player']['z']:.2f})")
        browser.close()
    for shot in sorted(OUT.glob("*.png")):
        print(shot, f"{shot.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
