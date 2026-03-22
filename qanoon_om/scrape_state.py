#!/usr/bin/env python3
"""SQLite state database for tracking PDF scrape progress."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator, Optional


@dataclass
class ScrapeRecord:
    post_id: int
    pdf_url: str
    filename: str
    status: str  # 'pending', 'completed', 'failed'
    created_at: datetime
    updated_at: datetime
    last_error: Optional[str] = None
    attempt_count: int = 0
    last_attempt_at: Optional[datetime] = None


class ScrapeState:
    DB_PATH = Path("scrape_state.db")

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or self.DB_PATH

    def init_db(self) -> None:
        """Initialize the database schema."""
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pdf_scrape_state (
                    post_id INTEGER PRIMARY KEY,
                    pdf_url TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_error TEXT,
                    attempt_count INTEGER DEFAULT 0,
                    last_attempt_at TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_status ON pdf_scrape_state(status)
            """)
            self._ensure_columns(conn)

    @contextmanager
    def _get_conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_columns(self, conn: sqlite3.Connection) -> None:
        columns = self._get_column_names(conn)
        if "last_error" not in columns:
            conn.execute("ALTER TABLE pdf_scrape_state ADD COLUMN last_error TEXT")
        if "attempt_count" not in columns:
            conn.execute(
                "ALTER TABLE pdf_scrape_state ADD COLUMN attempt_count INTEGER DEFAULT 0"
            )
        if "last_attempt_at" not in columns:
            conn.execute("ALTER TABLE pdf_scrape_state ADD COLUMN last_attempt_at TEXT")

    def _get_column_names(self, conn: sqlite3.Connection) -> set[str]:
        rows = conn.execute("PRAGMA table_info(pdf_scrape_state)").fetchall()
        return {row[1] for row in rows}

    def _write_status(
        self,
        post_id: int,
        pdf_url: str,
        filename: str,
        status: str,
        last_error: Optional[str],
    ) -> None:
        timestamp = datetime.now(UTC).isoformat()
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT INTO pdf_scrape_state (
                    post_id,
                    pdf_url,
                    filename,
                    status,
                    created_at,
                    updated_at,
                    last_error,
                    attempt_count,
                    last_attempt_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(post_id) DO UPDATE SET
                    pdf_url = excluded.pdf_url,
                    filename = excluded.filename,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    last_error = excluded.last_error,
                    attempt_count = pdf_scrape_state.attempt_count + 1,
                    last_attempt_at = excluded.last_attempt_at
                """,
                (
                    post_id,
                    pdf_url,
                    filename,
                    status,
                    timestamp,
                    timestamp,
                    last_error,
                    timestamp,
                ),
            )

    def mark_complete(self, post_id: int, pdf_url: str, filename: str) -> None:
        """Mark a post as completed."""
        self._write_status(post_id, pdf_url, filename, "completed", None)

    def mark_failed(
        self,
        post_id: int,
        pdf_url: str,
        filename: str,
        error_message: str,
    ) -> None:
        """Mark a post as failed."""
        self._write_status(post_id, pdf_url, filename, "failed", error_message)

    def is_complete(self, post_id: int) -> bool:
        """Check if a post has been completed."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT status FROM pdf_scrape_state WHERE post_id = ? AND status = 'completed'",
                (post_id,),
            ).fetchone()
            return row is not None

    def get_pending(self) -> list[ScrapeRecord]:
        """Get all pending records."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM pdf_scrape_state WHERE status = 'pending'"
            ).fetchall()
            return [self._row_to_record(row) for row in rows]

    def get_record(self, post_id: int) -> Optional[ScrapeRecord]:
        """Get a single scrape record by post id."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM pdf_scrape_state WHERE post_id = ?",
                (post_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_record(row)

    def get_stats(self) -> dict:
        """Get scraping statistics."""
        with self._get_conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM pdf_scrape_state").fetchone()[0]
            completed = conn.execute(
                "SELECT COUNT(*) FROM pdf_scrape_state WHERE status = 'completed'"
            ).fetchone()[0]
            failed = conn.execute(
                "SELECT COUNT(*) FROM pdf_scrape_state WHERE status = 'failed'"
            ).fetchone()[0]
            pending = conn.execute(
                "SELECT COUNT(*) FROM pdf_scrape_state WHERE status = 'pending'"
            ).fetchone()[0]
            return {
                "total": total,
                "completed": completed,
                "failed": failed,
                "pending": pending,
            }

    def _row_to_record(self, row: sqlite3.Row) -> ScrapeRecord:
        return ScrapeRecord(
            post_id=row["post_id"],
            pdf_url=row["pdf_url"],
            filename=row["filename"],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            last_error=row["last_error"],
            attempt_count=row["attempt_count"] or 0,
            last_attempt_at=self._parse_datetime(row["last_attempt_at"]),
        )

    def _parse_datetime(self, value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        return datetime.fromisoformat(value)

    def reset(self) -> None:
        """Clear all state."""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM pdf_scrape_state")
