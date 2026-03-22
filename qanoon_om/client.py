from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from .client_documents import DocumentBuilder
from .client_http import (
    BaseURLNormalizer,
    HttpxHTTPClient,
    HttpxHTTPResponse,
    ISODateParser,
)
from .client_parsing import ContentParser, ContentSection, SectionItem
from .client_utils import (
    DownloadResult,
    MAX_PDF_FILENAME_BYTES,
    build_pdf_filename,
    describe_download_error,
    sanitize_filename_fragment,
    truncate_utf8,
)
from .interfaces import DateParser, HTTPClient, HTTPResponse, URLNormalizer
from .models import Document, SearchResult
from .progress_logger import ProgressLogger

logger = logging.getLogger(__name__)


class QanoonOMClient:
    BASE_URL = "https://qanoon.om"
    API_BASE_URL = f"{BASE_URL}/wp-json/wp/v2"
    POSTS_URL = f"{API_BASE_URL}/posts"
    POST_FIELDS = "id,slug,link,date,date_gmt,title,content,pdf_url,english_url,decree_url,acf,meta"

    def __init__(
        self,
        http_client: Optional[HTTPClient] = None,
        url_normalizer: Optional[URLNormalizer] = None,
        date_parser: Optional[DateParser] = None,
        timeout: int = 30,
    ):
        self._http_client = http_client or HttpxHTTPClient(timeout=timeout)
        self._url_normalizer = url_normalizer or BaseURLNormalizer()
        self._date_parser = date_parser or ISODateParser()
        self._document_builder = DocumentBuilder()

    @property
    def client(self) -> HTTPClient:
        return self._http_client

    @property
    def timeout(self) -> int:
        return self._http_client.timeout

    async def _get_json(self, url: str, **kwargs: Any) -> tuple[Any, HTTPResponse]:
        response = await self._http_client.get(url, **kwargs)
        return response.json(), response

    async def _get_posts(
        self, **params: Any
    ) -> tuple[list[dict[str, Any]], HTTPResponse]:
        request_params = {"_fields": self.POST_FIELDS, **params}
        posts, response = await self._get_json(self.POSTS_URL, params=request_params)
        return posts, response

    async def search(self, query: str, page: int = 1, limit: int = 20) -> SearchResult:
        posts, response = await self._get_posts(
            search=query,
            page=page,
            per_page=limit,
            orderby="relevance",
        )

        documents = [
            self._document_builder.build(post, self._url_normalizer, self._date_parser)
            for post in posts
        ]

        total_count = int(response.get_header("X-WP-Total", len(posts)))
        total_pages = int(response.get_header("X-WP-TotalPages", 1))

        return SearchResult(
            documents=documents,
            total_count=total_count,
            page=page,
            total_pages=total_pages,
        )

    async def get_document(self, document_id: str) -> Optional[Document]:
        if document_id.isdigit():
            post, _ = await self._get_json(
                f"{self.POSTS_URL}/{document_id}",
                params={"_fields": self.POST_FIELDS},
            )
            return self._document_builder.build(
                post, self._url_normalizer, self._date_parser
            )

        posts, _ = await self._get_posts(slug=document_id, per_page=1)
        if not posts:
            return None

        return self._document_builder.build(
            posts[0], self._url_normalizer, self._date_parser
        )

    async def close(self) -> None:
        await self._http_client.close()

    async def __aenter__(self) -> "QanoonOMClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()

    async def get_total_posts(self) -> int:
        _, response = await self._get_json(
            self.POSTS_URL,
            params={"_fields": "id", "per_page": 1},
        )
        return int(response.get_header("X-WP-Total", 0))

    async def get_total_pages(self, per_page: int = 100) -> int:
        total = await self.get_total_posts()
        return (total + per_page - 1) // per_page  # Ceiling division

    async def get_posts_page(
        self, page: int, per_page: int = 100
    ) -> list[dict[str, Any]]:
        posts, _ = await self._get_posts(page=page, per_page=per_page)
        return posts

    async def iter_all_posts(
        self, per_page: int = 100, delay: float = 0.5
    ) -> AsyncIterator[dict[str, Any]]:
        total_pages = await self.get_total_pages(per_page=per_page)

        for page in range(1, total_pages + 1):
            posts = await self.get_posts_page(page, per_page)
            for post in posts:
                yield post

            if page < total_pages and delay > 0:
                await asyncio.sleep(delay)

    async def iter_all_documents(
        self, per_page: int = 100, delay: float = 0.5
    ) -> AsyncIterator[Document]:
        async for post in self.iter_all_posts(per_page, delay):
            yield self._document_builder.build(
                post, self._url_normalizer, self._date_parser
            )

    async def iter_documents_with_pdfs(
        self, per_page: int = 100, delay: float = 0.5
    ) -> AsyncIterator[Document]:
        async for doc in self.iter_all_documents(per_page, delay):
            if doc.pdf_url:
                yield doc

    async def download_pdf(
        self,
        pdf_url: str,
        destination: Path,
        delay: float = 0.5,
        timeout: Optional[float] = None,
    ) -> DownloadResult:
        if delay > 0:
            await asyncio.sleep(delay)

        overall_timeout = timeout or float(self.timeout)

        try:
            await asyncio.wait_for(
                self._download_pdf_file(pdf_url, destination),
                timeout=overall_timeout,
            )
            return DownloadResult(success=True)
        except Exception as error:
            return DownloadResult(
                success=False,
                error_message=describe_download_error(error, overall_timeout),
            )

    async def _download_pdf_file(self, pdf_url: str, destination: Path) -> None:
        content = await self._fetch_pdf_content(pdf_url)
        await self._write_pdf_content(destination, content)

    async def _fetch_pdf_content(self, pdf_url: str) -> bytes:
        response = await self._http_client.get(pdf_url)
        return response.read_bytes()

    async def _write_pdf_content(self, destination: Path, content: bytes) -> None:
        await asyncio.to_thread(destination.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(destination.write_bytes, content)

    async def scrape_pdfs_to_directory(
        self,
        output_dir: Path | str = Path("Omani_Qanoon"),
        per_page: int = 100,
        state: Any = None,
        verbose: bool = False,
        pdf_timeout: float = 15.0,
    ) -> tuple[int, int]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        progress = ProgressLogger()
        total_docs = await self.get_total_posts()
        progress.start(total_docs)

        successful = 0
        failed = 0

        async for doc in self.iter_all_documents(per_page, delay=0):
            if not doc.pdf_url:
                continue

            post_id = doc.metadata.get("wp_id")
            if post_id is None:
                continue

            if state and state.is_complete(post_id):
                if verbose:
                    logger.debug("Skipping completed post %d: %s", post_id, doc.title)
                continue

            filename = build_pdf_filename(doc.title, post_id)
            destination = output_dir / filename

            start_time = time.time()
            result = await self.download_pdf(
                doc.pdf_url,
                destination,
                delay=0,
                timeout=pdf_timeout,
            )
            if result.success:
                download_time = time.time() - start_time
                progress.update(download_time)
                successful += 1
                if state:
                    state.mark_complete(post_id, doc.pdf_url, filename)

                status = progress.log_progress()
                logger.info(status)
            else:
                failed += 1
                error_message = result.error_message or "download failed"
                logger.warning("Download failed for %s: %s", doc.pdf_url, error_message)
                if state:
                    state.mark_failed(post_id, doc.pdf_url, filename, error_message)

        return successful, failed

    def _sanitize_filename(self, title: str) -> str:
        return sanitize_filename_fragment(title)


def create_client(timeout: int = 30) -> QanoonOMClient:
    return QanoonOMClient(http_client=HttpxHTTPClient(timeout=timeout))


__all__ = [
    "BaseURLNormalizer",
    "ContentParser",
    "ContentSection",
    "DocumentBuilder",
    "DownloadResult",
    "HttpxHTTPClient",
    "HttpxHTTPResponse",
    "ISODateParser",
    "MAX_PDF_FILENAME_BYTES",
    "QanoonOMClient",
    "SectionItem",
    "build_pdf_filename",
    "create_client",
    "describe_download_error",
    "sanitize_filename_fragment",
    "truncate_utf8",
]
