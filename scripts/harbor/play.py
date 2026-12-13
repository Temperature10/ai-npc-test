"""Local DeepSeek game launcher. Offline testing requires an explicit --offline."""
import argparse
import json
import os
import shutil
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "frontend-3d"
DIST = CLIENT / "dist"
OPENER = build_opener(ProxyHandler({}))


def needs_build():
    entry = DIST / "harbor/index.html"
    if not entry.exists():
        return True
    roots = (CLIENT / "src", CLIENT / "public", CLIENT / "harbor")
    candidates = [CLIENT / "vite.config.ts", CLIENT / "package.json",
                  CLIENT / "package-lock.json", CLIENT / "tsconfig.json"]
    stamp = entry.stat().st_mtime
    return any(p.stat().st_mtime > stamp for p in candidates) or any(
        p.is_file() and p.stat().st_mtime > stamp for root in roots for p in root.rglob("*"))


def harbor_status(url):
    try:
        with OPENER.open(url + "/api/harbor/health?details=true", timeout=.45) as res:
            status = json.load(res)
        return status if isinstance(status, dict) and status.get("app") == "starsea-harbor" else {}
    except (OSError, ValueError):
        return {}


def compatible(status, config):
    from backend.harbor.motion import MOVEMENT_VERSION
    from backend.harbor.server import HARBOR_CONTRACT

    return status.get("contract") == HARBOR_CONTRACT and status.get("provider") == config.provider and (
        config.is_mock or (status.get("movement") == MOVEMENT_VERSION and status.get("seating") == "harbor-v1"
                           and status.get("quest_timing") == "untimed" and status.get("model") == config.model
                           and 0 < status.get("budget", {}).get("max_usd", 0) <= config.max_usd))


def running(url, config):
    return compatible(harbor_status(url), config)


def live_port(config):
    # Older servers can serve the newest web assets but still run old movement code.
    # Prefer reusing a compatible process and its ledger over starting a new one.
    available = None
    ports = range(8147, 8141, -1) if config.is_mock else range(8148, 8155)
    for port in ports:
        status = harbor_status(f"http://127.0.0.1:{port}")
        if compatible(status, config):
            return port
        if not status and available is None:
            available = port
    if available is None:
        raise RuntimeError("试玩端口均被占用，请用 --port 另选本机端口。")
    return available


def open_when_ready(url, config):
    for _ in range(70):
        if running(url, config):
            webbrowser.open(url + "/3d/harbor/")
            return
        time.sleep(.2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--offline", action="store_true", help="仅供无密钥离线测试，默认另用 8147 端口")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("端口无效")
    from backend.config import LLMConfig
    from backend.harbor.server import create_app, live_config, serve_local
    try:
        config = LLMConfig() if args.offline else live_config()
    except ValueError as exc:
        parser.error(str(exc))
    if not args.offline and config.provider != "deepseek":
        parser.error("此试玩入口使用 DeepSeek。请在 .env.play 配置 LLM_PROVIDER=deepseek。")
    if args.port is None:
        args.port = live_port(config)
    if args.rebuild or needs_build():
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            parser.error("首次构建需要本机安装 Node.js 和 npm")
        if not (CLIENT / "node_modules/.bin/vite").exists():
            subprocess.run([npm, "ci"], cwd=CLIENT, check=True)
        subprocess.run([npm, "run", "build"], cwd=CLIENT, check=True)
    from backend.harbor.map import harbor
    url = f"http://127.0.0.1:{args.port}"
    status = harbor_status(url)
    reuse = compatible(status, config)
    cap = status["budget"]["max_usd"] if reuse and not config.is_mock else config.max_usd
    mode = "离线模拟" if config.is_mock else f"DeepSeek 在线 · {config.model} · 预估上限 ${cap:g}"
    print(f"风帆港 · {mode} {url}/3d/harbor/", flush=True)
    if args.check:
        assert harbor().points and (DIST / "harbor/index.html").exists()
        print("服务与网页资源就绪。")
        return
    if reuse:
        if not args.no_browser:
            webbrowser.open(url + "/3d/harbor/")
        print("已复用现有的本机服务。")
        return
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url, config), daemon=True).start()
    serve_local(create_app(config), args.port)


if __name__ == "__main__":
    main()
