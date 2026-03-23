from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .client_documents import DocumentBuilder
from .client_http import BaseURLNormalizer, ISODateParser
from .post_markdown_conversion import convert_post_html_to_markdown
from .post_markdown_state import PostMarkdownSource
from .progress_logger import ProgressLogger

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PostMarkdownExportStats:
    total_posts: int
    completed: int
    failed: int
    skipped: int


@dataclass(frozen=True)
class PostProcessingResult:
    status: str
    post_id: int | None
    elapsed_seconds: float
    error_message: str | None = None


class ExportClient(Protocol):
    async def get_total_posts(self) -> int: ...

    async def get_total_pages(self, per_page: int = 100) -> int: ...

    async def get_posts_page(
        self, page: int, per_page: int = 100
    ) -> list[dict[str, Any]]: ...


class ExportState(Protocol):
    def is_complete(self, post_id: int) -> bool: ...

    def mark_complete(
        self, source: PostMarkdownSource, markdown_content: str
    ) -> None: ...

    def mark_failed(self, source: PostMarkdownSource, error_message: str) -> None: ...


class PostMarkdownExporter:
    def __init__(
        self,
        client: ExportClient,
        state: ExportState,
        converter: Callable[[str | None], str] = convert_post_html_to_markdown,
        max_workers: int = 100,
        document_builder: DocumentBuilder | None = None,
    ):
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self._client = client
        self._state = state
        self._converter = converter
        self._max_workers = max_workers
        self._document_builder = document_builder or DocumentBuilder()
        self._url_normalizer = BaseURLNormalizer()
        self._date_parser = ISODateParser()

    async def export(
        self, per_page: int = 100, verbose: bool = False
    ) -> PostMarkdownExportStats:
        if per_page < 1:
            raise ValueError("per_page must be at least 1")

        total_posts = await self._client.get_total_posts()
        total_pages = await self._client.get_total_pages(per_page=per_page)
        progress = ProgressLogger()
        progress.start(total_posts)
        completed = 0
        failed = 0
        skipped = 0
        loop = asyncio.get_running_loop()

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            for page_number in range(1, total_pages + 1):
                posts = await self._client.get_posts_page(page_number, per_page)
                tasks = [
                    loop.run_in_executor(executor, self._process_post, post)
                    for post in posts
                ]
                for result in await asyncio.gather(*tasks):
                    progress.update(result.elapsed_seconds)
                    if result.status == "completed":
                        completed += 1
                    elif result.status == "failed":
                        failed += 1
                    else:
                        skipped += 1
                    if total_posts > 0:
                        logger.info(progress.log_progress())
                    self._log_result(result, verbose)

        return PostMarkdownExportStats(
            total_posts=total_posts,
            completed=completed,
            failed=failed,
            skipped=skipped,
        )

    def _process_post(self, post: dict[str, Any]) -> PostProcessingResult:
        started_at = time.perf_counter()
        source = self._build_source(post)
        if source is None:
            return PostProcessingResult(
                status="skipped",
                post_id=None,
                elapsed_seconds=time.perf_counter() - started_at,
                error_message="missing post id",
            )

        try:
            if self._state.is_complete(source.post_id):
                return PostProcessingResult(
                    status="skipped",
                    post_id=source.post_id,
                    elapsed_seconds=time.perf_counter() - started_at,
                    error_message="already completed",
                )

            if not source.html_content or not source.html_content.strip():
                error_message = "missing html content"
                self._state.mark_failed(source, error_message)
                return PostProcessingResult(
                    status="failed",
                    post_id=source.post_id,
                    elapsed_seconds=time.perf_counter() - started_at,
                    error_message=error_message,
                )

            markdown_content = self._converter(source.html_content)
            self._state.mark_complete(source, markdown_content)
            return PostProcessingResult(
                status="completed",
                post_id=source.post_id,
                elapsed_seconds=time.perf_counter() - started_at,
            )
        except Exception as error:
            self._state.mark_failed(source, str(error))
            return PostProcessingResult(
                status="failed",
                post_id=source.post_id,
                elapsed_seconds=time.perf_counter() - started_at,
                error_message=str(error),
            )

    def _build_source(self, post: dict[str, Any]) -> PostMarkdownSource | None:
        raw_post_id = post.get("id")
        if raw_post_id is None:
            return None

        document = self._document_builder.build(
            post,
            self._url_normalizer,
            self._date_parser,
        )
        metadata = dict(document.metadata)
        metadata["document_id"] = document.id
        metadata["document_type"] = document.document_type
        metadata["published_date"] = (
            document.published_date.isoformat() if document.published_date else None
        )
        metadata["pdf_url"] = document.pdf_url
        metadata["english_url"] = document.english_url

        return PostMarkdownSource(
            post_id=int(raw_post_id),
            slug=document.id,
            title=document.title,
            source_url=document.url,
            html_content=document.content,
            source_metadata=metadata,
        )

    def _log_result(self, result: PostProcessingResult, verbose: bool) -> None:
        if result.status == "completed" and verbose:
            logger.debug(
                "Converted post %s in %.3fs",
                result.post_id,
                result.elapsed_seconds,
            )
            return
        if result.status == "failed":
            logger.warning(
                "Failed to convert post %s: %s",
                result.post_id,
                result.error_message or "unknown error",
            )
            return
        if verbose and result.error_message:
            logger.debug("Skipped post %s: %s", result.post_id, result.error_message)


__all__ = [
    "PostMarkdownExporter",
    "PostMarkdownExportStats",
]
