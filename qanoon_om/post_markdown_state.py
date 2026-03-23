from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator


@dataclass(frozen=True)
class PostMarkdownSource:
    post_id: int
    slug: str
    title: str
    source_url: str
    html_content: str | None = None
    source_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PostMarkdownRecord:
    post_id: int
    slug: str
    title: str
    source_url: str
    html_content: str | None
    markdown_content: str | None
    source_metadata: dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime
    last_error: str | None = None
    attempt_count: int = 0
    last_attempt_at: datetime | None = None


class PostMarkdownState:
    DB_PATH = Path("qanoon_posts.db")

    def __init__(self, db_path: Path | str | None = None, timeout: float = 30.0):
        self.db_path = self._validate_db_path(db_path or self.DB_PATH)
        self.timeout = timeout

    def init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS post_markdown_state (
                    post_id INTEGER PRIMARY KEY,
                    slug TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    html_content TEXT,
                    markdown_content TEXT,
                    source_metadata TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_error TEXT,
                    attempt_count INTEGER DEFAULT 0,
                    last_attempt_at TEXT
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_post_markdown_status ON post_markdown_state(status)"
            )

    def mark_complete(self, source: PostMarkdownSource, markdown_content: str) -> None:
        self._write_record(
            source=source,
            status="completed",
            markdown_content=markdown_content,
            last_error=None,
        )

    def mark_failed(self, source: PostMarkdownSource, error_message: str) -> None:
        self._write_record(
            source=source,
            status="failed",
            markdown_content=None,
            last_error=error_message,
        )

    def is_complete(self, post_id: int) -> bool:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM post_markdown_state WHERE post_id = ? AND status = 'completed'",
                (post_id,),
            ).fetchone()
        return row is not None

    def get_record(self, post_id: int) -> PostMarkdownRecord | None:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM post_markdown_state WHERE post_id = ?",
                (post_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_record(row)

    def get_stats(self) -> dict[str, int]:
        with self._get_conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM post_markdown_state").fetchone()[
                0
            ]
            completed = conn.execute(
                "SELECT COUNT(*) FROM post_markdown_state WHERE status = 'completed'"
            ).fetchone()[0]
            failed = conn.execute(
                "SELECT COUNT(*) FROM post_markdown_state WHERE status = 'failed'"
            ).fetchone()[0]
            pending = conn.execute(
                "SELECT COUNT(*) FROM post_markdown_state WHERE status = 'pending'"
            ).fetchone()[0]
        return {
            "total": total,
            "completed": completed,
            "failed": failed,
            "pending": pending,
        }

    def reset(self) -> None:
        with self._get_conn() as conn:
            conn.execute("DELETE FROM post_markdown_state")

    @contextmanager
    def _get_conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.timeout,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _validate_db_path(self, db_path: Path | str) -> Path:
        path = Path(db_path).expanduser()
        if path.exists() and path.is_dir():
            raise ValueError("db_path must point to a SQLite file, not a directory")
        if path.parent.exists() and not path.parent.is_dir():
            raise ValueError("db_path parent must be a directory")
        return path

    def _write_record(
        self,
        *,
        source: PostMarkdownSource,
        status: str,
        markdown_content: str | None,
        last_error: str | None,
    ) -> None:
        timestamp = datetime.now(UTC).isoformat()
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT INTO post_markdown_state (
                    post_id,
                    slug,
                    title,
                    source_url,
                    html_content,
                    markdown_content,
                    source_metadata,
                    status,
                    created_at,
                    updated_at,
                    last_error,
                    attempt_count,
                    last_attempt_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(post_id) DO UPDATE SET
                    slug = excluded.slug,
                    title = excluded.title,
                    source_url = excluded.source_url,
                    html_content = excluded.html_content,
                    markdown_content = excluded.markdown_content,
                    source_metadata = excluded.source_metadata,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    last_error = excluded.last_error,
                    attempt_count = post_markdown_state.attempt_count + 1,
                    last_attempt_at = excluded.last_attempt_at
                """,
                (
                    source.post_id,
                    source.slug,
                    source.title,
                    source.source_url,
                    source.html_content,
                    markdown_content,
                    json.dumps(
                        source.source_metadata, ensure_ascii=False, sort_keys=True
                    ),
                    status,
                    timestamp,
                    timestamp,
                    last_error,
                    timestamp,
                ),
            )

    def _row_to_record(self, row: sqlite3.Row) -> PostMarkdownRecord:
        return PostMarkdownRecord(
            post_id=row["post_id"],
            slug=row["slug"],
            title=row["title"],
            source_url=row["source_url"],
            html_content=row["html_content"],
            markdown_content=row["markdown_content"],
            source_metadata=json.loads(row["source_metadata"] or "{}"),
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            last_error=row["last_error"],
            attempt_count=row["attempt_count"] or 0,
            last_attempt_at=self._parse_datetime(row["last_attempt_at"]),
        )

    def _parse_datetime(self, value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value)


__all__ = [
    "PostMarkdownRecord",
    "PostMarkdownSource",
    "PostMarkdownState",
]
