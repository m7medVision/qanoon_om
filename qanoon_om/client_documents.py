from __future__ import annotations

from importlib import import_module
from typing import Any, Optional

etree = import_module("lxml.etree")

from .client_parsing import ContentParser
from .interfaces import DateParser, URLNormalizer
from .models import Document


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

    def _parse_html(self, html_content: Optional[str]) -> Optional[Any]:
        if not html_content:
            return None
        return etree.HTML(html_content, parser=etree.HTMLParser(encoding="utf-8"))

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
        tree = self._parse_html(html_content)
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

        tree = self._parse_html(html_content)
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
                "title": section.title,
                "items": [
                    {"text": item.text, "url": item.url}
                    for item in section.items
                    if item.text or item.url
                ],
            }
            for section in sections
            if section.items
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


__all__ = ["DocumentBuilder"]
