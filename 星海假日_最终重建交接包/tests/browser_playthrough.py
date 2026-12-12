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
import urllib.request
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
        self.local_api = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.errors: list[str] = []
        self.watch(page)

    def watch(self, page: Page) -> None:
        self.page = page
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
            self.errors.append(f"console.{message.type}: {message.text} at {message.location.get('url', '')}")

    def api(self, path: str, payload: dict | None = None) -> dict:
        # Drive setup through loopback independently of the browser's WebGL frame rate.
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        with self.local_api.open(request, timeout=10) as response:
            return json.load(response)

    def state(self) -> dict:
        return self.api("/api/state")

    def accept(self, quest_id: str) -> None:
        tab = "假日寻访" if quest_id.startswith("S") else "海风圆桌" if quest_id.startswith("Q4") else "万事屋"
        self.page.locator(".quest-board .tab").filter(has_text=tab).click()
        # Bind test targets to stable quest IDs while exercising the visible button.
        card = self.page.locator(f'.quest-card[data-quest-id="{quest_id}"]')
        with self.page.expect_response(lambda r: r.url.endswith("/api/quest/accept")) as receipt:
            card.get_by_role("button", name="接取").click()
        assert receipt.value.json()["ok"], receipt.value.json()

    def walk_to_landmark(self, landmark_id: str) -> None:
        nav = self.api("/api/player/navigate", {"landmark_id": landmark_id})
        assert nav.get("ok"), nav
        if nav["steps"]:
            self._wait_until_still(nav["steps"])

    def buy(self, label: str) -> None:
        self.page.get_by_role("button", name="打开摊位", exact=False).wait_for()
        self.page.keyboard.press("f")
        dialog = self.page.get_by_role("dialog", name="狡兔奇物摊")
        with self.page.expect_response(lambda r: r.url.endswith("/api/shop/buy")) as receipt:
            dialog.get_by_role("button", name=label, exact=False).click()
        assert receipt.value.json()["ok"], receipt.value.json()

    def walk_to_agent(self, agent_id: str, *, wait_for_prompt: bool = False) -> None:
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            state = self.state()
            agent = next(a for a in state["agents"] if a["id"] == agent_id)
            player = state["player"]
            if ((agent["x"] - player["x"]) ** 2 + (agent["z"] - player["z"]) ** 2) ** 0.5 <= 2.2:
                # E selects the nearest resident. Another NPC may cross our path while we approach.
                if not wait_for_prompt or self.page.get_by_text(f"与{agent['name']}对话", exact=False).is_visible():
                    return
            self.api("/api/player/navigate", {"agent_id": agent_id})
            time.sleep(0.35)
        hint = self.page.locator(".hint-bar").all_text_contents()
        raise AssertionError(f"could not reach {agent_id} at {(agent['x'], agent['z'])} "
                             f"from {(player['x'], player['z'])}; interaction hint: {hint}")

    def _wait_until_still(self, steps: int) -> None:
        # One grid cell is 2 m. At 3.6 m/s a long route can exceed twelve seconds.
        deadline = time.monotonic() + 5 + 1.25 * steps
        while time.monotonic() < deadline:
            player = self.state()["player"]
            if not player["moving"] and not player["navigation_target"]:
                return
            self.page.wait_for_timeout(300)
        raise AssertionError(f"player did not finish {steps}-cell route: {player}")

    def show_coffee_to_herta(self) -> dict:
        # Approach via the same nav endpoint, then use the actual chat and inventory controls.
        self.walk_to_agent("herta", wait_for_prompt=True)
        self.page.keyboard.press("e")
        panel = self.page.locator(".dialogue")
        panel.locator(".offer-chip").filter(has_text="冰美式").click()
        panel.get_by_text("仅出示（点此改为赠送）", exact=True).wait_for()
        box = panel.get_by_role("textbox")
        box.fill("我带了冰美式，能把探测仪借我吗？")
        with self.page.expect_response(lambda r: r.url.endswith("/api/chat")) as response:
            box.press("Enter")
        result = response.value.json()
        assert result.get("target") == "detector_device", result
        box.press("Escape")
        panel.wait_for(state="hidden")
        return result

    def say(self, agent_id: str, message: str, **kwargs) -> dict:
        self.walk_to_agent(agent_id)
        reply = self.api("/api/chat", {"target_agent_id": agent_id, "player_message": message, **kwargs})
        self.api("/api/chat/end", {"target_agent_id": agent_id, "player_message": ""})
        print(f"    {agent_id}: {reply.get('speech', '')[:78]}  [{reply.get('action')} {reply.get('target')}]")
        return reply


def run_mainline(harness: Harness) -> None:
    print("  Q1 失落的虚数怀表")
    harness.accept("Q1_find_watch")
    harness.say("zhongli", "刚刚带东西离开的人去了哪里？")
    harness.say("nicole", "你捡到的那枚虚数怀表能还给我吗？")

    print("  Q2 一份合心意的茶点")
    harness.accept("Q2_gift_prep")
    harness.say("zhongli", "您下午茶喜欢什么口味的点心？")
    harness.walk_to_landmark("shop")
    harness.buy("清茶佐餐茶点")
    harness.say("zhongli", "这份茶点送给您。", offered_item_id="tea_snack", offer_mode="gift")

    print("  Q3 借用探测仪")
    harness.accept("Q3_persuade_herta")
    harness.say("herta", "能把跨界探测仪借我用一下吗？")
    harness.walk_to_landmark("shop")
    harness.buy("冰美式")
    harness.show_coffee_to_herta()

    print("  Q4 周末的海风圆桌")
    harness.accept("Q4_weekend_trip")
    harness.walk_to_landmark("cafe")
    harness.page.keyboard.press("g")
    with harness.page.expect_response(lambda r: r.url.endswith("/api/roundtable/run"), timeout=90000) as response:
        harness.page.get_by_role("button", name="标准议题").click()
    result = response.value.json()
    harness.page.locator(".vote-row").first.wait_for()
    harness.page.get_by_role("button", name="关闭", exact=True).click()
    approvals = sum(1 for vote in result["votes"] if vote["approve"])
    print(f"    方案 {result['final_plan']['spot_label']} · 赞成票 {approvals}/4")
    assert approvals == 4, f"expected four approvals, got {approvals}"

    state = harness.state()
    coins = state["player"]["coins"]
    inventory = set(state["player"]["inventory"])
    print(f"    结算：{coins} 币，背包 {sorted(inventory)}")
    assert coins == 690, f"mainline baseline broken: {coins} != 690"
    assert sorted(state["player"]["inventory"]) == ["detector_device", "imaginary_watch"], inventory
    assert all(quest["completed"] for quest in state["quests"]), "a mainline chapter is unfinished"


def run_side_quest(harness: Harness) -> None:
    print("  S2 临时改期的奇物演示（问路 → 签到）")
    harness.accept("S2_event_dispatch")
    reply = harness.say("herta", "下午那场奇物公开演示还在工坊办吗？")
    assert reply["action"] == "point_at", "witness did not point the way"
    harness.walk_to_landmark(reply["target"])
    with harness.page.expect_response(lambda r: r.url.endswith("/api/quest/checkin")) as response:
        harness.page.get_by_role("button", name="签到", exact=False).click()
    result = response.value.json()
    print(f"    签到结果：{json.dumps(result, ensure_ascii=False)}")
    assert result.get("ok"), result
    state = harness.state()
    assert state["player"]["side_quest_coins_earned"] >= 50, state["player"]


def run_captions(harness: Harness) -> dict:
    """Observe rendered head bubbles. An organic encounter may already occupy the single slot."""
    print("  路上偶遇：双人头顶错峰气泡")
    seen: dict[str, str] = {}
    deadline = time.monotonic() + 75
    next_attempt = 0.0
    while time.monotonic() < deadline:
        if time.monotonic() >= next_attempt:
            staged = harness.api("/api/debug/encounter", {"speaker": "herta", "listener": "hutao"})
            if staged.get("ok"):
                print(f"    已触发相遇：{staged['speaker']} → {staged['listener']}")
                next_attempt = deadline
            else:
                assert staged["error"] in {"encounter_busy", "participants_unavailable"}, staged
                next_attempt = time.monotonic() + 3
        bubbles = harness.page.locator(".speech-bubble").evaluate_all(
            "nodes => nodes.map(n => [n.dataset.speaker, n.textContent])")
        for speaker, line in bubbles:
            if speaker and line:
                seen.setdefault(speaker, line)
        if len(seen) >= 2:
            break
        harness.page.wait_for_timeout(240)
    for speaker, line in seen.items():
        print(f"    {speaker} 的头顶气泡：{line[:48]}")
    assert len(seen) >= 2, f"only observed {list(seen)}"
    return seen


def check_replay(harness: Harness, base: str) -> None:
    print("  /replay/ 双屏回放")
    harness.page.goto(f"{base}/replay/", wait_until="networkidle")
    harness.page.wait_for_selector(".replay-pane", timeout=15000)
    panes = harness.page.locator(".replay-pane").count()
    options = harness.page.locator(".replay-head select").nth(1).locator("option").count()
    print(f"    面板 {panes} 个，可选轨迹 {options} 条")
    assert panes == 2 and options > 0, (panes, options)
    harness.page.get_by_role("button", name="播放", exact=True).click()
    harness.page.wait_for_timeout(1500)


def check_controls_and_board(harness: Harness, base: str) -> None:
    page = harness.page
    def move(response):
        return response.url.endswith("/api/player/move") and response.ok

    page.mouse.click(720, 450)
    page.wait_for_function("document.pointerLockElement?.matches('.game-surface')")
    with page.expect_response(move) as walk:
        page.keyboard.down("w")
    assert walk.value.request.post_data_json["dz"] < -0.9
    with page.expect_response(move) as rotate:
        page.mouse.move(980, 450)
    assert abs(rotate.value.request.post_data_json["dx"]) > 0.1
    with page.expect_response(move) as sprint:
        page.mouse.down(button="right")
    assert sprint.value.request.post_data_json["sprint"]
    with page.expect_response(move) as jog:
        page.mouse.up(button="right")
    assert not jog.value.request.post_data_json["sprint"]
    with page.expect_response(move) as alt_stop:
        page.keyboard.down("Alt")
    assert alt_stop.value.request.post_data_json["dx"] == alt_stop.value.request.post_data_json["dz"] == 0
    page.wait_for_function("!document.pointerLockElement && document.querySelector('.game-surface').dataset.capture === 'alt'")
    page.get_by_text("脑内透视台", exact=True).click()
    assert page.locator(".side-panel .tab.active").inner_text() == "脑内透视台"
    page.keyboard.up("w")
    page.keyboard.up("Alt")
    page.wait_for_function("document.pointerLockElement?.matches('.game-surface')")

    # Losing focus while using the HUD cancels the pending return to the game.
    page.keyboard.down("Alt")
    page.wait_for_function("!document.pointerLockElement")
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.keyboard.up("Alt")
    page.wait_for_function("!document.pointerLockElement && document.querySelector('.game-surface').dataset.capture === 'free'")
    page.mouse.click(720, 450)
    page.wait_for_function("document.pointerLockElement?.matches('.game-surface')")
    with page.expect_response(move):
        page.keyboard.down("w")
    with page.expect_response(move) as stop:
        page.keyboard.press("g")
    assert stop.value.request.post_data_json["dx"] == stop.value.request.post_data_json["dz"] == 0
    page.keyboard.up("w")
    page.wait_for_function("!document.pointerLockElement")
    page.keyboard.press("Alt")
    assert page.locator(".game-surface").get_attribute("data-capture") == "free"
    print("  已验证捕获鼠标、旋转、冲刺、Alt 操作面板与恢复、失焦和圆桌停止")
    with page.expect_response(lambda r: r.url.endswith("/api/roundtable/run"), timeout=90000) as response:
        page.get_by_role("button", name="带今日突发状况").click()
    result = response.value.json()
    board = page.get_by_role("complementary", name="帕姆的公共约束小黑板")
    board.get_by_text("试探草案").wait_for()
    board.get_by_text("提交表决的终案").wait_for()

    page.get_by_role("button", name="关闭", exact=True).click()
    harness.walk_to_agent("herta", wait_for_prompt=True)
    with page.expect_response(lambda r: r.url.endswith("/api/chat/begin")) as opened:
        page.keyboard.press("e")
    assert opened.value.ok
    box = page.locator(".dialogue input")
    box.fill("wasd")
    def frame():
        state = harness.state()
        npc = next(a for a in state["agents"] if a["id"] == "herta")
        return state["tick"], state["dialogue_target"], (npc["x"], npc["z"])
    tick, target, coords = frame()
    assert target == "herta"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        later, target, next_coords = frame()
        assert target == "herta" and next_coords == coords
        if later >= tick + 3:
            break
        time.sleep(0.1)
    assert later >= tick + 3
    page.get_by_text("离线对话 · mock", exact=True).wait_for()
    for message in ("我喜欢你", "你认识阮梅吗"):
        box.fill(message)
        with page.expect_response(lambda r: r.url.endswith("/api/chat")) as receipt:
            box.press("Enter")
        answer = receipt.value.json()
        assert answer["agent_id"] == "herta" and answer["action"] == "none", answer
        assert answer["inspector_debug"]["provider"] == "mock"
        speech = answer["speech"]
        page.locator(".dialogue .speech").filter(has_text=speech).wait_for()
        if message == "我喜欢你":
            assert speech and "样本柜" not in speech and "这阵子我更在意" not in speech
            assert not answer["inspector_debug"]["scratchpad_applied"].get("preferences")
        else:
            assert "认识" in speech and "阮梅" in speech.replace("·", "") and "模拟宇宙" in speech
        print(f"    大黑塔 / {message} → {speech}")
    page.locator(".quick-row").get_by_text("带我去观海木栈道吧", exact=True).click()
    with page.expect_response(lambda r: r.url.endswith("/api/chat")) as receipt:
        box.press("Enter")
    invite = receipt.value.json()
    assert (invite["action"], invite["target"]) == ("follow_player", "bench")
    page.get_by_text("已约好同行", exact=False).wait_for()
    with page.expect_response(lambda r: r.url.endswith("/api/chat/end")):
        box.press("Escape")
    assert harness.state()["dialogue_target"] is None
    with page.expect_response(lambda r: r.url.endswith("/api/companion/end")):
        page.get_by_role("button", name="结束同行").click()
    assert harness.state()["companion"] is None

    # Replay the actual result, next to a legacy trace with no board.
    episode = {**result, "condition": "policy", "scenario_id": "dynamic", "seed": 42, "exp_id": "B"}
    legacy = {key: value for key, value in episode.items() if key != "blackboard_history"}
    replay_page = page.context.new_page()
    harness.watch(replay_page)
    page.close()
    page = replay_page
    board = page.get_by_role("complementary", name="帕姆的公共约束小黑板")
    page.route("**/api/replay/list", lambda route: route.fulfill(json={"traces": [{"path": "browser", "size": 2}]}))
    page.route("**/api/replay/load?*", lambda route: route.fulfill(json={"episodes": [episode, legacy]}))
    page.goto(f"{base}/replay/", wait_until="domcontentloaded", timeout=90000)
    page.wait_for_function("document.querySelectorAll('.replay-head select')[1]?.options.length === 2")
    next_step = page.get_by_role("button", name="下一步")
    first_board_index = next(i for i, row in enumerate(result["turns"]) if row["turn"] >= 1)
    for _ in range(first_board_index):
        next_step.click()
    board.wait_for()
    assert board.count() == 1
    assert not board.get_by_text("试探草案").count()
    for _ in range(first_board_index, len(result["turns"]) - 1):
        next_step.click()
    board.get_by_text("提交表决的终案").wait_for()
    print("  鼠标捕获、视角相对移动、右键快跑、圆桌停止移动、黑板与旧版回放验证通过")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--browser-channel", help="For example chrome or msedge when using a system browser")
    parser.add_argument("--captions-only", action="store_true")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)

    port = args.port or free_port()
    base = f"http://127.0.0.1:{port}"
    with Server(port), sync_playwright() as playwright:
        # Use the desktop GPU on Windows; forcing SwiftShader can starve the 5 Hz test server.
        renderer = ["--enable-gpu", "--use-gl=angle", "--use-angle=d3d11"] if sys.platform == "win32" else ["--use-gl=swiftshader"]
        browser = playwright.chromium.launch(
            headless=not args.headed, channel=args.browser_channel,
            args=[*renderer, "--enable-unsafe-swiftshader", "--disable-dev-shm-usage"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        harness = Harness(page, base)
        page.goto(f"{base}/3d/", wait_until="networkidle")
        page.wait_for_selector("[data-testid=topbar]", timeout=30000)
        page.wait_for_function("""() => {
            const loaded = performance.getEntriesByType('resource').filter(e => e.responseEnd > 0);
            return ['pompom', 'bangboo', 'player'].every(id =>
                loaded.some(e => e.name.endsWith('/models/characters/' + id + '.glb')))
                && document.querySelectorAll('.name-tag').length === 7;
        }""", timeout=60000)
        canvas = page.locator("canvas").count()
        print(f"  /3d/ 已加载，canvas={canvas}，名牌={page.locator('.name-tag').count()}")
        assert canvas >= 1, "no WebGL canvas"

        if args.controls_only:
            try:
                check_controls_and_board(harness, base)
            except Exception:
                print("页面异常", harness.errors[:15])
                raise
        elif args.captions_only:
            run_captions(harness)
        else:
            run_mainline(harness)
            run_side_quest(harness)
            run_captions(harness)
            check_replay(harness, base)

        harness.page.wait_for_timeout(600)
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
