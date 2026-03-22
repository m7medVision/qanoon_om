from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional


class URLNormalizer(ABC):
    @abstractmethod
    def normalize(self, url: str) -> str:
        pass


class DateParser(ABC):
    @abstractmethod
    def parse(self, value: Optional[str]) -> Optional[datetime]:
        pass


class HTTPResponse(ABC):
    @abstractmethod
    def json(self) -> Any:
        pass

    @abstractmethod
    def get_header(self, name: str, default: Any = None) -> Any:
        pass

    @abstractmethod
    def read_bytes(self) -> bytes:
        pass


class HTTPClient(ABC):
    timeout: int

    @property
    @abstractmethod
    def is_closed(self) -> bool:
        pass

    @abstractmethod
    async def get(self, url: str, **kwargs: Any) -> HTTPResponse:
        pass

    @abstractmethod
    async def close(self) -> None:
        pass
