from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Optional

import httpx

MAX_PDF_FILENAME_BYTES = 240


@dataclass(frozen=True)
class DownloadResult:
    success: bool
    error_message: Optional[str] = None


def describe_download_error(error: Exception, timeout: float) -> str:
    if isinstance(error, (asyncio.TimeoutError, httpx.TimeoutException)):
        return f"timeout after {timeout:.1f}s"
    message = str(error).strip()
    return message or error.__class__.__name__


def sanitize_filename_fragment(title: str) -> str:
    sanitized = re.sub(r'[<>:"/\\|?*]', "_", title)
    sanitized = re.sub(r"\s+", "_", sanitized)
    return sanitized.strip("_") or "untitled"


def truncate_utf8(value: str, max_bytes: int) -> str:
    if max_bytes <= 0:
        return ""

    current_size = 0
    chars: list[str] = []
    for char in value:
        char_size = len(char.encode("utf-8"))
        if current_size + char_size > max_bytes:
            break
        chars.append(char)
        current_size += char_size
    return "".join(chars)


def build_pdf_filename(
    title: str,
    post_id: Optional[int],
    max_bytes: int = MAX_PDF_FILENAME_BYTES,
) -> str:
    suffix = f"_{post_id}.pdf" if post_id is not None else ".pdf"
    available_bytes = max_bytes - len(suffix.encode("utf-8"))
    base_name = sanitize_filename_fragment(title)
    truncated = truncate_utf8(base_name, available_bytes).strip("._")
    return f"{truncated or 'untitled'}{suffix}"


__all__ = [
    "DownloadResult",
    "MAX_PDF_FILENAME_BYTES",
    "build_pdf_filename",
    "describe_download_error",
    "sanitize_filename_fragment",
    "truncate_utf8",
]
