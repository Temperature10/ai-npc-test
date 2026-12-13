"""A cancellable public view of the game council, using the original client and ballot."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from ..budget import BudgetExceeded
from ..roundtable import enumerate_plans
from .council import HarborBoard, HarborCouncil, INITIAL, speak_terms


class Stopped(Exception):
    pass


class Feed:
    """The worker stays under the session lock even if the HTTP reader has left."""
    def __init__(self, request_id, client):
        self.request_id = request_id
        self.client = client
        self.provider = client.provider
        self.loop = asyncio.get_running_loop()
        self.events = asyncio.Queue()
        self.stop = threading.Event()
        self.received = 0
        self.deadline = time.monotonic() + 135

    def check(self):
        if self.stop.is_set() or time.monotonic() > self.deadline:
            raise Stopped()

    def publish(self, event):
        self.check()
        self.loop.call_soon_threadsafe(self.events.put_nowait, event)
        # Let the offline actors take turns. No delay in front of the online client.
        if self.provider == "mock":
            self.stop.wait(.32 if event["kind"] == "ballot" else 1.08)
            self.check()

    def complete(self, payload, *, kind):
        self.check()
        response = self.client.complete(payload, kind=kind)
        self.check()
        if kind == "roundtable_vote":
            self.received += 1
            self.publish({"kind": "ballot", "received": self.received})
        return response


def public_plan(board, plan):
    info = board.public_details(plan)
    tags = set(info["tags"])
    concerns = []
    if board.max_budget is not None and info["per_person_cost"] > board.max_budget:
        concerns.append(f"人均超过 {board.max_budget} 币")
    if board.min_quality is not None and info["quality"] < board.min_quality:
        concerns.append(f"档次低于 {board.min_quality} 档")
    for tag in sorted(board.forbid_tags & tags):
        concerns.append(speak_terms("忌讳标签 " + tag).removeprefix("我"))
    for group in board.required_groups:
        if not tags.intersection(group):
            concerns.append(speak_terms("需要包含 " + "/".join(group)))
    return {"parts": [info[k] for k in ("spot_label", "budget_label", "activity_label")],
            "cost": info["per_person_cost"], "concerns": concerns}


class LiveCouncil(HarborCouncil):
    """A second reader of the public transcript. It cannot affect prompts or the checker."""
    def __init__(self, feed, condition):
        super().__init__(feed, condition)
        self.board = HarborBoard()
        self.draft = INITIAL

    def _append(self, transcript, turns, speaker_id, name, speech, turn_index, role_type):
        super()._append(transcript, turns, speaker_id, name, speech, turn_index, role_type)
        if role_type == "participant":
            self.board.observe(transcript[-1], turn_index)
        elif role_type == "proposal":
            # Match only the enum labels published by Roundtable._finalize.
            for choice in enumerate_plans():
                details = self.board.public_details(choice)
                if " + ".join(details[k] for k in ("spot_label", "budget_label", "activity_label")) in speech:
                    self.draft = choice
                    break
        self.client.publish({"kind": "line", "line": turns[-1], "plan": public_plan(self.board, self.draft)})


def public_report(report):
    # Four-seat gameplay already publishes individual closing statements. Do not
    # return hidden incident knowledge, prompt inputs, hashes or raw model output.
    keep = ("round_id", "seed", "provider", "context", "moderator_mode", "total_degraded", "turns")
    data = {k: report[k] for k in keep}
    data["metrics"] = {k: report["metrics"][k] for k in (
        "candidate_count", "moderator_interventions", "participation_entropy",
        "all_approve", "macro_pass", "proposal_fallback")}
    for k in ("suggestion", "final_plan"):
        data[k] = report[k] and {field: report[k][field] for field in (
            "spot_label", "budget_label", "activity_label", "per_person_cost")}
    data["votes"] = [dict(name=v["name"], agent_id=v["agent_id"], approve=v["approve"],
                          model_approve=v["model_approve"], reason=v["reason"],
                          issue=speak_terms(v["violated_constraint"]), degraded=v["degraded"])
                     for v in report["votes"]]
    if "review" in report:
        review = report["review"]
        data["review"] = {"passed": review["passed"], "votes": [
            {k: v[k] for k in ("name", "approve", "reason", "degraded")} for v in review["votes"]]}
    return data


async def _produce(session, payload, feed):
    answer = {"kind": "error", "message": "圆桌未完成，请稍后再试。"}
    try:
        async with session.lock:
            session.last = time.monotonic()
            feed.check()
            response = await asyncio.to_thread(session.apply, payload, feed)
            answer = {"kind": "result", "report": public_report(response["council"])}
    except Stopped:
        answer["message"] = "讨论已取消或超时。"
    except BudgetExceeded:
        answer["message"] = "到达本次服务的模型预算上限。"
    except ValueError as exc:
        answer["message"] = str(exc)
    except Exception as exc:
        # Keep provider exceptions and request contents out of the browser and logs.
        logging.getLogger(__name__).warning("Council worker stopped (%s)", type(exc).__name__)
    finally:
        if payload.request_id not in session.receipts:
            session.interrupted.add(payload.request_id)
        session.discussion = None
        feed.events.put_nowait(answer)


def stream_council(session, payload):
    if payload.kind not in ("council", "reconsider"):
        raise HTTPException(400, "请选择圆桌或复议")
    if session.discussion is not None:
        raise HTTPException(409, "上一场讨论还在收尾，请稍后重试。")
    if payload.request_id in session.interrupted:
        raise HTTPException(409, "这次请求已中止，请重新发起。")
    feed = session.discussion = Feed(payload.request_id, session.world.client)
    feed.worker = asyncio.create_task(_produce(session, payload, feed))

    async def chunks():
        try:
            while True:
                event = await feed.events.get()
                yield json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
                if event["kind"] in ("result", "error"):
                    break
        finally:
            feed.stop.set()

    return StreamingResponse(chunks(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
