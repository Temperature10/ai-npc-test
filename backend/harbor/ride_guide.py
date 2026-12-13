"""Workshop entrance geometry and local, evidence-bound passenger directions."""
from math import atan2, dist, pi

from .solids import nearest

FORK = (-37.4, -69.)
VISIT = (-39.3, -54.4)
UNLOAD = (-42.7, -61.6)
WEST = ((-40.65, -66.), UNLOAD)
EAST = ((-34.6, -63.2), (-35., -58.), VISIT)
# A reversible loop clear of the visitor stairs and the telescope.
RETURN = (VISIT, (-34.4, -55.8), (-33., -64.5), (-34.8, -68.8), FORK, *WEST)
# x, z, yaw. The gate axes follow the two existing workshop facades.
GATES = {"steps": (-43.55, -50.23, 2.38), "ramp": (-46.14, -63., 1.17),
         "island": (-38.15, -61.4, 0.)}


def blocks(q):
    x, z = q
    if not (-51 < x < -34 and -69 < z < -45):
        return False
    return (dist(q, nearest(q, (-38.15, -63.4), (-38.15, -59.4))) < 1.43
            or dist(q, nearest(q, (-44.12, -51.98), (-42.08, -50.05))) < 1.48
            or dist(q, nearest(q, (-45.92, -61.42), (-44.65, -64.38))) < 1.42)


def closest(p, path):
    best = float("inf")
    point, index = path[0], 0
    for i, (a, b) in enumerate(zip(path, path[1:])):
        q = nearest(p, a, b)
        gap = dist(p, q)
        if gap <= best:
            best, point, index = gap, q, i
    return best, point, index


def instruction(p, yaw, path, boat, returning, arrived):
    if arrived:
        return "停稳靠岸，按 R 上岸。" if boat else "到了，停稳再下车。"
    gap, q, i = closest(p, path)
    end = path[-1]
    if gap > 5.0:
        target = q
    else:
        # Look through the next bend instead of flipping hints at every vertex.
        target = path[i+1]
        if dist(p, target) < 3.6 and i+2 < len(path):
            target = path[i+2]
    angle = (atan2(target[0]-p[0], target[1]-p[1])-yaw+pi) % (2*pi) - pi
    side = "左" if angle > 0 else "右"
    if dist(p, end) < (5.5 if boat else 3.):
        return "减速，靠近泊位。" if boat else "慢一点，准备停车。"
    if gap > 5.:
        return "偏离黄线了，往" + side + ("后方绕回。" if abs(angle)>1.7 else "边接回路线。")
    if abs(angle) > 1.85:
        return "方向反了，向" + side + "掉头，慢慢来。"
    if returning and i < 3:
        return "走到正门了。沿黄线绕过分隔带，回到岔口。"
    if not boat and dist(p, FORK) < 11:
        return "前面分岔，靠右进卸货区。" if end == UNLOAD else "前面分岔，靠左走游客正门。"
    if abs(angle) > .27:
        return "向" + side + ("转，留意泊船。" if boat else "打方向，跟上黄线。")
    if boat:
        return "顺着黄线划，留意两边的泊船。"
    return "沿黄线走，弯前松油门。"


def relocate(trip, w):
    """An actual visit to the wrong entrance starts a loop, never a teleport."""
    p = w.player.pos
    if not trip.visited and dist(p, VISIT) <= 2.9:
        trip.visited = True
        trip.record(w, "wrong_gate", "到过游客正门，台阶挡住了卸货通道。", gate="visitor")
    if trip.relayed and trip.visited and not trip.looped:
        trip.returning = True
        if dist(p, FORK) < 3.25:
            trip.returning = False
            trip.looped = True
    return dist(p, UNLOAD) <= 2.55 and abs(trip.speed) <= .48
