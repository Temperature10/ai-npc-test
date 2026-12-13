"""One-metre OSM coordinates. The island still owns its 30x30 transforms."""
from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache

from .. import world_data
from ..config import ROOT
from ..navigation import astar

Cell = tuple[int, int]
MAP_FILE = ROOT / "data" / "harbor" / "map_grid.json"
# No coordinates or duplicate place labels here. All anchors come from the OSM export.
POSTS = {
    "pompom": ("agency", "登记委托", "fountain"),
    "hutao": ("fountain", "整理海边活动名单", "bench"),
    "herta": ("workshop", "校准仪器", "pier"),
    "zhongli": ("cafe", "品茶看海", "bench"),
    "aventurine": ("pier", "核对往返船票", "cafe"),
    "nicole": ("bench", "清点沿海货单", "shop"),
    "bangboo": ("shop", "照看货架", "shop"),
}
SERVICES = {
    "agency": ("承接委托与查看通知", ["联络站", "万事屋", "公告", "委托"]),
    "fountain": ("广场会合与问讯", ["喷泉", "广场"]),
    "workshop": ("校准研究设备", ["工坊", "实验台", "设备"]),
    "cafe": ("供应茶饮与餐食", ["茶座", "茶馆", "喝茶", "吃饭"]),
    "bench": ("海景长椅与休息区", ["木栈道", "栈道", "长椅", "休息", "睡觉"]),
    "shop": ("购买点心与咖啡", ["奇物摊", "点心", "买咖啡", "茶点", "商店"]),
    "pier": ("轮渡与客船出发处", ["码头", "客运码头", "乘船", "轮渡", "船票"]),
}


class HarborMap:
    def __init__(self):
        raw = MAP_FILE.read_bytes()
        self.sha = hashlib.sha256(raw).hexdigest()
        self.data = json.loads(raw)
        self.points = {k: (p["x"], p["z"]) for k, p in self.data["landmarks"].items()}
        x0, z0, _, _ = self.data["bounds"]
        self.cells = frozenset((x0 + x, z0 + z) for z, row in enumerate(self.data["grid"])
                               for x, cell in enumerate(row) if cell == ".")
        if (self.data["cell_metres"] != 1 or self.points.keys() != SERVICES.keys()
                or not set(self.points.values()) <= self.cells
                or set(POSTS) != set(world_data.CHARACTER_ORDER)):
            raise ValueError("风帆港坐标、居民或地标与导览手册不一致")

    def name(self, place: str) -> str:
        return self.data["landmarks"][place]["name"]

    def label(self, place: str) -> str:
        return f"{self.name(place)} ({place})"

    def walkable(self, x: int, z: int) -> bool:
        return (x, z) in self.cells

    def nearest_walkable(self, x: int, z: int) -> Cell:
        # External targets must already be valid. No teleport through sea or buildings.
        if (x, z) not in self.cells:
            raise ValueError("目的地不在步行区域")
        return x, z

    @lru_cache(maxsize=768)
    def route(self, start: Cell, goal: Cell) -> tuple[Cell, ...]:
        if start not in self.cells or goal not in self.cells:
            return ()
        return tuple(astar(self, start, goal))

    def near(self, cell: Cell, radius: float = 2.5) -> str:
        return next((k for k, p in self.points.items() if math.dist(cell, p) <= radius), "")

    def neighbor(self, cell: Cell, distance: int = 1) -> Cell:
        x, z = cell
        for d in range(distance, 0, -1):
            for dx, dz in ((d, 0), (-d, 0), (0, d), (0, -d)):
                dest = (x + dx, z + dz)
                if dest in self.cells and len(self.route(cell, dest)) == d + 1:
                    return dest
        return cell

    @lru_cache(maxsize=16)
    def standing_spots(self, place: str) -> tuple[Cell, ...]:
        """Distinct reachable posts in interaction range. Leave the anchor for visitors."""
        x, z = self.points[place]
        offsets = ((2, 0), (-2, 0), (0, 2), (0, -2), (1, 1), (-1, -1), (1, -1), (-1, 1),
                   (1, 0), (-1, 0), (0, 1), (0, -1), (2, 1), (-2, 1), (2, -1), (-2, -1),
                   (1, 2), (-1, 2), (1, -2), (-1, -2))
        return tuple((x + dx, z + dz) for dx, dz in offsets
                     if len(self.route((x, z), (x + dx, z + dz))) == abs(dx) + abs(dz) + 1)

    def briefing(self, *, untimed=False) -> dict:
        sites = []
        for place, (service, aliases) in SERVICES.items():
            nearest = min((key for key in self.points if key != place),
                          key=lambda k: len(self.route(self.points[place], self.points[k])))
            metres = len(self.route(self.points[place], self.points[nearest])) - 1
            if metres < 0:
                raise ValueError(f"Unreachable {place}")
            sites.append({"id": place, "name": self.name(place), "zone": "风帆港",
                          "services": service, "keywords": aliases,
                          "adjacent_routes": [f"距{self.name(nearest)}步行约 {metres} 米"]})
        people = [{"id": who, "name": world_data.display_name(who), "usual_landmark": place,
                   "usual_landmark_name": self.name(place), "note": activity}
                  for who, (place, activity, _) in POSTS.items()]
        # The frozen evaluation fixtures retain their printed timetable. Free play
        # has the same venues and hosts, without an appointment or deadline.
        events = [{"event_id": key, "title": title, "host": host, "default_landmark": place,
                   "default_time": "" if untimed else hour, "default_landmark_name": self.name(place),
                   "note": "随时可办，地点以本人收到的通知为准" if untimed else "当天地点以本人收到的通知为准"}
                  for key, title, host, place, hour in [
                      ("demo", "奇物演示", "pompom", "workshop", "14:00"),
                      ("meeting", "海边集合", "hutao", "bench", "16:00")]]
        return {"player_role": "风帆港万事屋的联络官", "landmarks": sites, "residents": people,
                "scheduled_events": events, "info_hub": {"landmark": "agency",
                "landmark_name": self.name("agency"), "note": "提供主办人和原定安排"}}


@lru_cache(maxsize=1)
def harbor() -> HarborMap:
    return HarborMap()
