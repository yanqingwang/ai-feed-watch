"""去重状态：SQLite 单表，记已见过的条目。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
  id         TEXT PRIMARY KEY,   -- source::item id
  source     TEXT NOT NULL,
  title      TEXT,
  url        TEXT,
  published  TEXT,
  first_seen TEXT NOT NULL
);
"""


class State:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(SCHEMA)
        self.db.commit()

    def is_new(self, key: str) -> bool:
        cur = self.db.execute("SELECT 1 FROM seen WHERE id = ?", (key,))
        return cur.fetchone() is None

    def mark(self, key: str, source: str, title: str, url: str, published: str, today: str) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO seen(id, source, title, url, published, first_seen) VALUES (?,?,?,?,?,?)",
            (key, source, title[:300], url[:500], published[:40], today),
        )

    def count(self, source: str) -> int:
        cur = self.db.execute("SELECT COUNT(*) FROM seen WHERE source = ?", (source,))
        return int(cur.fetchone()[0])

    def commit(self) -> None:
        self.db.commit()

    def close(self) -> None:
        self.db.close()
