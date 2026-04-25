import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Generator


DEFAULT_DB_PATH = "no_noise_signals.db"


def get_db_path() -> str:
    return os.getenv("DATABASE_PATH", DEFAULT_DB_PATH)


@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ingestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                metadata_json TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS engine_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ingestion_id INTEGER NOT NULL,
                urgency_score INTEGER NOT NULL,
                status TEXT NOT NULL,
                asset_ticker TEXT,
                direction TEXT,
                supporting_quote TEXT NOT NULL,
                raw_engine_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (ingestion_id) REFERENCES ingestions (id)
            )
            """
        )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def insert_ingestion(source_type: str, raw_text: str, metadata_json: str | None) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO ingestions (source_type, raw_text, metadata_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (source_type, raw_text, metadata_json, _utc_now_iso()),
        )
        return int(cursor.lastrowid)


def insert_engine_result(ingestion_id: int, result: Dict[str, Any]) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO engine_results (
                ingestion_id,
                urgency_score,
                status,
                asset_ticker,
                direction,
                supporting_quote,
                raw_engine_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ingestion_id,
                int(result["urgency_score"]),
                result["status"],
                result.get("asset_ticker"),
                result.get("direction"),
                result["supporting_quote"],
                json.dumps(result),
                _utc_now_iso(),
            ),
        )
        return int(cursor.lastrowid)
