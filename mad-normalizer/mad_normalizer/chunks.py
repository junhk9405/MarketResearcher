from __future__ import annotations

from dataclasses import dataclass

from .blocks import Block
from .hashing import sha256_prefixed, sha256_text


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    block_ids: tuple[str, ...]
    heading_path: tuple[str, ...]
    text: str
    text_normalized: str | None
    char_start: int
    char_end: int
    hash: str
    why_index: str | None


def build_chunks(
    doc_id: str,
    blocks: list[Block],
    *,
    target_chunk_tokens: int,
    max_chunk_tokens: int,
    overlap_blocks: int,
    config_fingerprint: str,
) -> tuple[list[Chunk], tuple[str, ...]]:
    warnings: list[str] = []
    chunks: list[Chunk] = []

    idx = 0
    while idx < len(blocks):
        current: list[Block] = []
        current_tokens = 0

        start_idx = idx
        while idx < len(blocks):
            block = blocks[idx]
            if current and block.block_type == "heading":
                break
            tokens = _estimate_tokens(block.text)
            if current and (current_tokens + tokens > max_chunk_tokens):
                break
            current.append(block)
            current_tokens += tokens
            idx += 1
            if current_tokens >= target_chunk_tokens:
                break

        if not current:
            block = blocks[idx]
            current = [block]
            idx += 1
            warnings.append("single_block_exceeds_max_chunk_tokens")

        chunk_text = "\n\n".join(b.text for b in current).strip()
        heading_path = current[0].heading_path if current else tuple()
        char_start = current[0].char_start
        char_end = current[-1].char_end

        block_ids = tuple(b.block_id for b in current)
        stable_id = _make_chunk_id(doc_id, block_ids, config_fingerprint)
        chunks.append(
            Chunk(
                chunk_id=stable_id,
                block_ids=block_ids,
                heading_path=heading_path,
                text=chunk_text,
                text_normalized=None,
                char_start=char_start,
                char_end=char_end,
                hash=sha256_prefixed(chunk_text),
                why_index=None,
            )
        )

        if overlap_blocks > 0 and idx < len(blocks) and blocks[idx].block_type != "heading":
            overlap = current[-overlap_blocks:]
            idx = max(start_idx + 1, idx - len(overlap))

    return chunks, tuple(warnings)


def _estimate_tokens(text: str) -> int:
    return len(text.split())


def _make_chunk_id(doc_id: str, block_ids: tuple[str, ...], config_fingerprint: str) -> str:
    base = f"{doc_id}|{config_fingerprint}|{','.join(block_ids)}"
    return f"chunk-{sha256_text(base)[:8]}"
