"""Convert a local OSM XML extract to the public, attribution-bearing C1 map.

The XML can contain contributor metadata. Only publish the derived game data.
"""
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
BOX = "9.2058,44.3008,9.2145,44.3058"
SOURCE = "https://api.openstreetmap.org/api/0.6/map?bbox=" + BOX
BOUNDS = [-207, -122, 175, 165]
ORIGIN = [9.2100, 44.3032]
M = 6371000 * math.pi / 180
LANDMARKS = [
    ("agency", "万事屋联络站", -31, 13), ("fountain", "海星喷泉", -32, -25),
    ("shop", "奇物摊", -141, -55), ("workshop", "科研工坊", -44, -55),
    ("cafe", "露台茶座", 73, -1), ("bench", "观海木栈道", 110, 143),
    ("pier", "客运码头", 37, 66)
]


def inside(x, z, polygon):
    odd = False
    a, b = polygon[-1]
    for c, d in polygon:
        if (b > z) != (d > z) and x < a + (z - b) * (c - a) / (d - b):
            odd = not odd
        a, b = c, d
    return odd


def cells(polygon):
    xs, zs = zip(*polygon)
    for z in range(math.floor(min(zs)), math.ceil(max(zs)) + 1):
        for x in range(math.floor(min(xs)), math.ceil(max(xs)) + 1):
            if inside(x, z, polygon):
                yield x, z


def run(raw):
    root = ET.fromstring(raw)
    if root.tag != "osm" or root.find("remark") is not None:
        raise ValueError("Incomplete OSM XML")
    nodes = {n.get("id"): (round((float(n.get("lon")) - ORIGIN[0]) * M * math.cos(math.radians(ORIGIN[1])), 2),
                            round((ORIGIN[1] - float(n.get("lat"))) * M, 2)) for n in root.findall("node")}
    lo, top, hi, bot = BOUNDS
    def within(p, border=0):
        return lo-border < p[0] < hi+border and top-border < p[1] < bot+border

    roads, buildings, coast = [], [], []
    for way in root.findall("way"):
        wid = way.get("id")
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
        pts = [nodes[n.get("ref")] for n in way.findall("nd")]
        if tags.get("natural") == "coastline" and len(pts) > len(coast):
            coast = pts
            coast_id = wid
        if tags.get("building") and pts[0] == pts[-1] and all(within(p, 10) for p in pts):
            poly = list(dict.fromkeys(pts))
            if len(poly) < 3:
                continue
            xx, zz = zip(*poly)
            floors = tags.get("building:levels", "")
            height = min(19, max(4, 3 * int(floors))) if floors.isdigit() else 6 + int(wid) % 8
            color = ["#ffe0ac", "#fff0d1", "#f7ab8e", "#e9c377", "#efc3ac", "#e4cdb6", "#e6937a"][int(wid) % 7]
            buildings.append(dict(id=wid, footprint=poly, x=(min(xx)+max(xx))/2,
                                  z=(min(zz)+max(zz))/2, w=max(xx)-min(xx), d=max(zz)-min(zz),
                                  h=height, color=color))
        kind = tags.get("highway")
        if not kind or tags.get("access") == "private" or tags.get("foot") == "no":
            continue
        width = {"pedestrian": 5, "secondary": 5, "residential": 4, "unclassified": 4}.get(kind, 2.7)
        # Clip into separate runs. Never silently connect two parts across the harbour.
        line = []
        for point in [*pts, None]:
            if point is not None and within(point, 6):
                line.append(point)
                continue
            if len(line) > 1:
                roads.append(dict(id=wid, kind=kind, width=width, points=line, area=tags.get("area") == "yes"))
            line = []

    # Cut this harbour between the outer breakwater and the northern coast.
    def closest(x, z):
        return min(range(len(coast)), key=lambda i: math.dist(coast[i], (x, z)))
    shore = coast[closest(201, 136):closest(144, -136)+1]
    if len(shore) < 40:
        raise ValueError("The selected OSM coastline changed, review the cut before publishing")
    land = shore + [(-225, -136), (-225, 179), (201, 179)]
    # Walkable corridors come from road centrelines, plus the pedestrian plaza and pier.
    plaza = [(-45, 13), (-24, -12), (-8, 2), (-22, 31)]
    blocked = {p for b in buildings for p in cells(b["footprint"])}
    ground = set(cells(plaza))
    for road in roads:
        if road["area"]:
            ground.update(cells(road["points"]))
        for a, b in zip(road["points"], road["points"][1:]):
            n = max(1, math.ceil(math.dist(a, b) * 3))
            for j in range(n+1):
                x, z = [s + (t-s)*j/n for s, t in zip(a, b)]
                for u in range(round(x)-3, round(x)+4):
                    for v in range(round(z)-3, round(z)+4):
                        if math.hypot(x-u, z-v) <= road["width"]/2:
                            ground.add((u, v))
    free = {p for p in ground-blocked if within(p) and inside(*p, land)}
    start = LANDMARKS[0][2:]
    seen = {start}
    queue = [start]
    for x, z in queue:
        for cell in ((x-1,z), (x+1,z), (x,z-1), (x,z+1)):
            if cell in free and cell not in seen:
                seen.add(cell)
                queue.append(cell)
    if start not in free:
        raise ValueError("Start needs review")
    places = {}
    for key, name, x, z in LANDMARKS:
        point = min(seen, key=lambda p: (math.dist(p, (x, z)), p))
        if math.dist(point, (x, z)) > 4:
            raise ValueError(f"{key} disconnected, nearest {point}, component size {len(seen)}")
        places[key] = dict(name=name, x=point[0], z=point[1])
    return dict(source=SOURCE, attribution="© OpenStreetMap contributors", license="ODbL 1.0",
                copyright="https://www.openstreetmap.org/copyright", raw_sha256=hashlib.sha256(raw).hexdigest(),
                origin=ORIGIN, bounds=BOUNDS, cell_metres=1, coast_id=coast_id, shore=shore,
                land=land, plaza=plaza, roads=roads, buildings=buildings, landmarks=places,
                grid=["".join("." if (x,z) in seen else "#" for x in range(lo, hi+1))
                      for z in range(top, bot+1)])


if __name__ == "__main__":
    data = run((ROOT / "data/portofino.osm").read_bytes())
    (ROOT / "data/map_grid.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                                             encoding="utf-8")
    print(len(data["buildings"]), len(data["roads"]), sum(row.count(".") for row in data["grid"]))
    print(data["landmarks"])
