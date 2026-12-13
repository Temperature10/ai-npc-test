"""Read the released C18 round-two exhibit, never the private runs or a model."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from fastapi import HTTPException

from ..config import ROOT

PUBLIC = ROOT / "data/replays/council.json"
BLOCKED = re.compile(r"sk-[A-Za-z0-9_-]{16,}|Bearer\s+\S+|private-map|scratchpad_patch|input_sha256|prior_sha256", re.I)
SEATS = {"钟离", "大黑塔", "妮可", "砂金", "胡桃"}


def _text(s):
    if not isinstance(s, str) or BLOCKED.search(s):
        raise ValueError("Unsafe public field")
    return s


def _plan(data):
    return dict(parts=[_text(v) for v in data["parts"]], cost=data["cost"],
                legal=data["legal"], feasible=data["feasible"],
                violations={_text(k): [_text(x) for x in v] for k, v in data["violations"].items() if k in SEATS})


def _line(row):
    return {k: _text(row[k]) for k in ("index", "speaker", "text")}


def public_scene(scene):
    # Explicit projections at every depth. In particular there are no individual ballots.
    arms = {}
    for key in ("M0", "M1", "M2"):
        source = scene["arms"][key]
        result = source["result"]
        frames = [dict(_line(f), status=_text(f["status"])) for f in source["frames"]]
        arms[key] = dict(frames=frames, result=dict(_plan(result), yes=result["yes"],
                         valid_votes=result["valid_votes"], fallback=result["fallback"]),
                         first=_text(result.get("first") or ""))
    return dict(id=_text(scene["id"]), title=_text(scene["title"]), notice=_text(scene["notice"]),
                posts=[_line(p) for p in scene["posts"]], target=_text(scene.get("target") or ""),
                initial=_plan(scene["initial"]), arms=arms, fault=scene["fault"])


@lru_cache(maxsize=1)
def read_archive():
    try:
        rows = json.loads(PUBLIC.read_text(encoding="utf-8"))
        return {row["id"]: public_scene(row) for row in rows}
    except (OSError, KeyError, IndexError, ValueError, TypeError) as exc:
        raise HTTPException(503, "本机的 C18 第二轮公开回放暂不可用") from exc


def archive_index():
    return [{"id": item["id"], "title": item["title"]} for item in read_archive().values()]


def archive_scene(scene_id: str):
    scene = read_archive().get(scene_id)
    if scene is None:
        raise HTTPException(404, "找不到这场公开回放")
    return scene
