from qanoon_om.post_markdown_state import PostMarkdownSource, PostMarkdownState


class TestPostMarkdownState:
    def test_uses_new_database_default_path(self):
        state = PostMarkdownState()

        assert state.db_path.name == "qanoon_posts.db"

    def test_rejects_directory_db_path(self, tmp_path):
        try:
            PostMarkdownState(tmp_path)
        except ValueError as error:
            assert str(error) == "db_path must point to a SQLite file, not a directory"
        else:
            raise AssertionError("Expected ValueError for directory path")

    def test_mark_complete_persists_markdown_and_metadata(self, tmp_path):
        state = PostMarkdownState(tmp_path / "new_database.db")
        state.init_db()

        source = PostMarkdownSource(
            post_id=10,
            slug="rd2018007",
            title="مرسوم سلطاني",
            source_url="https://qanoon.om/p/2018/rd2018007/",
            html_content="<p>النص</p>",
            source_metadata={"language": "ar", "wp_id": 10},
        )

        state.mark_complete(source, "النص")

        record = state.get_record(10)
        assert record is not None
        assert record.status == "completed"
        assert record.markdown_content == "النص"
        assert record.source_metadata == {"language": "ar", "wp_id": 10}
        assert state.is_complete(10) is True

    def test_mark_complete_after_failure_clears_error_and_increments_attempts(
        self, tmp_path
    ):
        state = PostMarkdownState(tmp_path / "new_database.db")
        state.init_db()

        source = PostMarkdownSource(
            post_id=10,
            slug="rd2018007",
            title="مرسوم سلطاني",
            source_url="https://qanoon.om/p/2018/rd2018007/",
            html_content="<p>النص</p>",
        )

        state.mark_failed(source, "conversion failed")
        state.mark_complete(source, "النص")

        record = state.get_record(10)
        assert record is not None
        assert record.status == "completed"
        assert record.last_error is None
        assert record.attempt_count == 2

    def test_get_stats_returns_status_counts(self, tmp_path):
        state = PostMarkdownState(tmp_path / "new_database.db")
        state.init_db()

        state.mark_complete(
            PostMarkdownSource(
                post_id=1,
                slug="post-1",
                title="Post 1",
                source_url="https://qanoon.om/p/post-1/",
            ),
            "done",
        )
        state.mark_failed(
            PostMarkdownSource(
                post_id=2,
                slug="post-2",
                title="Post 2",
                source_url="https://qanoon.om/p/post-2/",
            ),
            "failed",
        )

        assert state.get_stats() == {
            "total": 2,
            "completed": 1,
            "failed": 1,
            "pending": 0,
        }
