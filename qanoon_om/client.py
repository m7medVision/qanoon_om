import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, List, Optional
from urllib.parse import urljoin

import httpx
from lxml import etree

from .interfaces import DateParser, HTTPClient, HTTPResponse, URLNormalizer
from .models import Document, SearchResult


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
        response.raise_for_status()
        return HttpxHTTPResponse(response)

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()


class DocumentBuilder:
    _PDF_URL_PATHS = (
        ("pdf_url",),
        ("pdfUrl",),
        ("acf", "pdf_url"),
        ("acf", "pdfUrl"),
        ("meta", "pdf_url"),
        ("meta", "pdfUrl"),
    )
    _ENGLISH_URL_PATHS = (
        ("english_url",),
        ("englishUrl",),
        ("decree_url",),
        ("decreeUrl",),
        ("acf", "english_url"),
        ("acf", "englishUrl"),
        ("acf", "decree_url"),
        ("acf", "decreeUrl"),
        ("meta", "english_url"),
        ("meta", "englishUrl"),
        ("meta", "decree_url"),
        ("meta", "decreeUrl"),
    )

    def __init__(self, content_parser: Optional[ContentParser] = None):
        self._content_parser = content_parser or ContentParser()

    def _get_rendered_value(self, value: Any) -> Optional[str]:
        if isinstance(value, dict):
            rendered = value.get("rendered")
            return str(rendered) if rendered else None
        if value:
            return str(value)
        return None

    def _get_nested_value(
        self, data: dict[str, Any], path: tuple[str, ...]
    ) -> Optional[str]:
        current: Any = data
        for key in path:
            if not isinstance(current, dict):
                return None
            current = current.get(key)
            if current is None:
                return None

        if current:
            return str(current)
        return None

    def _get_first_value(
        self, data: dict[str, Any], paths: tuple[tuple[str, ...], ...]
    ) -> Optional[str]:
        for path in paths:
            value = self._get_nested_value(data, path)
            if value:
                return value
        return None

    def _extract_anchor_href_by_class(
        self, html_content: Optional[str], class_name: str
    ) -> Optional[str]:
        if not html_content:
            return None

        tree = etree.HTML(html_content, parser=etree.HTMLParser(encoding="utf-8"))
        if tree is None:
            return None

        hrefs = tree.xpath(
            "//a[contains(concat(' ', normalize-space(@class), ' '), $cls)]/@href",
            cls=f" {class_name} ",
        )
        if hrefs:
            return str(hrefs[0])

        return None

    def _extract_pdf_href_from_content(
        self, html_content: Optional[str]
    ) -> Optional[str]:
        pdf_link = self._extract_anchor_href_by_class(html_content, "pdf-link")
        if pdf_link:
            return pdf_link

        if not html_content:
            return None

        tree = etree.HTML(html_content, parser=etree.HTMLParser(encoding="utf-8"))
        if tree is None:
            return None

        hrefs = tree.xpath(
            "//a[contains(translate(@href, 'PDF', 'pdf'), '.pdf')]/@href"
        )
        if hrefs:
            return str(hrefs[0])

        return None

    def build(
        self,
        post: dict[str, Any],
        url_normalizer: URLNormalizer,
        date_parser: DateParser,
    ) -> Document:
        pdf_url = self._get_first_value(post, self._PDF_URL_PATHS)
        english_url = self._get_first_value(post, self._ENGLISH_URL_PATHS)
        content = self._get_rendered_value(post.get("content"))

        if not pdf_url:
            pdf_url = self._extract_pdf_href_from_content(content)
        if not english_url:
            english_url = self._extract_anchor_href_by_class(content, "decree-link")

        if pdf_url:
            pdf_url = url_normalizer.normalize(pdf_url)
        if english_url:
            english_url = url_normalizer.normalize(english_url)

        title = self._get_rendered_value(post.get("title")) or "Unknown"

        sections = self._content_parser.parse(content)
        sections_data = [
            {
                "title": s.title,
                "items": [
                    {"text": i.text, "url": i.url} for i in s.items if i.text or i.url
                ],
            }
            for s in sections
            if s.items
        ]

        return Document(
            id=post.get("slug") or str(post.get("id", "")),
            title=title,
            url=url_normalizer.normalize(post.get("link", "")),
            document_type="document",
            published_date=date_parser.parse(post.get("date") or post.get("date_gmt")),
            content=content,
            pdf_url=pdf_url,
            english_url=english_url,
            metadata={"wp_id": post.get("id"), "sections": sections_data},
        )


@dataclass
class SectionItem:
    text: Optional[str] = None
    url: Optional[str] = None


@dataclass
class ContentSection:
    title: str
    items: List[SectionItem] = field(default_factory=list)


class ContentParser:
    _LINK_PATTERN = re.compile(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
    _MORE_PATTERN = re.compile(r"<!--more-->")

    def parse(self, html_content: Optional[str]) -> List[ContentSection]:
        if not html_content:
            return []

        html_content = self._MORE_PATTERN.sub(
            "<hr class='more-separator'/>", html_content
        )
        sections: List[ContentSection] = []
        tree = etree.HTML(html_content, parser=etree.HTMLParser(encoding="utf-8"))

        if tree is None:
            return []

        for h3_element in tree.xpath("//h3"):
            section_title = "".join(h3_element.itertext()).strip()
            if not section_title:
                continue

            items: List[SectionItem] = []
            for sibling in h3_element.itersiblings():
                if sibling.tag == "h3":
                    break
                if sibling.tag == "p":
                    item = self._parse_p_element(sibling)
                    if item:
                        items.append(item)
                elif sibling.tag == "ul":
                    for li in sibling.xpath(".//li"):
                        li_item = self._parse_li_element(li)
                        if li_item:
                            items.append(li_item)

            sections.append(ContentSection(title=section_title, items=items))

        return sections

    def _parse_p_element(self, p_element: etree._Element) -> Optional[SectionItem]:
        text_parts: List[str] = []
        url: Optional[str] = None

        for child in p_element:
            if child.tag == "a":
                if url is None:
                    url = child.get("href")
                text_parts.append("".join(child.itertext()).strip())
            elif child.tag is etree.Comment:
                continue
            else:
                text_parts.append("".join(child.itertext()).strip())

        text = "".join(text_parts).strip()
        direct_text = "".join(p_element.itertext()).strip()
        if not text and direct_text:
            match = self._LINK_PATTERN.search(
                etree.tostring(p_element, encoding="unicode")
            )
            if match:
                return SectionItem(text=match.group(2).strip(), url=match.group(1))
            return SectionItem(text=direct_text, url=url)
        elif text or direct_text:
            return SectionItem(text=text or direct_text, url=url)
        return None

    def _parse_li_element(self, li_element: etree._Element) -> Optional[SectionItem]:
        link = li_element.find(".//a")
        if link is not None:
            url = link.get("href")
            text = "".join(link.itertext()).strip()
            if not text:
                text = "".join(li_element.itertext()).strip()
            return SectionItem(text=text, url=url)
        text = "".join(li_element.itertext()).strip()
        if text:
            return SectionItem(text=text, url=None)
        return None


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
    ):
        self._http_client = http_client or HttpxHTTPClient()
        self._url_normalizer = url_normalizer or BaseURLNormalizer()
        self._date_parser = date_parser or ISODateParser()
        self._document_builder = DocumentBuilder()

    @property
    def client(self):
        return self._http_client

    @property
    def timeout(self):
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

    async def close(self):
        await self._http_client.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()


def create_client(timeout: int = 30) -> QanoonOMClient:
    return QanoonOMClient(http_client=HttpxHTTPClient(timeout=timeout))
