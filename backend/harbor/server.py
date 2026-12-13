"""Private local FastAPI server for the new scene. There is no implicit .env loading."""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from ..budget import BudgetExceeded
from ..config import ROOT, LLMConfig, LLM_TIMEOUT_SECONDS, load_llm_config
from ..llm_client import LLMClient
from .council import HarborCouncil
from .council_archive import archive_index, archive_scene
from .council_stream import Feed, LiveCouncil, stream_council
from . import embedding
from .map import POSTS, harbor
from .motion import MOVEMENT_VERSION
from .solids import furniture, surface
from .quests import TITLES
from .street import StreetDirector
from . import rides
from .world import HarborWorld, MOTION_STEP, MOTION_STEPS
from .play_world import PlayWorld

DIST = ROOT / "frontend-3d" / "dist"
MAX_SESSIONS = 24
HARBOR_CONTRACT = "hybrid-v3"


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seed: int = Field(42, ge=0, le=999999)
    ranker: Literal["hybrid", "adaptive", "smallville", "recent", "town"] = "hybrid"


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    kind: Literal["move", "navigate", "stop", "sit", "focus", "talk", "quest", "interact", "notice",
                  "ride", "board", "drive", "relay_ride", "leave_ride", "cancel_ride",
                  "end_walk", "borrow", "return", "buy", "council", "reconsider", "frequency",
                  "sample", "analyze", "escort", "guarantee", "revoke", "trial", "measure"]
    request_id: str = Field(min_length=1, max_length=70, pattern=r"^[a-zA-Z0-9_-]+$")
    target: str = Field("", max_length=32)
    message: str = Field("", max_length=300)
    dx: float = Field(0, ge=-1, le=1)
    dz: float = Field(0, ge=-1, le=1)
    sprint: bool = False
    brake: bool = False
    guest: str = Field("", max_length=32)
    trip: str = Field("", max_length=70)
    ticket: str = Field("", max_length=96)
    mode: Literal["none", "rule", "policy"] = "policy"
    context: Literal["witness", "withheld", "relay", "dry"] = "witness"
    frequency: Literal["off", "slow", "normal"] = "normal"


INVESTIGATION = frozenset({"sample", "analyze", "escort", "guarantee", "revoke", "trial", "measure"})
EXCHANGES = INVESTIGATION | {"borrow", "return", "buy"}


class Session:
    def __init__(self, world: HarborWorld, director: StreetDirector | None = None):
        self.world = world
        self.lock = asyncio.Lock()
        self.connected = 0
        self.visible = 0
        self.director = director
        self.frequency = "normal"
        self.streams = set()
        self.last = time.monotonic()
        self.history = OrderedDict()
        self.receipts = {}
        self.sequence = 0
        self.latest = None
        self.discussion: Feed | None = None
        self.interrupted: set[str] = set()

    def apply(self, req: Command, feed: Feed | None = None) -> dict:
        """Idempotent financial receipts survive the bounded response cache."""
        if req.request_id in self.interrupted:
            raise ValueError("这次请求已中止，请重新发起。")
        cached = self.receipts.get(req.request_id) or self.history.get(req.request_id)
        if cached:
            if cached[0] != req:
                raise ValueError("请求编号重复，内容不一致")
            return cached[1]
        w, target, kind = self.world, req.target, req.kind
        response = {}
        rental = getattr(w, "ride", None)
        if kind == "stop" and req.trip and (not rental or rental.key != req.trip):
            raise ValueError("这段行程已结束。")
        if rental:
            rides.check_action(w, kind, target)
        if kind in rides.COMMANDS:
            if not isinstance(w, PlayWorld):
                raise ValueError("请在风帆港试玩中使用车船。")
            response = rides.execute(w, req)
        elif kind == "frequency":
            self.frequency = req.frequency
            if self.director and self.frequency == "off":
                self.director.interrupt(self)
            if not self.director:
                w.allow_encounters = self.frequency != "off"
                if not w.allow_encounters and w.encounter:
                    w.end_encounter("interrupted")
        elif kind == "move":
            w.move(req.dx, req.dz, req.sprint)
        elif kind == "navigate":
            w.navigate(target)
        elif kind == "stop":
            w.stop()
        elif kind == "sit":
            w.sit(target)
        elif kind == "focus":
            w.focus(target)
        elif kind == "talk":
            if target != w.chatting:
                raise ValueError("请先与这位居民开始对话")
            response["reply"] = w.talk(target, req.message)
        elif kind == "quest":
            if target not in TITLES:
                raise ValueError("未知委托")
            w.stop()
            w.active = target
        elif kind == "interact":
            w.stop()
            response["text"] = w.interact()
        elif kind == "notice":
            response["text"] = w.deliver()
        elif kind == "end_walk":
            w.end_walk()
        elif kind in EXCHANGES:
            if kind in INVESTIGATION and not target:
                raise ValueError("请重新打开背包，确认最新的调查条件。")
            response["text"] = w.exchange(kind, target)
        elif kind == "council":
            w.stop()
            council = LiveCouncil(feed, w.brain.condition) if feed else HarborCouncil(w.client, w.brain.condition)
            result = council.discuss(w.seed, req.mode, req.context)
            if feed:
                feed.check()
            w.log("council", "海风圆桌已结束，四位旅客分别提交了选票。")
            self.latest = {**result, "round_id": uuid.uuid4().hex}
            response["council"] = self.latest
        elif kind == "reconsider":
            if not self.latest or target != self.latest["round_id"] or "review" in self.latest:
                raise ValueError("请在最新一场讨论中发起一次复议")
            council = HarborCouncil(feed or w.client, w.brain.condition)
            review = council.reconsider(self.latest)
            if feed:
                feed.check()
            self.latest = {**self.latest, "review": review}
            response["council"] = self.latest
            w.log("council", "备选方案已单独复议。原始选票继续保留。")
        self.sequence += 1
        response["sequence"] = self.sequence
        if "ride_event" in response or kind in EXCHANGES or kind in ("council", "reconsider", "talk", "interact"):
            self.receipts[req.request_id] = (req, response)
        else:
            self.history[req.request_id] = (req, response)
            if len(self.history) > 128:
                self.history.popitem(last=False)
        return response

    def snapshot(self):
        return {**self.world.view(), "sequence": self.sequence, **live_details(self.world.client),
                **({"street": self.director.view(self)} if self.director else {})}

    def advance(self, now):
        w = self.world
        moving = w.player.moving
        if self.director and (w.motion_tick + 1) % MOTION_STEPS == 0:
            self.director.advance(self, now)
        full = w.motion_step()
        if full and self.director:
            self.director.dispatch(self, now)
        elif (full and w.adaptive and self.visible and self.frequency != "off"
              and not w.chatting and not w.encounter and w.tick % 10 == 0):
            # Offline play uses the same first-hand evidence and arrival checks.
            StreetDirector.local_plan(w)
        if full or moving or w.player.moving:
            for ready in self.streams:
                ready.set()

    def update(self, last_tick):
        w = self.world
        if w.tick != last_tick:
            return self.snapshot()
        return {"kind": "motion", "sequence": self.sequence, "motion_tick": w.motion_tick,
                "tick": w.tick, "player": w.player_view()}


def live_details(client: LLMClient):
    """Only public model and service-wide usage, never the configuration or chat history."""
    if client.config.is_mock:
        return {}
    return {"model": client.config.model, "quest_timing": "untimed", "budget": {
        "max_usd": client.ledger.max_usd,
        "estimated_usd": round(client.ledger.total_usd, 6),
        "external_calls": client.ledger.external_calls,
        "mock_calls": client.ledger.mock_calls,
    }}


def create_app(config: LLMConfig | None = None):
    client = LLMClient(config or LLMConfig())
    director = StreetDirector(client) if client.provider == "deepseek" else None
    sessions: OrderedDict[str, Session] = OrderedDict()

    @asynccontextmanager
    async def lifespan(_app):
        async def run():
            deadline = time.monotonic()
            while True:
                deadline += MOTION_STEP
                await asyncio.sleep(max(0, deadline - time.monotonic()))
                now = time.monotonic()
                if now - deadline > MOTION_STEP:
                    deadline = now
                for key, session in list(sessions.items()):
                    if session.lock.locked():
                        continue
                    if session.connected:
                        session.advance(now)
                    elif now - session.last > 1800:
                        sessions.pop(key, None)
        clock = asyncio.create_task(run())
        try:
            yield
        finally:
            clock.cancel()
            await asyncio.gather(clock, return_exceptions=True)
            if director and director.task:
                await asyncio.gather(director.task, return_exceptions=True)
            client.close()

    app = FastAPI(title="星海假日 · 风帆港", lifespan=lifespan)
    app.state.sessions = sessions

    @app.get("/api/harbor/health")
    def health(details: bool = False):
        status = {"app": "starsea-harbor", "provider": client.provider, **live_details(client)}
        if details or not client.config.is_mock:
            status["contract"] = HARBOR_CONTRACT
        if not client.config.is_mock:
            status["movement"] = MOVEMENT_VERSION
            status["seating"] = "harbor-v1"
        return status

    @app.get("/api/harbor/development")
    def development():
        # Fixed public development examples only. Never expose active sessions or holdout.
        path = ROOT / "data/replays/viewer.json"
        if not path.exists():
            raise HTTPException(404, "本机没有开发回放")
        return FileResponse(path, media_type="application/json")

    @app.get("/api/harbor/map")
    def get_map():
        return {**harbor().data, "sha256": harbor().sha, "furniture": furniture(),
                "collision": surface().view(),
                "posts": {k: v[0] for k, v in POSTS.items()}}

    @app.post("/api/harbor/session")
    async def start(payload: Start):
        if payload.ranker == "hybrid":
            # Load weights off the event loop before the first world snapshot.
            await asyncio.to_thread(embedding.get_encoder)
        if len(sessions) >= MAX_SESSIONS:
            old = next((k for k, v in sessions.items() if not v.connected and not v.lock.locked()), None)
            if old is None:
                raise HTTPException(429, "正在试玩的窗口过多")
            del sessions[old]
        key = uuid.uuid4().hex
        session = Session(PlayWorld(seed=payload.seed, ranker=payload.ranker, client=client), director)
        sessions[key] = session
        return {"token": key, "state": session.snapshot()}

    app.get("/api/harbor/council/archive")(archive_index)
    app.get("/api/harbor/council/archive/{scene_id}")(archive_scene)

    @app.post("/api/harbor/{token}/council")
    async def discussion(token: str, payload: Command):
        session = sessions.get(token)
        if session is None:
            raise HTTPException(404, "临时试玩已结束，请刷新网页")
        return stream_council(session, payload)

    @app.delete("/api/harbor/{token}/council/{request_id}")
    async def stop_discussion(token: str, request_id: str):
        session = sessions.get(token)
        if session and session.discussion and session.discussion.request_id == request_id:
            session.discussion.stop.set()
        return {"ok": True}

    @app.post("/api/harbor/{token}/action")
    async def command(token: str, payload: Command):
        session = sessions.get(token)
        if session is None:
            raise HTTPException(404, "临时试玩已结束，请刷新网页")
        if session.discussion and payload.kind in ("council", "reconsider"):
            raise HTTPException(409, "已有讨论正在进行。")
        async with session.lock:
            session.last = time.monotonic()
            try:
                if payload.kind in ("talk", "council", "interact", "reconsider"):
                    response = await asyncio.to_thread(session.apply, payload)
                else:
                    response = session.apply(payload)
            except BudgetExceeded:
                raise HTTPException(409, "到达本次服务的模型预算上限") from None
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            return {**response, "state": session.snapshot()}

    @app.websocket("/ws/harbor/{token}")
    async def stream(socket: WebSocket, token: str):
        session = sessions.get(token)
        if session is None:
            await socket.close(code=1008)
            return
        await socket.accept()
        session.connected += 1
        ready = asyncio.Event()
        ready.set()
        session.streams.add(ready)
        foreground = False

        async def watch_close():
            nonlocal foreground
            while True:
                event = await socket.receive()
                if event["type"] == "websocket.disconnect":
                    return
                value = event.get("text", "")
                if not value or len(value) > 128:
                    continue
                try:
                    message = json.loads(value)
                except ValueError:
                    continue
                if (isinstance(message, dict) and message.get("kind") == "visibility"
                        and isinstance(message.get("visible"), bool) and message["visible"] != foreground):
                    foreground = message["visible"]
                    session.visible += 1 if foreground else -1
                    if foreground:
                        session.last = time.monotonic()
                    elif not session.visible:
                        async with session.lock:
                            if getattr(session.world, "ride", None) and session.world.ride.active:
                                session.world.ride.halt()
                            if director:
                                director.interrupt(session)

        # A tab that disappears may leave send() silently succeeding on Windows.
        # Read the ASGI close event as well so the clock and resident lock are released.
        closing = asyncio.create_task(watch_close())
        closing.add_done_callback(lambda _: ready.set())
        previous = -1
        try:
            while not closing.done():
                await ready.wait()
                if closing.done():
                    break
                ready.clear()
                async with session.lock:
                    view = session.update(previous)
                    previous = view["tick"]
                await socket.send_json(view)
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
        finally:
            closing.cancel()
            session.streams.discard(ready)
            if foreground:
                session.visible -= 1
            session.connected -= 1
            session.last = time.monotonic()
            if not session.visible:
                async with session.lock:
                    if director and not session.visible:
                        director.interrupt(session)
                    if not session.connected:
                        session.world.stop()
                        session.world.focus("")
            await asyncio.gather(closing, return_exceptions=True)

    @app.get("/")
    def entry():
        return RedirectResponse("/3d/harbor/")

    if DIST.is_dir():
        app.mount("/3d", StaticFiles(directory=DIST, html=True), name="client")
    return app


def serve_local(app: FastAPI, port: int):
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False,
                                           timeout_graceful_shutdown=6))
    try:
        if sys.platform == "win32" and sys.version_info >= (3, 11):
            # On Windows a reset during browser reload can leave the proactor transport
            # waiting for a lost socket. This is a small, sockets-only local service.
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                runner.run(server.serve())
        else:
            server.run()
    except KeyboardInterrupt:
        pass


def live_config(max_usd=None) -> LLMConfig:
    try:
        cfg = load_llm_config(for_game=True)
    except (OSError, ValueError):
        raise ValueError("无法读取本机 .env.play 或私密密钥文件，请检查路径与格式。") from None
    if max_usd is not None:
        cfg.max_usd = max_usd
    if not math.isfinite(cfg.max_usd) or cfg.max_usd <= 0:
        raise ValueError("在线试玩需要在 .env.play 设置正数 LLM_MAX_USD 或明确指定 --max-usd。")
    if (cfg.is_mock or not cfg.api_key or not cfg.model or not cfg.base_url
            or not all(math.isfinite(price) and price > 0 for price in
                       (cfg.input_usd_per_million, cfg.output_usd_per_million))):
        raise ValueError("请检查 .env.play 的平台、模型、密钥和计费设置。未切换到离线模式。")
    if cfg.provider == "deepseek" and cfg.base_url not in ("https://api.deepseek.com", "https://api.deepseek.com/v1"):
        raise ValueError("风帆港的 DeepSeek 模式仅连接官方 API 地址。")
    cfg.timeout_seconds = LLM_TIMEOUT_SECONDS
    return cfg


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8148)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-usd", type=float, default=0.)
    args = parser.parse_args()
    if not (DIST / "harbor" / "index.html").exists():
        parser.error("请先在 frontend-3d 执行 npm run build")
    try:
        config = live_config(args.max_usd) if args.live else LLMConfig()
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Windward Harbor / {config.provider} / http://127.0.0.1:{args.port}/3d/harbor/", flush=True)
    serve_local(create_app(config), args.port)


if __name__ == "__main__":
    main()
