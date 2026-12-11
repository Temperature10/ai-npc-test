"""Event-sourced traces: every number in the report is recomputed from episodes.jsonl."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHED_DIRS = ("backend", "eval", "data")
SKIP_SUFFIXES = (".pyc",)


@dataclass
class TraceWriter:
    """Append-only JSONL writer.

    Each episode is encoded to bytes first and handed to a single binary write, so a line can
    never be torn in half mid-character - a long run that gets interrupted still leaves every
    completed episode parseable.
    """

    path: Path
    append: bool = False

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("ab" if self.append else "wb")
        self.count = 0

    def write(self, episode: dict) -> None:
        payload = json.dumps(episode, ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n"
        self._handle.write(payload)
        self._handle.flush()
        self.count += 1

    def close(self) -> None:
        self._handle.close()


def read_episodes(path: Path, *, strict: bool = True) -> list[dict]:
    """Read a JSONL trace. With strict=False, salvage whatever parses (used by the repair tool)."""
    episodes: list[dict] = []
    for raw in path.read_bytes().split(b"\n"):
        if not raw.strip():
            continue
        try:
            episodes.append(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError):
            if strict:
                raise
            salvaged = _salvage(raw)
            if salvaged is not None:
                episodes.append(salvaged)
    return episodes


def _salvage(raw: bytes) -> dict | None:
    """A torn line holds a truncated record followed by an intact one; keep the intact one."""
    text = raw.decode("utf-8", errors="ignore")
    start = text.find('{"', 1)
    while start != -1:
        try:
            return json.loads(text[start:])
        except json.JSONDecodeError:
            start = text.find('{"', start + 1)
    return None


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def source_fingerprint() -> dict[str, str]:
    out: dict[str, str] = {}
    for folder in HASHED_DIRS:
        base = ROOT / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix in SKIP_SUFFIXES or "__pycache__" in path.parts:
                continue
            if path.stat().st_size > 20_000_000:
                continue
            out[str(path.relative_to(ROOT)).replace("\\", "/")] = file_digest(path)
    return out


def build_manifest(*, run_id: str, args: dict, episodes: int, status: str, extra: dict | None = None) -> dict:
    fingerprint = source_fingerprint()
    rollup = hashlib.sha256()
    for key in sorted(fingerprint):
        rollup.update(key.encode())
        rollup.update(fingerprint[key].encode())
    return {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "episodes": episodes,
        "args": args,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "source_sha256_rollup": rollup.hexdigest(),
        "files": fingerprint,
        **(extra or {}),
    }


def write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
