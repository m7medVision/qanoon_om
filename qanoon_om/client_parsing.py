from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any, Optional

etree = import_module("lxml.etree")


@dataclass
class SectionItem:
    text: Optional[str] = None
    url: Optional[str] = None


@dataclass
class ContentSection:
    title: str
    items: list[SectionItem] = field(default_factory=list)


class ContentParser:
    _LINK_PATTERN = re.compile(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
    _MORE_PATTERN = re.compile(r"<!--more-->")

    def parse(self, html_content: Optional[str]) -> list[ContentSection]:
        if not html_content:
            return []

        normalized_html = self._MORE_PATTERN.sub(
            "<hr class='more-separator'/>", html_content
        )
        tree = etree.HTML(normalized_html, parser=etree.HTMLParser(encoding="utf-8"))
        if tree is None:
            return []

        sections: list[ContentSection] = []
        for h3_element in tree.xpath("//h3"):
            section_title = "".join(h3_element.itertext()).strip()
            if not section_title:
                continue

            items: list[SectionItem] = []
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

    def _parse_p_element(self, p_element: Any) -> Optional[SectionItem]:
        link = p_element.find(".//a")
        url = link.get("href") if link is not None else None
        direct_text = " ".join(
            part.strip() for part in p_element.itertext() if part.strip()
        )

        if direct_text:
            return SectionItem(text=direct_text, url=url)

        if not direct_text:
            match = self._LINK_PATTERN.search(
                etree.tostring(p_element, encoding="unicode")
            )
            if match:
                return SectionItem(text=match.group(2).strip(), url=match.group(1))
            return SectionItem(text=direct_text, url=url)
        return None

    def _parse_li_element(self, li_element: Any) -> Optional[SectionItem]:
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


__all__ = ["ContentParser", "ContentSection", "SectionItem"]
