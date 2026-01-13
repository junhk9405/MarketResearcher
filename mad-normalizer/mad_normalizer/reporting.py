from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from .config import NormalizerConfig


def format_text_report(input_path: Path, normalized: dict[str, Any], config: NormalizerConfig) -> str:
    qr = normalized.get("quality_report") or {}
    blocks = normalized.get("blocks") or []
    retrieval_chunks = normalized.get("retrieval_chunks") or []
    chunks = normalized.get("chunks") or []
    main_text = normalized.get("main_text") or ""

    lines: list[str] = []
    lines.append("=" * 80)
    lines.append(f"INPUT: {input_path}")
    lines.append(f"doc_id: {normalized.get('doc_id')}")
    lines.append(f"url: {normalized.get('url')}")
    if normalized.get("title"):
        lines.append(f"title: {normalized.get('title')}")
    if normalized.get("published_at"):
        lines.append(f"published_at: {normalized.get('published_at')}")
    if normalized.get("author"):
        lines.append(f"author: {normalized.get('author')}")
    if normalized.get("publisher"):
        lines.append(f"publisher: {normalized.get('publisher')}")
    lines.append(f"language: {normalized.get('language')}")
    lines.append(
        f"main_text_chars: {len(main_text)} | removed_ratio: {qr.get('boilerplate_removed_ratio'):.3f} | "
        f"avg_link_density: {qr.get('avg_link_density'):.3f}"
    )
    lines.append(
        f"duplicate_blocks_removed: {qr.get('duplicate_blocks_removed')} | "
        f"retrieval_chunk_count: {qr.get('retrieval_chunk_count')} | chunk_count: {qr.get('chunk_count')}"
    )
    if qr.get("warnings"):
        lines.append(f"warnings: {', '.join(qr.get('warnings'))}")
    lines.append("")

    lines.append("[Main Text Preview]")
    lines.append(_preview(main_text, 800))
    lines.append("")

    lines.append("[Blocks]")
    for b in blocks[:50]:
        heading_path = "/".join((b.get("heading_path") or [])[:4])
        lines.append(
            f"- {b.get('block_id')} | {b.get('block_type'):9} | chars={len(b.get('text') or ''):5} | "
            f"path={heading_path}"
        )
    if len(blocks) > 50:
        lines.append(f"... ({len(blocks) - 50} more blocks)")
    lines.append("")

    lines.append("[Chunks]")
    for c in chunks[:20]:
        text = c.get("text") or ""
        lines.append(
            f"- {c.get('chunk_id')} | blocks={len(c.get('block_ids') or [])} | chars={len(text):5} | "
            f"path={'/'.join((c.get('heading_path') or [])[:4])}"
        )
        lines.append(f"  preview: {_preview(text, 240)}")
    if len(chunks) > 20:
        lines.append(f"... ({len(chunks) - 20} more chunks)")

    lines.append("")
    lines.append("[Retrieval Chunks]")
    for c in retrieval_chunks[:10]:
        text = c.get("search_text") or c.get("text") or ""
        lines.append(
            f"- {c.get('retrieval_chunk_id')} | blocks={len(c.get('block_ids') or [])} | chars={len(text):5} | "
            f"path={'/'.join((c.get('heading_path') or [])[:4])}"
        )
        lines.append(f"  preview: {_preview(text, 240)}")
    if len(retrieval_chunks) > 10:
        lines.append(f"... ({len(retrieval_chunks) - 10} more retrieval chunks)")

    lines.append("")
    lines.append(
        "[Config] "
        f"target={config.target_chunk_tokens}, max={config.max_chunk_tokens}, overlap_blocks={config.overlap_blocks}, "
        f"retrieval_target={config.retrieval_target_chunk_tokens}, retrieval_max={config.retrieval_max_chunk_tokens}, "
        f"retrieval_min={config.retrieval_min_chunk_tokens}, "
        f"min_paragraph_chars={config.min_paragraph_chars}, link_density_threshold={config.link_density_threshold}, "
        f"boilerplate_keywords={len(config.boilerplate_keywords)}, language_detect={config.language_detect}"
    )
    lines.append("=" * 80)
    return "\n".join(lines)


def _preview(text: str, max_chars: int) -> str:
    s = " ".join((text or "").split())
    if len(s) <= max_chars:
        return s
    return s[: max_chars - 3] + "..."
