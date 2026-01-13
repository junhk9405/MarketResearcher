from __future__ import annotations

import re
from urllib.parse import urlparse

from .blocks import Block


_IMAGE_LINE_RE = re.compile(r"^\s*!\[[^\]]*\]\([^)]+\)\s*$")
_LINKED_IMAGE_LINE_RE = re.compile(r"^\s*\[\s*!\[[^\]]*\]\([^)]+\)\s*\]\([^)]+\)\s*$")

_CTA_PATTERNS = [
    r"\bfree trial\b",
    r"\btry\b.*\bfree\b",
    r"\bget a trial\b",
    r"\bsign up\b",
    r"\bstart learning\b",
    r"\bbuy now\b",
    r"\bbook a demo\b",
    r"\brequest a pricing quote\b",
    r"\bchat with sales\b",
]
_CTA_RE = re.compile("|".join(f"(?:{p})" for p in _CTA_PATTERNS), re.IGNORECASE)


def infer_block_tags(block: Block, *, url: str | None = None) -> list[str]:
    tags: set[str] = set()
    text = block.text or ""
    text_stripped = text.strip()

    if block.block_type == "other" and (_IMAGE_LINE_RE.match(text_stripped) or _LINKED_IMAGE_LINE_RE.match(text_stripped)):
        tags.add("image")

    if _looks_like_breadcrumb_or_nav(block):
        tags.add("nav")

    if _is_promotional(block):
        tags.add("promotional")

    if url:
        doc_type = _doc_type_hint(url)
        if doc_type:
            tags.add(f"doc:{doc_type}")

    return sorted(tags)


def infer_chunk_tags(block_tags: list[list[str]]) -> list[str]:
    merged: set[str] = set()
    for tags in block_tags:
        for t in tags:
            merged.add(t)
    return sorted(merged)


def is_image_block(block: Block) -> bool:
    text_stripped = (block.text or "").strip()
    return block.block_type == "other" and (
        _IMAGE_LINE_RE.match(text_stripped) is not None or _LINKED_IMAGE_LINE_RE.match(text_stripped) is not None
    )


def _looks_like_breadcrumb_or_nav(block: Block) -> bool:
    if block.heading_path:
        return False
    if block.block_type not in ("list", "paragraph"):
        return False
    text = block.text or ""
    md_links = len(re.findall(r"\[[^\]]+\]\([^)]+\)", text))
    words = max(1, len(text.split()))
    link_density = md_links / words
    if md_links >= 2 and link_density > 0.25 and len(text) < 250:
        return True
    if md_links == 1 and "blog" in text.lower() and len(text) < 140:
        return True
    return False


def _is_promotional(block: Block) -> bool:
    for title in block.heading_path:
        if _CTA_RE.search(title):
            return True
        if title.strip().lower().startswith("try "):
            return True
    if block.block_type == "heading":
        heading_text = (block.text or "").lstrip("#").strip()
        if heading_text.lower().startswith("try "):
            return True
    if _CTA_RE.search(block.text or ""):
        return True
    return False


def _doc_type_hint(url: str) -> str | None:
    parsed = urlparse(url)
    domain = (parsed.netloc or "").lower()
    path = (parsed.path or "").lower()
    if "/blog/" in path:
        return "blog"
    if domain.endswith("learn.microsoft.com"):
        return "doc"
    if "/pricing/" in path:
        return "pricing"
    return None

