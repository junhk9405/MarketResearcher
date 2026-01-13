from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlparse

from .blocks import Block
from .hashing import sha256_prefixed, sha256_text


@dataclass(frozen=True)
class RetrievalChunk:
    retrieval_chunk_id: str
    block_ids: tuple[str, ...]
    heading_path: tuple[str, ...]
    text: str
    search_prefix: str
    search_text: str
    char_start: int
    char_end: int
    text_hash: str
    search_hash: str
    tags: tuple[str, ...]


def build_retrieval_chunks(
    *,
    doc_id: str,
    url: str | None,
    title: str | None,
    published_at: str | None,
    crawled_at: str | None,
    blocks: list[Block],
    block_tags_by_id: dict[str, list[str]],
    target_chunk_tokens: int,
    max_chunk_tokens: int,
    min_chunk_tokens: int,
    config_fingerprint: str,
    exclude_tags: tuple[str, ...] = ("image", "nav", "promotional"),
) -> tuple[list[RetrievalChunk], tuple[str, ...]]:
    excluded_block_count = 0
    eligible: list[Block] = []
    for b in blocks:
        tags = block_tags_by_id.get(b.block_id, [])
        if any(t in tags for t in exclude_tags):
            excluded_block_count += 1
            continue
        eligible.append(b)

    warnings: list[str] = []
    if excluded_block_count:
        warnings.append(f"retrieval_blocks_excluded_by_tag:{excluded_block_count}")

    parts: list[list[Block]] = []
    current: list[Block] = []
    current_tokens = 0
    current_heading_path: tuple[str, ...] | None = None

    def flush() -> None:
        nonlocal current, current_tokens, current_heading_path
        if current:
            parts.append(current)
        current = []
        current_tokens = 0
        current_heading_path = None

    for block in eligible:
        hp = block.heading_path
        block_tokens = _estimate_tokens(block.text)
        if block_tokens > max_chunk_tokens:
            warnings.append("retrieval_single_block_exceeds_max_chunk_tokens")

        if current and hp != current_heading_path:
            flush()

        if not current:
            current_heading_path = hp

        if current and current_tokens + block_tokens > max_chunk_tokens:
            flush()
            current_heading_path = hp

        current.append(block)
        current_tokens += block_tokens

        if current_tokens >= target_chunk_tokens:
            flush()

    flush()

    merged_parts: list[list[Block]] = []
    merged_below_min = 0
    for part in parts:
        part_tokens = _estimate_tokens("\n\n".join(b.text for b in part))
        if (
            merged_parts
            and part_tokens < min_chunk_tokens
            and part[0].heading_path == merged_parts[-1][0].heading_path
            and _estimate_tokens("\n\n".join(b.text for b in merged_parts[-1] + part)) <= max_chunk_tokens
        ):
            merged_parts[-1].extend(part)
        else:
            merged_parts.append(part)
            if part_tokens < min_chunk_tokens:
                merged_below_min += 1

    if merged_below_min:
        warnings.append(f"retrieval_chunks_below_min_tokens:{merged_below_min}")

    retrieval_chunks: list[RetrievalChunk] = []
    dropped_heading_only = 0
    for part in merged_parts:
        if not part:
            continue
        if len(part) == 1 and part[0].block_type == "heading":
            dropped_heading_only += 1
            continue

        chunk_text = "\n\n".join(b.text for b in part).strip()
        heading_path = part[0].heading_path
        char_start = part[0].char_start
        char_end = part[-1].char_end
        block_ids = tuple(b.block_id for b in part)

        tags = _merge_tags(block_ids, block_tags_by_id)
        prefix = _make_search_prefix(
            title=title,
            heading_path=heading_path,
            url=url,
            published_at=published_at,
            crawled_at=crawled_at,
        )
        search_text = f"{prefix}\n\n{chunk_text}".strip() if prefix else chunk_text

        stable_id = _make_retrieval_chunk_id(doc_id, block_ids, config_fingerprint)
        retrieval_chunks.append(
            RetrievalChunk(
                retrieval_chunk_id=stable_id,
                block_ids=block_ids,
                heading_path=heading_path,
                text=chunk_text,
                search_prefix=prefix,
                search_text=search_text,
                char_start=char_start,
                char_end=char_end,
                text_hash=sha256_prefixed(chunk_text),
                search_hash=sha256_prefixed(search_text),
                tags=tuple(tags),
            )
        )

    if dropped_heading_only:
        warnings.append(f"retrieval_heading_only_chunks_dropped:{dropped_heading_only}")

    return retrieval_chunks, tuple(warnings)


def _estimate_tokens(text: str) -> int:
    return len((text or "").split())


def _make_retrieval_chunk_id(doc_id: str, block_ids: tuple[str, ...], config_fingerprint: str) -> str:
    base = f"{doc_id}|{config_fingerprint}|{','.join(block_ids)}"
    return f"rchunk-{sha256_text(base)[:8]}"


def _merge_tags(block_ids: Iterable[str], block_tags_by_id: dict[str, list[str]]) -> list[str]:
    merged: set[str] = set()
    for bid in block_ids:
        for t in block_tags_by_id.get(bid, []):
            merged.add(t)
    return sorted(merged)


def _make_search_prefix(
    *,
    title: str | None,
    heading_path: tuple[str, ...],
    url: str | None,
    published_at: str | None,
    crawled_at: str | None,
) -> str:
    parts: list[str] = []
    title_s = (title or "").strip()
    if title_s:
        parts.append(title_s)

    if heading_path:
        heading_display = heading_path
        if title_s and heading_path and heading_path[0].strip().lower() == title_s.lower():
            heading_display = heading_path[1:]
        if heading_display:
            parts.append(" / ".join(heading_display))

    domain = _domain_hint(url)
    if domain:
        parts.append(domain)

    date_part = ""
    if published_at and str(published_at).strip():
        date_part = f"published:{published_at}"
    elif crawled_at and str(crawled_at).strip():
        date_part = f"crawled:{crawled_at}"
    if date_part:
        parts.append(date_part)

    return " > ".join(parts)


def _domain_hint(url: str | None) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    domain = (parsed.netloc or "").strip().lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain
