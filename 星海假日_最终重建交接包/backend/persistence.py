"""SQLite named saves. A plain launch is an in-memory session; `-Slot <name>` persists."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .config import SAVE_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS save_state (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


class SaveStore:
    def __init__(self, slot: str | None = None) -> None:
        self.slot = slot
        self.path: Path | None = None
        if slot:
            SAVE_DIR.mkdir(parents=True, exist_ok=True)
            self.path = SAVE_DIR / f"town-{slot}.sqlite3"
        self._connection = sqlite3.connect(self.path if self.path else ":memory:", check_same_thread=False)
        self._connection.executescript(SCHEMA)
        self._connection.commit()

    @property
    def persistent(self) -> bool:
        return self.path is not None

    def save(self, state: dict) -> None:
        payload = json.dumps(state, ensure_ascii=False)
        with self._connection:
            self._connection.execute(
                "INSERT INTO save_state(key, payload) VALUES('world', ?) "
                "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload, updated_at=CURRENT_TIMESTAMP",
                (payload,),
            )

    def load(self) -> dict | None:
        row = self._connection.execute("SELECT payload FROM save_state WHERE key='world'").fetchone()
        return json.loads(row[0]) if row else None

    def close(self) -> None:
        self._connection.close()
