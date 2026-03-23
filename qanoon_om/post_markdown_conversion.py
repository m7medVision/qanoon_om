from __future__ import annotations

from collections.abc import Callable, Mapping
from importlib import import_module
from typing import Any

from markdownify import ATX, markdownify as markdownify_html

etree = import_module("lxml.etree")

DEFAULT_MARKDOWN_OPTIONS = {
    "heading_style": ATX,
    "bullets": "-",
    "strip": ["script", "style"],
    "wrap": False,
}


def build_markdown_options(
    overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    options = dict(DEFAULT_MARKDOWN_OPTIONS)
    if overrides:
        options.update(dict(overrides))
    if "strip" in options and "convert" in options:
        raise ValueError("strip and convert options cannot be used together")
    return options


def sanitize_post_html(html_content: str | None) -> str:
    if html_content is None:
        return ""
    if not isinstance(html_content, str):
        raise TypeError("html_content must be a string or None")

    normalized_html = html_content.strip()
    if not normalized_html:
        return ""

    tree = etree.HTML(normalized_html, parser=etree.HTMLParser(encoding="utf-8"))
    if tree is None:
        return normalized_html

    for node in tree.xpath("//script|//style"):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)

    body = tree.find("body")
    if body is None:
        return normalized_html

    return "".join(_serialize_body_fragments(body)).strip()


def convert_post_html_to_markdown(
    html_content: str | None,
    *,
    options: Mapping[str, Any] | None = None,
    converter: Callable[..., str] = markdownify_html,
) -> str:
    sanitized_html = sanitize_post_html(html_content)
    if not sanitized_html:
        return ""

    markdown = converter(sanitized_html, **build_markdown_options(options))
    return normalize_markdown_output(markdown)


def normalize_markdown_output(markdown: str) -> str:
    return markdown.replace("\r\n", "\n").strip()


def _serialize_body_fragments(body: Any) -> list[str]:
    fragments: list[str] = []
    if body.text and body.text.strip():
        fragments.append(body.text)
    for child in body:
        fragments.append(etree.tostring(child, encoding="unicode"))
    return fragments


__all__ = [
    "DEFAULT_MARKDOWN_OPTIONS",
    "build_markdown_options",
    "convert_post_html_to_markdown",
    "normalize_markdown_output",
    "sanitize_post_html",
]
