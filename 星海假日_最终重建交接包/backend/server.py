"""FastAPI surface: REST for actions, a 0.2 s WebSocket tick for the 3D client, static hosting."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .budget import BudgetExceeded
from .config import ROOT, SHOP_STOCK, TICK_SECONDS, load_llm_config
from .geometry import load_map
from .llm_client import LLMClient
from .persistence import SaveStore
from .world_engine import WorldEngine
from . import world_data

DIST_DIR = ROOT / "frontend-3d" / "dist"


class ChatTarget(BaseModel):
    target_agent_id: str


class ChatRequest(ChatTarget):
    player_message: str
    offered_item_id: str | None = None
    offer_mode: str = "show"
    request_id: str | None = None


class MoveRequest(BaseModel):
    dx: float = 0.0
    dz: float = 0.0
    sprint: bool = False
    hold: bool = False


class NavigateRequest(BaseModel):
    landmark_id: str | None = None
    agent_id: str | None = None
    x: float | None = None
    z: float | None = None


class QuestRequest(BaseModel):
    quest_id: str | None = None
    landmark_id: str | None = None
    request_id: str | None = None


class BuyRequest(BaseModel):
    item_id: str
    request_id: str | None = None


class RoundtableRequest(BaseModel):
    topic_id: str = "weekend_trip_01"
    moderator_mode: str = "policy"
    participants: list[str] | None = None
    request_id: str | None = None


class SpeedRequest(BaseModel):
    speed: float = 1.0


def create_app(slot: str | None = None, seed: int = 42, autosave_every: int = 150) -> FastAPI:
    config = load_llm_config(for_game=True)
    client = LLMClient(config)
    # Only start paid ambient conversations while a game client is connected.
    world = WorldEngine(seed=seed, client=client, enable_encounters=config.is_mock)
    viewers = 0
    store = SaveStore(slot)
    saved = store.load()
    if saved:
        world.load_dict(saved)
        if not config.is_mock and config.max_usd > 0:
            client.ledger.max_usd = config.max_usd

    @asynccontextmanager
    async def lifespan(instance: FastAPI):
        if not config.is_mock:
            world.encounter_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="npc-encounter")
        instance.state.task = asyncio.create_task(_tick_loop(instance, autosave_every))
        try:
            yield
        finally:
            instance.state.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await instance.state.task
            if world.encounter_executor:
                await asyncio.to_thread(world.encounter_executor.shutdown, wait=True, cancel_futures=True)
                world.encounter_executor = None
            client.close()
            if store.persistent:
                store.save(world.to_dict())
            store.close()

    app = FastAPI(title="星海假日 · 跨界万事屋", version="1.0.0", lifespan=lifespan)
    app.state.world = world
    app.state.store = store
    app.state.lock = asyncio.Lock()

    @app.exception_handler(BudgetExceeded)
    async def budget_exceeded(_request, _error) -> JSONResponse:
        return JSONResponse({"detail": "本局在线模型预算已达上限。"}, status_code=429)

    # ----------------------------------------------------------------- reads
    @app.get("/api/map")
    async def get_map() -> dict:
        town = load_map()
        return {
            "width": town.width, "height": town.height, "cell_size": town.cell_size,
            "spawn": list(town.spawn), "grid": town.grid,
            "landmarks": [
                {"id": lm.id, "name": lm.name, "x": lm.x, "z": lm.z, "gx": lm.gx, "gz": lm.gz,
                 "width": lm.width, "height": lm.height, "approach": list(lm.approach),
                 "seats": list(lm.seats)}
                for lm in town.landmarks.values()
            ],
        }

    @app.get("/api/state")
    async def get_state() -> dict:
        return world.snapshot()

    @app.get("/api/briefing")
    async def get_briefing() -> dict:
        return world_data.briefing()

    @app.get("/api/menu")
    async def get_menu() -> dict:
        return world_data.travel_menu()

    @app.get("/api/runtime")
    async def get_runtime() -> dict:
        return {
            "provider": config.provider,
            "model": config.model,
            "condition": world.condition.name,
            "seed": world.seed,
            "slot": slot,
            "persistent": store.persistent,
            "budget": {**client.ledger.summary(), "max_usd": client.ledger.max_usd},
            "shop": SHOP_STOCK,
            "characters": {
                agent_id: {"name": card["name"], "color": card["color"], "title": card["title"],
                           "world_tag": card["world_tag"], "tier": card["tier"]}
                for agent_id, card in world_data.characters().items()
            },
        }

    @app.get("/api/replay/list")
    async def replay_list() -> dict:
        results = ROOT / "results"
        traces = []
        if results.exists():
            for path in sorted(results.rglob("episodes.jsonl"))[:50]:
                traces.append({"path": str(path.relative_to(ROOT)).replace("\\", "/"),
                               "size": path.stat().st_size})
        return {"traces": traces}

    @app.get("/api/replay/load")
    async def replay_load(path: str) -> JSONResponse:
        target = (ROOT / path).resolve()
        if not str(target).startswith(str((ROOT / "results").resolve())) or not target.exists():
            raise HTTPException(status_code=404, detail="trace not found")
        episodes = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
        return JSONResponse({"episodes": episodes})

    # ---------------------------------------------------------------- writes
    @app.post("/api/player/move")
    async def post_move(payload: MoveRequest) -> dict:
        """`hold` latches a direction so the browser only posts on key-state changes."""
        async with app.state.lock:
            if payload.hold:
                world.set_move_input(payload.dx, payload.dz, payload.sprint)
                return {"held": True, "x": world.player.x, "z": world.player.z}
            return world.move_player(payload.dx, payload.dz, payload.sprint)

    @app.post("/api/player/navigate")
    async def post_navigate(payload: NavigateRequest) -> dict:
        async with app.state.lock:
            return world.navigate_player(landmark_id=payload.landmark_id, agent_id=payload.agent_id,
                                         x=payload.x, z=payload.z)

    @app.post("/api/time/speed")
    async def post_speed(payload: SpeedRequest) -> dict:
        world.time_speed = max(0.0, min(20.0, payload.speed))
        return {"speed": world.time_speed}

    @app.post("/api/chat/begin")
    async def post_chat_begin(payload: ChatTarget) -> dict:
        async with app.state.lock:
            result = world.begin_chat(payload.target_agent_id)
        if result.get("error") == "too_far":
            raise HTTPException(status_code=409, detail=result)
        if "error" in result:
            raise HTTPException(status_code=404, detail=result)
        return result

    @app.post("/api/chat")
    async def post_chat(payload: ChatRequest) -> dict:
        async with app.state.lock:
            result = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: world.chat(payload.target_agent_id, payload.player_message,
                                   offered_item_id=payload.offered_item_id, offer_mode=payload.offer_mode),
            )
        if result.get("error") == "too_far":
            raise HTTPException(status_code=409, detail=result)
        return result

    @app.post("/api/companion/end")
    async def end_companion(payload: ChatTarget) -> dict:
        async with app.state.lock:
            return world.end_companion(payload.target_agent_id)

    @app.post("/api/chat/end")
    async def post_chat_end(payload: ChatTarget | None = None) -> dict:
        async with app.state.lock:
            return world.end_chat(payload.target_agent_id if payload else None)

    @app.post("/api/quest/accept")
    async def post_accept(payload: QuestRequest) -> dict:
        async with app.state.lock:
            result = world.quests.accept(payload.quest_id or "", payload.request_id)
        if result.get("error") == "request_id_conflict":
            raise HTTPException(status_code=409, detail=result)
        return result

    @app.post("/api/quest/checkin")
    async def post_checkin(payload: QuestRequest) -> dict:
        async with app.state.lock:
            return world.quests.checkin(payload.landmark_id, payload.request_id)

    @app.post("/api/shop/buy")
    async def post_buy(payload: BuyRequest) -> dict:
        async with app.state.lock:
            result = world.buy(payload.item_id, payload.request_id)
        if result.get("error") == "request_id_conflict":
            raise HTTPException(status_code=409, detail=result)
        return result

    @app.post("/api/roundtable/run")
    async def post_roundtable(payload: RoundtableRequest) -> dict:
        async with app.state.lock:
            result = await asyncio.get_running_loop().run_in_executor(
                None,
                lambda: world.run_roundtable(payload.topic_id, moderator_mode=payload.moderator_mode,
                                             participants=payload.participants, request_id=payload.request_id),
            )
        if result.get("error"):
            raise HTTPException(status_code=result["status_code"], detail=result)
        return result

    @app.post("/api/roundtable/end")
    async def post_roundtable_end() -> dict:
        world.last_roundtable = None
        return {"ok": True}

    @app.post("/api/debug/encounter")
    async def post_debug_encounter(payload: dict) -> dict:
        """Stage an encounter between two residents; used by the demo and the browser test."""
        async with app.state.lock:
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: world.force_encounter(payload.get("speaker", "herta"),
                                                    payload.get("listener", "hutao")))

    @app.post("/api/save")
    async def post_save() -> dict:
        store.save(world.to_dict())
        return {"ok": True, "persistent": store.persistent}

    # ------------------------------------------------------------- websocket
    @app.websocket("/ws/town")
    async def ws_town(socket: WebSocket) -> None:
        nonlocal viewers
        await socket.accept()
        viewers += 1
        world.enable_encounters = True
        try:
            while True:
                await socket.send_json(world.snapshot())
                await asyncio.sleep(TICK_SECONDS)
        except (WebSocketDisconnect, RuntimeError):
            return
        finally:
            viewers -= 1
            world.enable_encounters = config.is_mock or viewers > 0

    # ---------------------------------------------------------------- static
    if DIST_DIR.exists():
        app.mount("/3d", StaticFiles(directory=DIST_DIR, html=True), name="game")
        replay_dir = DIST_DIR / "replay"
        if replay_dir.exists():
            app.mount("/replay", StaticFiles(directory=replay_dir, html=True), name="replay")

        @app.get("/")
        async def root() -> RedirectResponse:
            return RedirectResponse("/3d/")
    else:
        @app.get("/")
        async def root_missing() -> dict:
            return {"message": "frontend-3d/dist 尚未构建，请先运行 npm run build 或 .\\试玩.cmd -Rebuild"}

    @app.get("/favicon.ico", response_model=None)
    async def favicon():
        icon = DIST_DIR / "favicon.svg"
        return FileResponse(icon) if icon.exists() else JSONResponse({}, status_code=404)

    return app


async def _tick_loop(app: FastAPI, autosave_every: int) -> None:
    world: WorldEngine = app.state.world
    store: SaveStore = app.state.store
    while True:
        started = asyncio.get_running_loop().time()
        async with app.state.lock:
            world.step()
            if store.persistent and world.tick % autosave_every == 0:
                store.save(world.to_dict())
        elapsed = asyncio.get_running_loop().time() - started
        await asyncio.sleep(max(0.0, TICK_SECONDS - elapsed))


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Starsea Holiday backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("STARSEA_PORT", "8000")))
    parser.add_argument("--slot", default=os.environ.get("STARSEA_SLOT") or None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    uvicorn.run(create_app(slot=args.slot, seed=args.seed), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
