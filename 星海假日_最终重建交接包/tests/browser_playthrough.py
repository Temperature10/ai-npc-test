"""Playwright end-to-end run against the real /3d/ WebGL page.

    python tests/browser_playthrough.py                 full playthrough + /replay/ check
    python tests/browser_playthrough.py --captions-only only the two-NPC encounter bubbles
    python tests/browser_playthrough.py --headed        watch it happen

Asserts: four mainline chapters settle at exactly 690 coins with both items, one C1 side quest
completes by asking for directions, two NPCs bubble in turn above their name tags, the replay
page opens, and the browser console stays clean.
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import ConsoleMessage, Page, sync_playwright  # noqa: E402

IGNORED_CONSOLE = (
    "Download the React DevTools",
    "THREE.WebGLRenderer: Context Lost",
    "GPU stall due to ReadPixels",   # SwiftShader software renderer, headless only
    "GL Driver Message",
)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Server:
    def __init__(self, port: int) -> None:
        self.port = port
        self.process: subprocess.Popen | None = None

    def __enter__(self) -> "Server":
        python = ROOT / ".venv" / "Scripts" / "python.exe"
        if not python.exists():
            python = Path(sys.executable)
        env = {**__import__("os").environ, "LLM_PROVIDER": "mock", "PYTHONIOENCODING": "utf-8"}
        self.process = subprocess.Popen(
            [str(python), "-m", "backend.server", "--port", str(self.port)],
            cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 40
        import urllib.error
        import urllib.request

        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/state", timeout=1):
                    return self
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
                time.sleep(0.4)
        raise RuntimeError("backend did not start")

    def __exit__(self, *_exc) -> None:
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()


class Harness:
    def __init__(self, page: Page, base: str) -> None:
        self.page = page
        self.base = base
        self.errors: list[str] = []
        page.on("console", self._console)
        page.on("pageerror", lambda error: self.errors.append(f"pageerror: {error}"))
        page.on("requestfailed", lambda request: self.errors.append(
            f"requestfailed: {request.url} {request.failure}"))
        page.on("response", self._response)

    def _response(self, response) -> None:
        if response.status >= 400:
            self.errors.append(f"http {response.status}: {response.url}")

    def _console(self, message: ConsoleMessage) -> None:
        if message.type in {"error", "warning"} and not any(skip in message.text for skip in IGNORED_CONSOLE):
            self.errors.append(f"console.{message.type}: {message.text}")

    def api(self, path: str, payload: dict | None = None) -> dict:
        if payload is None:
            return self.page.evaluate("p => fetch(p).then(r => r.json())", self.base + path)
        return self.page.evaluate(
            """async ([p, body]) => {
                const response = await fetch(p, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(body),
                });
                return await response.json();
            }""",
            [self.base + path, payload],
        )

    def state(self) -> dict:
        return self.api("/api/state")

    def walk_to_landmark(self, landmark_id: str) -> None:
        self.api("/api/player/navigate", {"landmark_id": landmark_id})
        self._wait_until_still()

    def walk_to_agent(self, agent_id: str) -> None:
        for _ in range(18):
            state = self.state()
            agent = next(a for a in state["agents"] if a["id"] == agent_id)
            player = state["player"]
            if ((agent["x"] - player["x"]) ** 2 + (agent["z"] - player["z"]) ** 2) ** 0.5 <= 2.2:
                return
            self.api("/api/player/navigate", {"agent_id": agent_id})
            self.page.wait_for_timeout(900)
        raise AssertionError(f"could not reach {agent_id}")

    def _wait_until_still(self, limit: int = 40) -> None:
        for _ in range(limit):
            if not self.state()["player"]["moving"]:
                return
            self.page.wait_for_timeout(300)

    def say(self, agent_id: str, message: str, **kwargs) -> dict:
        self.walk_to_agent(agent_id)
        reply = self.api("/api/chat", {"target_agent_id": agent_id, "player_message": message, **kwargs})
        self.api("/api/chat/end", {"target_agent_id": agent_id, "player_message": ""})
        print(f"    {agent_id}: {reply.get('speech', '')[:78]}  [{reply.get('action')} {reply.get('target')}]")
        return reply


def run_mainline(harness: Harness) -> None:
    print("  Q1 失落的虚数怀表")
    harness.api("/api/quest/accept", {"quest_id": "Q1_find_watch"})
    harness.say("zhongli", "刚刚带东西离开的人去了哪里？")
    harness.say("nicole", "你捡到的那枚虚数怀表能还给我吗？")

    print("  Q2 一份合心意的茶点")
    harness.api("/api/quest/accept", {"quest_id": "Q2_gift_prep"})
    harness.say("zhongli", "您下午茶喜欢什么口味的点心？")
    harness.walk_to_landmark("shop")
    harness.api("/api/shop/buy", {"item_id": "tea_snack"})
    harness.say("zhongli", "这份茶点送给您。", offered_item_id="tea_snack", offer_mode="gift")

    print("  Q3 借用探测仪")
    harness.api("/api/quest/accept", {"quest_id": "Q3_persuade_herta"})
    harness.say("herta", "能把跨界探测仪借我用一下吗？")
    harness.walk_to_landmark("shop")
    harness.api("/api/shop/buy", {"item_id": "iced_americano"})
    harness.say("herta", "我带了冰美式，能把探测仪借我吗？", offered_item_id="iced_americano")

    print("  Q4 周末的海风圆桌")
    harness.api("/api/quest/accept", {"quest_id": "Q4_weekend_trip"})
    harness.walk_to_landmark("cafe")
    result = harness.api("/api/roundtable/run", {"topic_id": "weekend_trip_01", "moderator_mode": "policy"})
    approvals = sum(1 for vote in result["votes"] if vote["approve"])
    print(f"    方案 {result['final_plan']['spot_label']} · 赞成票 {approvals}/4")
    assert approvals == 4, f"expected four approvals, got {approvals}"

    state = harness.state()
    coins = state["player"]["coins"]
    inventory = set(state["player"]["inventory"])
    print(f"    结算：{coins} 币，背包 {sorted(inventory)}")
    assert coins == 690, f"mainline baseline broken: {coins} != 690"
    assert {"imaginary_watch", "detector_device"} <= inventory, inventory
    assert all(quest["completed"] for quest in state["quests"]), "a mainline chapter is unfinished"


def run_side_quest(harness: Harness) -> None:
    print("  S2 临时改期的奇物演示（问路 → 签到）")
    harness.api("/api/quest/accept", {"quest_id": "S2_event_dispatch"})
    reply = harness.say("herta", "下午那场奇物公开演示还在工坊办吗？")
    assert reply["action"] == "point_at", "witness did not point the way"
    harness.walk_to_landmark(reply["target"])
    result = harness.api("/api/quest/checkin", {"landmark_id": None})
    print(f"    签到结果：{json.dumps(result, ensure_ascii=False)}")
    assert result.get("ok"), result
    state = harness.state()
    assert state["player"]["side_quest_coins_earned"] >= 50, state["player"]


def run_captions(harness: Harness) -> dict:
    """Two residents meet on the street and bubble in turn above their name tags.

    Encounters are opportunistic, so wait for an organic one first and only then stage one
    through the same `_run_encounter` path, otherwise the test would be a coin flip."""
    print("  路上偶遇：双人头顶错峰气泡")
    seen: dict[str, str] = {}
    deadline = time.time() + 20
    while time.time() < deadline and len(seen) < 2:
        for agent in harness.state()["agents"]:
            if agent["bubble_text"]:
                seen.setdefault(agent["id"], agent["bubble_text"])
        harness.page.wait_for_timeout(350)

    if len(seen) < 2:
        print("    自然偶遇未在窗口内发生，改为定向触发同一套偶遇流程")
        staged = harness.api("/api/debug/encounter", {"speaker": "herta", "listener": "hutao"})
        assert staged.get("ok"), staged
        deadline = time.time() + 30
        while time.time() < deadline and len(seen) < 2:
            for agent in harness.state()["agents"]:
                if agent["bubble_text"]:
                    seen.setdefault(agent["id"], agent["bubble_text"])
            harness.page.wait_for_timeout(300)
    for agent_id, text in seen.items():
        print(f"    {agent_id} 冒泡：{text[:60]}")
    assert len(seen) >= 2, f"expected two speakers to bubble, saw {seen}"
    bubbles = harness.page.locator(".speech-bubble")
    print(f"    DOM 中的气泡节点：{bubbles.count()}")
    return seen


def check_replay(harness: Harness, base: str) -> None:
    print("  /replay/ 双屏回放")
    harness.page.goto(f"{base}/replay/", wait_until="networkidle")
    harness.page.wait_for_selector(".replay-pane", timeout=15000)
    panes = harness.page.locator(".replay-pane").count()
    options = harness.page.locator(".replay-head select").nth(1).locator("option").count()
    print(f"    面板 {panes} 个，可选轨迹 {options} 条")
    assert panes == 2, panes
    if options:
        harness.page.locator(".replay-head button").first.click()
        harness.page.wait_for_timeout(1500)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captions-only", action="store_true")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)

    port = args.port or free_port()
    base = f"http://127.0.0.1:{port}"
    with Server(port), sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=not args.headed,
            args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        harness = Harness(page, base)
        page.goto(f"{base}/3d/", wait_until="networkidle")
        page.wait_for_selector("[data-testid=topbar]", timeout=30000)
        page.wait_for_timeout(2500)
        canvas = page.locator("canvas").count()
        print(f"  /3d/ 已加载，canvas={canvas}，名牌={page.locator('.name-tag').count()}")
        assert canvas >= 1, "no WebGL canvas"

        if args.captions_only:
            run_captions(harness)
        else:
            run_mainline(harness)
            run_side_quest(harness)
            run_captions(harness)
            check_replay(harness, base)

        page.wait_for_timeout(600)
        browser.close()

    if harness.errors:
        print("\n浏览器控制台异常：")
        for error in harness.errors[:20]:
            print("  -", error)
        return 1
    print("\n浏览器端到端全部通过，控制台零报错。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
