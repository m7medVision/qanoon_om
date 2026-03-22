from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urljoin

import httpx

from .interfaces import DateParser, HTTPClient, HTTPResponse, URLNormalizer


class BaseURLNormalizer(URLNormalizer):
    def __init__(self, base_url: str = "https://qanoon.om"):
        self.base_url = base_url

    def normalize(self, url: str) -> str:
        if not url:
            return ""
        normalized = urljoin(self.base_url, url)
        if normalized.startswith("http://"):
            return "https://" + normalized[len("http://") :]
        return normalized


class ISODateParser(DateParser):
    def parse(self, value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None


class HttpxHTTPResponse(HTTPResponse):
    def __init__(self, response: httpx.Response):
        self._response = response

    def json(self) -> Any:
        return self._response.json()

    def get_header(self, name: str, default: Any = None) -> Any:
        return self._response.headers.get(name, default)

    def read_bytes(self) -> bytes:
        return self._response.content


class HttpxHTTPClient(HTTPClient):
    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; QanoonOMClient/1.0)",
                "Accept-Language": "ar-SA,ar;q=0.9",
            },
            timeout=timeout,
            follow_redirects=True,
        )

    @property
    def is_closed(self) -> bool:
        return self._client.is_closed

    async def get(self, url: str, **kwargs: Any) -> HTTPResponse:
        response = await self._client.get(url, **kwargs)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "1")
            try:
                wait_time = int(retry_after)
            except ValueError:
                wait_time = 1
            await asyncio.sleep(wait_time)
            response = await self._client.get(url, **kwargs)

        response.raise_for_status()
        return HttpxHTTPResponse(response)

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "HttpxHTTPClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()


__all__ = [
    "BaseURLNormalizer",
    "HttpxHTTPClient",
    "HttpxHTTPResponse",
    "ISODateParser",
]
