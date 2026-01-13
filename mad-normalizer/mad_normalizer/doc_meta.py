from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlparse

from .blocks import Block


@dataclass(frozen=True)
class MetaField:
    value: str
    confidence: float
    source: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "confidence": float(self.confidence), "source": self.source}


def extract_doc_meta(url: str | None, blocks: list[Block]) -> dict[str, Any]:
    meta: dict[str, Any] = {}

    publisher = _infer_publisher_from_url(url)
    if publisher is not None:
        meta["publisher"] = publisher.to_dict()

    doc_type = _infer_doc_type_from_url(url)
    if doc_type is not None:
        meta["doc_type"] = doc_type.to_dict()

    h1 = _extract_h1_title(blocks)
    if h1 is not None:
        meta["title"] = h1.to_dict()

    author = _extract_author(blocks)
    if author is not None:
        meta["author"] = author.to_dict()

    published_at = _extract_published_at(blocks)
    if published_at is not None:
        meta["published_at"] = published_at.to_dict()

    return meta


def _extract_h1_title(blocks: list[Block]) -> MetaField | None:
    for b in blocks:
        if b.block_type != "heading":
            continue
        if b.heading_level != 1:
            continue
        title = (b.text or "").lstrip("#").strip()
        if not title:
            continue
        return MetaField(
            value=title,
            confidence=0.90,
            source={"type": "block", "block_id": b.block_id, "method": "h1_heading"},
        )
    return None


_AUTHOR_MD_RE = re.compile(r"(?im)^\s*by\s+\[([^\]]+)\]\([^)]+\)")
_AUTHOR_PLAIN_RE = re.compile(r"(?im)^\s*by\s+([^\n|]{2,80})")


def _extract_author(blocks: list[Block]) -> MetaField | None:
    text, source_block_id = _leading_text(blocks, max_blocks=6)
    if not text:
        return None

    m = _AUTHOR_MD_RE.search(text)
    if m:
        name = m.group(1).strip()
        if name:
            return MetaField(
                value=name,
                confidence=0.80,
                source={"type": "block", "block_id": source_block_id, "method": "by_markdown_link"},
            )

    m = _AUTHOR_PLAIN_RE.search(text)
    if m:
        name = m.group(1).strip()
        if name:
            return MetaField(
                value=name,
                confidence=0.60,
                source={"type": "block", "block_id": source_block_id, "method": "by_plain"},
            )

    return None


_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_EN_DATE_RE = re.compile(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),\s*(\d{4})\b")


def _extract_published_at(blocks: list[Block]) -> MetaField | None:
    text, source_block_id = _leading_text(blocks, max_blocks=8)
    if not text:
        return None

    m = _EN_DATE_RE.search(text)
    if not m:
        return None

    month = _MONTHS.get(m.group(1).strip().lower())
    if month is None:
        return None

    try:
        dt = date(int(m.group(3)), int(month), int(m.group(2)))
    except ValueError:
        return None

    return MetaField(
        value=dt.isoformat(),
        confidence=0.70,
        source={"type": "block", "block_id": source_block_id, "method": "en_month_day_year", "raw": m.group(0)},
    )


def _infer_publisher_from_url(url: str | None) -> MetaField | None:
    if not url:
        return None
    try:
        domain = urlparse(url).netloc.lower()
    except Exception:
        return None
    if not domain:
        return None

    publisher: str | None = None
    if domain.endswith("cdata.com"):
        publisher = "CData"
    elif domain.endswith("learn.microsoft.com") or domain.endswith("azure.microsoft.com"):
        publisher = "Microsoft"
    else:
        parts = [p for p in domain.split(".") if p]
        if len(parts) >= 2:
            publisher = parts[-2].capitalize()

    if not publisher:
        return None

    return MetaField(
        value=publisher,
        confidence=0.65,
        source={"type": "domain", "domain": domain, "method": "domain_heuristic"},
    )


def _infer_doc_type_from_url(url: str | None) -> MetaField | None:
    if not url:
        return None
    parsed = urlparse(url)
    domain = (parsed.netloc or "").lower()
    path = (parsed.path or "").lower()

    if "/blog/" in path:
        return MetaField(value="blog", confidence=0.90, source={"type": "url", "method": "path_contains_/blog/"})
    if "/pricing/" in path or "/pricing/details/" in path:
        return MetaField(value="pricing", confidence=0.80, source={"type": "url", "method": "path_contains_pricing"})
    if domain.endswith("learn.microsoft.com"):
        return MetaField(
            value="documentation",
            confidence=0.85,
            source={"type": "domain", "domain": domain, "method": "learn_microsoft"},
        )
    return None


def _leading_text(blocks: list[Block], *, max_blocks: int) -> tuple[str, str | None]:
    texts: list[str] = []
    source_block_id: str | None = None
    for b in blocks[:max_blocks]:
        if b.block_type not in ("paragraph", "list", "heading"):
            continue
        if source_block_id is None:
            source_block_id = b.block_id
        texts.append(b.text)
    return "\n".join(texts), source_block_id

