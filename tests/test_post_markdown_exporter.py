import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import qanoon_om.post_markdown_exporter as exporter_module
from qanoon_om.post_markdown_exporter import PostMarkdownExporter

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "export_post_markdown.py"
)
SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "export_post_markdown", SCRIPT_PATH
)
assert SCRIPT_SPEC is not None and SCRIPT_SPEC.loader is not None
script_module = importlib.util.module_from_spec(SCRIPT_SPEC)
SCRIPT_SPEC.loader.exec_module(script_module)


def make_post(post_id=1, html="<p>Body</p>"):
    return {
        "id": post_id,
        "slug": f"post-{post_id}",
        "link": f"https://qanoon.om/p/post-{post_id}/",
        "date": "2018-01-11T13:17:50",
        "title": {"rendered": f"Post {post_id}"},
        "content": {"rendered": html},
    }


class FakeClient:
    def __init__(self, pages):
        self.pages = pages
        self.page_requests = []

    async def get_total_posts(self):
        return sum(len(page) for page in self.pages)

    async def get_total_pages(self, per_page=100):
        return len(self.pages)

    async def get_posts_page(self, page, per_page=100):
        self.page_requests.append((page, per_page))
        return self.pages[page - 1]


class RecordingState:
    def __init__(self, completed_ids=None):
        self.completed_ids = set(completed_ids or set())
        self.completed = []
        self.failed = []

    def is_complete(self, post_id):
        return post_id in self.completed_ids

    def mark_complete(self, source, markdown_content):
        self.completed_ids.add(source.post_id)
        self.completed.append((source, markdown_content))

    def mark_failed(self, source, error_message):
        self.failed.append((source, error_message))


class TestPostMarkdownExporter:
    @pytest.mark.asyncio
    async def test_export_uses_100_worker_threads_and_persists_results(
        self, monkeypatch
    ):
        captured = {}

        class RecordingExecutor(ThreadPoolExecutor):
            def __init__(self, max_workers=None, *args, **kwargs):
                captured["max_workers"] = max_workers
                super().__init__(max_workers=max_workers, *args, **kwargs)

        monkeypatch.setattr(exporter_module, "ThreadPoolExecutor", RecordingExecutor)
        client = FakeClient([[make_post(1), make_post(2)]])
        state = RecordingState()
        exporter = PostMarkdownExporter(
            client=client,
            state=state,
            converter=lambda html: f"markdown::{html}",
        )

        stats = await exporter.export(per_page=50)

        assert captured["max_workers"] == 100
        assert client.page_requests == [(1, 50)]
        assert stats.total_posts == 2
        assert stats.completed == 2
        assert stats.failed == 0
        assert stats.skipped == 0
        assert [markdown for _, markdown in state.completed] == [
            "markdown::<p>Body</p>",
            "markdown::<p>Body</p>",
        ]

    @pytest.mark.asyncio
    async def test_export_marks_failed_posts_when_converter_raises(self):
        client = FakeClient([[make_post(1)]])
        state = RecordingState()
        exporter = PostMarkdownExporter(
            client=client,
            state=state,
            converter=lambda html: (_ for _ in ()).throw(ValueError("boom")),
        )

        stats = await exporter.export()

        assert stats.completed == 0
        assert stats.failed == 1
        assert stats.skipped == 0
        assert state.failed[0][1] == "boom"

    @pytest.mark.asyncio
    async def test_export_skips_posts_without_ids_without_crashing(self):
        client = FakeClient([[{**make_post(1), "id": None}, make_post(2)]])
        state = RecordingState()
        exporter = PostMarkdownExporter(
            client=client,
            state=state,
            converter=lambda html: "done",
        )

        stats = await exporter.export()

        assert stats.completed == 1
        assert stats.failed == 0
        assert stats.skipped == 1
        assert len(state.completed) == 1
        assert state.completed[0][0].post_id == 2

    @pytest.mark.asyncio
    async def test_export_skips_already_completed_posts(self):
        client = FakeClient([[make_post(1)]])
        state = RecordingState(completed_ids={1})
        exporter = PostMarkdownExporter(
            client=client,
            state=state,
            converter=lambda html: "done",
        )

        stats = await exporter.export()

        assert stats.completed == 0
        assert stats.failed == 0
        assert stats.skipped == 1
        assert state.completed == []


class TestExportPostMarkdownScript:
    def test_parse_args_uses_new_database_default(self, monkeypatch):
        monkeypatch.setattr(script_module.sys, "argv", ["export_post_markdown.py"])

        args = script_module.parse_args()

        assert args.db_path == Path("new_database.db")
        assert args.workers == 100
        assert args.per_page == 100

    @pytest.mark.asyncio
    async def test_run_export_wires_default_database_and_worker_count(
        self, monkeypatch
    ):
        captured = {}

        class FakeState:
            def __init__(self, db_path):
                captured["db_path"] = db_path
                self.db_path = db_path

            def init_db(self):
                captured["init_db"] = True

            def reset(self):
                captured["reset"] = True

            def get_stats(self):
                return {"total": 2, "completed": 2, "failed": 0, "pending": 0}

        class FakeExporter:
            def __init__(self, client, state, max_workers):
                captured["max_workers"] = max_workers
                captured["exporter_state"] = state

            async def export(self, per_page, verbose):
                captured["export_args"] = (per_page, verbose)
                return exporter_module.PostMarkdownExportStats(
                    total_posts=2,
                    completed=2,
                    failed=0,
                    skipped=0,
                )

        class FakeClientContext:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def get_total_posts(self):
                return 2

            async def get_total_pages(self, per_page=100):
                captured["total_pages_per_page"] = per_page
                return 1

        monkeypatch.setattr(script_module, "PostMarkdownState", FakeState)
        monkeypatch.setattr(script_module, "PostMarkdownExporter", FakeExporter)
        monkeypatch.setattr(script_module, "QanoonOMClient", FakeClientContext)

        await script_module.run_export(
            db_path=Path("new_database.db"),
            per_page=25,
            workers=100,
            verbose=False,
            reset_state=False,
        )

        assert captured["db_path"] == Path("new_database.db")
        assert captured["init_db"] is True
        assert captured["max_workers"] == 100
        assert captured["export_args"] == (25, False)
        assert captured["total_pages_per_page"] == 25
