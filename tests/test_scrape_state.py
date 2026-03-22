import sqlite3

from qanoon_om.scrape_state import ScrapeState


def create_legacy_state_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE pdf_scrape_state (
            post_id INTEGER PRIMARY KEY,
            pdf_url TEXT NOT NULL,
            filename TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


class TestScrapeState:
    def test_mark_failed_persists_error_on_legacy_schema(self, tmp_path):
        db_path = tmp_path / "scrape_state.db"
        create_legacy_state_db(db_path)
        state = ScrapeState(db_path)

        state.init_db()
        state.mark_failed(10, "https://data.qanoon.om/test.pdf", "test.pdf", "timeout")

        record = state.get_record(10)
        assert record is not None
        assert record.status == "failed"
        assert record.last_error == "timeout"
        assert record.attempt_count == 1
        assert state.is_complete(10) is False

    def test_mark_complete_clears_error_after_retry(self, tmp_path):
        state = ScrapeState(tmp_path / "scrape_state.db")
        state.init_db()
        state.mark_failed(10, "https://data.qanoon.om/test.pdf", "test.pdf", "timeout")

        state.mark_complete(10, "https://data.qanoon.om/test.pdf", "test.pdf")

        record = state.get_record(10)
        assert record is not None
        assert record.status == "completed"
        assert record.last_error is None
        assert record.attempt_count == 2
        assert state.is_complete(10) is True
