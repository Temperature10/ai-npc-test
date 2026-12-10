"""Take demo screenshots of /3d/ and /replay/ (used for the poster and the handover report)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playwright.sync_api import sync_playwright  # noqa: E402

from browser_playthrough import Harness, Server, free_port  # noqa: E402

OUT = ROOT / "results" / "shots"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with Server(port), sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        harness = Harness(page, base)
        page.goto(f"{base}/3d/", wait_until="networkidle")
        page.wait_for_selector("[data-testid=topbar]", timeout=30000)
        page.wait_for_timeout(4000)
        page.screenshot(path=str(OUT / "01_town.png"))

        harness.api("/api/quest/accept", {"quest_id": "Q1_find_watch"})
        harness.walk_to_agent("zhongli")
        page.keyboard.press("e")
        page.wait_for_timeout(600)
        page.fill(".input-row input", "刚刚带东西离开的人去了哪里？")
        page.keyboard.press("Enter")
        page.wait_for_timeout(2500)
        page.click(".side-panel .tabs .tab:nth-child(2)")
        page.wait_for_timeout(900)
        page.screenshot(path=str(OUT / "02_dialogue_inspector.png"))

        page.keyboard.press("Escape")
        harness.api("/api/debug/encounter", {"speaker": "herta", "listener": "hutao"})
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "03_encounter_bubbles.png"))

        harness.walk_to_landmark("cafe")
        page.keyboard.press("g")
        page.wait_for_timeout(500)
        page.click("text=带今日突发状况")
        page.wait_for_timeout(3500)
        page.screenshot(path=str(OUT / "04_roundtable.png"))

        page.goto(f"{base}/replay/", wait_until="networkidle")
        page.wait_for_selector(".replay-pane", timeout=15000)
        for _ in range(6):
            page.locator(".replay-head button").nth(4).click()
            page.wait_for_timeout(250)
        page.screenshot(path=str(OUT / "05_replay.png"))
        browser.close()

    for shot in sorted(OUT.glob("*.png")):
        print(f"{shot}  {shot.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
