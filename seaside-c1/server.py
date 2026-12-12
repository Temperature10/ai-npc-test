"""Local-only C1 sandbox, separate from Starsea's game, saves and provider configuration."""
import argparse
import heapq
import json
import math
import threading
import uuid
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAP = json.loads((ROOT / "data/map_grid.json").read_text(encoding="utf-8"))
PLACES = {k: (v["x"], v["z"]) for k, v in MAP["landmarks"].items()}
X0, Z0, _, _ = MAP["bounds"]
WALKABLE = {(X0 + x, Z0 + z) for z, row in enumerate(MAP["grid"]) for x, cell in enumerate(row) if cell == "."}
SESSIONS = OrderedDict()
LOCK = threading.Lock()


def path(start, goal):
    """Four-neighbour A*, with one-metre steps. A path includes both ends."""
    if start not in WALKABLE or goal not in WALKABLE:
        return []
    todo = [(0, 0, start)]
    parent, costs = {start: None}, {start: 0}
    while todo:
        _, g, here = heapq.heappop(todo)
        if here == goal:
            route = []
            while here is not None:
                route.append(here)
                here = parent[here]
            return route[::-1]
        if costs[here] < g:
            continue
        x, z = here
        for nxt in ((x, z-1), (x+1, z), (x, z+1), (x-1, z)):
            if nxt in WALKABLE and costs.get(nxt, math.inf) > g+1:
                h = abs(nxt[0]-goal[0]) + abs(nxt[1]-goal[1])
                costs[nxt], parent[nxt] = g+1, here
                heapq.heappush(todo, (g+1+h, g+1, nxt))
    return []


def route_length(src, dst):
    route = path(PLACES[src], PLACES[dst])
    if not route:
        raise ValueError(f"unreachable: {src} to {dst}")
    return len(route)-1


class Game:
    def __init__(self, task, mode, protocol, demo=False):
        import c1
        self.session = c1.NoticeDemo() if demo else c1.Session(task, mode, protocol)
        self.pos = PLACES["agency"]
        self.metres = 0
        self.route = []

    def act(self, command, payload):
        feedback = ""
        here = next((k for k, p in PLACES.items() if math.dist(p, self.pos) <= 2.5), "")
        if command == "ask":
            feedback = self.session.ask(here) if here else "走近居民再询问"
        elif command == "notice" and hasattr(self.session, "deliver"):
            feedback = self.session.deliver()
        elif command == "checkin":
            feedback = self.session.checkin(here) if here else "请先走到签到点"
        elif command == "navigate":
            self.route = path(self.pos, PLACES[payload["destination"]])[1:]
        elif command == "walk":
            n = min(8, max(1, int(payload["steps"])), len(self.route))
            if n:
                self.pos = self.route[n-1]
                self.route = self.route[n:]
                self.metres += n
        elif command == "step":
            self.route = []
            for direction in payload["keys"][:4]:
                dx, dz = {"N": (0,-1), "E": (1,0), "S": (0,1), "W": (-1,0)}[direction]
                nxt = (self.pos[0]+dx, self.pos[1]+dz)
                if nxt in WALKABLE:
                    self.metres += 1
                    self.pos = nxt
        elif command != "start":
            raise ValueError("unknown action")
        near = next((k for k,p in PLACES.items() if math.dist(p,self.pos) <= 2.5), "")
        if hasattr(self.session, "encounter") and self.session.encounter(near):
            self.route = []
            feedback = "帕姆主动纠正了刚才的指引。"
        return dict(view=self.session.view(), position=self.pos, route=self.route, metres=self.metres,
                    near=near, feedback=feedback)


def dispatch(payload):
    command = payload["command"]
    if command == "start":
        game = Game(payload["task"], payload["mode"], payload["protocol"], payload.get("demo") is True)
        token = uuid.uuid4().hex
        SESSIONS[token] = game
        if len(SESSIONS) > 100:
            SESSIONS.popitem(last=False)
    else:
        token = payload["token"]
        game = SESSIONS[token]
        SESSIONS.move_to_end(token)
    return dict(token=token, **game.act(command, payload))


def three_files():
    for parent in [ROOT, ROOT.parent / "星海假日_最终重建交接包" / "frontend-3d"]:
        folder = parent / "node_modules/three/build"
        if (folder / "three.module.min.js").is_file():
            return folder
    raise SystemExit("请先在新地图目录运行 npm install 安装 three@0.172.0")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        import c1
        url = self.path.split("?")[0]
        if url == "/api/scene":
            return self.reply(dict(map=MAP, tasks=c1.tasks()))
        if url == "/api/experiment":
            return self.reply(c1.experiment(route_length))
        if url == "/":
            return self.reply((ROOT / "index.html").read_bytes(), "text/html")
        if url in ("/main.js", "/architecture.js", "/town.js", "/style.css"):
            mime = "text/css" if url.endswith(".css") else "text/javascript"
            return self.reply((ROOT / url[1:]).read_bytes(), mime)
        if url in ("/three.module.min.js", "/three.core.min.js"):
            return self.reply((three_files() / url[1:]).read_bytes(), "text/javascript")
        self.send_error(404)

    def do_POST(self):
        if self.path != "/api/play" or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", -1))
            if not 0 < size < 2048:
                return self.send_error(413)
            payload = json.loads(self.rfile.read(size))
            with LOCK:
                response = dispatch(payload)
            self.reply(response)
        except (KeyError, ValueError, TypeError, OverflowError):
            self.reply({"error":"无效请求或试玩已过期，请重新开始。"}, status=400)


if __name__ == "__main__":
    import c1
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8136)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--experiment", action="store_true")
    args = parser.parse_args()
    if args.experiment:
        print(json.dumps(c1.experiment(route_length), indent=2, ensure_ascii=False))
    else:
        three_files()
        http = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
        url = f"http://127.0.0.1:{http.server_port}/"
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        http.serve_forever()
