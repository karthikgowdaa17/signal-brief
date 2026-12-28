"""Ultra-lightweight SQLite persistence (zero background RAM, < 1 MB disk)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class BriefingStore:
    """Stores seen article URLs and run history in a single local SQLite file."""

    def __init__(self, db_path: str | Path = "data/signal_brief.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen_urls (
                    url TEXT PRIMARY KEY,
                    title TEXT,
                    source TEXT,
                    first_seen_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS briefings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    briefing_date TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    llm_mode TEXT NOT NULL,
                    signals_count INTEGER NOT NULL,
                    learning_count INTEGER NOT NULL,
                    noise_count INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def get_seen_urls(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT url FROM seen_urls").fetchall()
        return {row[0] for row in rows}

    def mark_urls_seen(self, items: list[dict[str, str]]) -> None:
        if not items:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO seen_urls (url, title, source, first_seen_at)
                VALUES (?, ?, ?, ?)
                """,
                [(i["url"], i.get("title", ""), i.get("source", ""), now) for i in items],
            )
            conn.commit()

    def save_briefing(self, report_dict: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO briefings (
                    briefing_date, generated_at, llm_mode,
                    signals_count, learning_count, noise_count, payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_dict["briefing_date"],
                    report_dict["generated_at"],
                    report_dict["llm_mode"],
                    len(report_dict["top_signals"]),
                    len(report_dict["learning_picks"]),
                    len(report_dict["filtered_noise"]),
                    json.dumps(report_dict, ensure_ascii=False),
                ),
            )
            conn.commit()

    def list_recent_dates(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT briefing_date, generated_at, llm_mode, signals_count, learning_count, noise_count
                FROM briefings
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "briefing_date": r[0],
                "generated_at": r[1],
                "llm_mode": r[2],
                "signals_count": r[3],
                "learning_count": r[4],
                "noise_count": r[5],
            }
            for r in rows
        ]
