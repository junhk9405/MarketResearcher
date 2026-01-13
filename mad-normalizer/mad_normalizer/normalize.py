from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .blocks import build_blocks
from .boilerplate import filter_boilerplate_sections
from .chunks import build_chunks
from .config import NormalizerConfig
from .doc_meta import extract_doc_meta
from .dedup import deduplicate_blocks
from .hashing import sha256_prefixed
from .language import detect_language
from .main_text import extract_main_text
from .retrieval_chunks import build_retrieval_chunks
from .tags import infer_block_tags, infer_chunk_tags, is_image_block


def normalize_document(doc: dict[str, Any], config: NormalizerConfig) -> dict[str, Any]:
    doc_id = str(doc.get("doc_id") or doc.get("id") or "")
    url = doc.get("url")
    crawled_at = doc.get("crawled_at")
    title = doc.get("title")
    published_at = doc.get("published_at")
    cleaned_text = doc.get("cleaned_text") or ""

    main_res = extract_main_text(str(cleaned_text), config)
    main_text = main_res.main_text

    blocks_all = build_blocks(main_text, enable_normalized=True)
    blocks_all, boilerplate_blocks_removed = filter_boilerplate_sections(blocks_all)
    blocks_all, duplicate_removed = deduplicate_blocks(blocks_all)

    image_blocks = [b for b in blocks_all if is_image_block(b)]
    blocks_for_chunks = [b for b in blocks_all if not is_image_block(b)]

    config_fingerprint = json.dumps(
        {
            "target_chunk_tokens": config.target_chunk_tokens,
            "max_chunk_tokens": config.max_chunk_tokens,
            "overlap_blocks": config.overlap_blocks,
            "min_paragraph_chars": config.min_paragraph_chars,
            "link_density_threshold": config.link_density_threshold,
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    chunks, chunk_warnings = build_chunks(
        doc_id=doc_id,
        blocks=blocks_for_chunks,
        target_chunk_tokens=config.target_chunk_tokens,
        max_chunk_tokens=config.max_chunk_tokens,
        overlap_blocks=config.overlap_blocks,
        config_fingerprint=config_fingerprint,
    )

    warnings = list(main_res.warnings)
    warnings.extend(chunk_warnings)
    if boilerplate_blocks_removed > 0:
        warnings.append(f"boilerplate_blocks_removed:{boilerplate_blocks_removed}")
    if image_blocks:
        warnings.append(f"image_blocks_excluded_from_chunks:{len(image_blocks)}")

    language = detect_language(main_text) if config.language_detect else "unknown"

    doc_meta = extract_doc_meta(url, blocks_all)
    if (title is None or str(title).strip() == "") and isinstance(doc_meta.get("title"), dict):
        title = doc_meta["title"].get("value")
    if (published_at is None or str(published_at).strip() == "") and isinstance(doc_meta.get("published_at"), dict):
        published_at = doc_meta["published_at"].get("value")
    author = doc_meta.get("author", {}).get("value") if isinstance(doc_meta.get("author"), dict) else None
    publisher = doc_meta.get("publisher", {}).get("value") if isinstance(doc_meta.get("publisher"), dict) else None

    block_dicts: list[dict[str, Any]] = []
    block_tags_by_id: dict[str, list[str]] = {}
    for b in blocks_all:
        d = _block_to_dict(b)
        tags = infer_block_tags(b, url=url)
        if tags:
            d["tags"] = tags
        block_tags_by_id[d["block_id"]] = tags
        block_dicts.append(d)

    retrieval_config_fingerprint = json.dumps(
        {
            "retrieval_target_chunk_tokens": config.retrieval_target_chunk_tokens,
            "retrieval_max_chunk_tokens": config.retrieval_max_chunk_tokens,
            "retrieval_min_chunk_tokens": config.retrieval_min_chunk_tokens,
            "exclude_tags": ["image", "nav", "promotional"],
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    retrieval_chunks, retrieval_warnings = build_retrieval_chunks(
        doc_id=doc_id,
        url=url,
        title=title,
        published_at=published_at,
        crawled_at=crawled_at,
        blocks=blocks_all,
        block_tags_by_id=block_tags_by_id,
        target_chunk_tokens=config.retrieval_target_chunk_tokens,
        max_chunk_tokens=config.retrieval_max_chunk_tokens,
        min_chunk_tokens=config.retrieval_min_chunk_tokens,
        config_fingerprint=retrieval_config_fingerprint,
    )

    retrieval_chunk_dicts: list[dict[str, Any]] = []
    for rc in retrieval_chunks:
        d = _retrieval_chunk_to_dict(rc)
        if d["block_ids"]:
            d["block_id_start"] = d["block_ids"][0]
            d["block_id_end"] = d["block_ids"][-1]
        retrieval_chunk_dicts.append(d)

    chunk_dicts: list[dict[str, Any]] = []
    for c in chunks:
        d = _chunk_to_dict(c)
        if d["block_ids"]:
            d["block_id_start"] = d["block_ids"][0]
            d["block_id_end"] = d["block_ids"][-1]
        d["tags"] = infer_chunk_tags([block_tags_by_id.get(bid, []) for bid in d["block_ids"]])
        chunk_dicts.append(d)

    warnings.extend(retrieval_warnings)

    return {
        "doc_id": doc_id,
        "url": url,
        "crawled_at": crawled_at,
        "title": title,
        "published_at": published_at,
        "author": author,
        "publisher": publisher,
        "doc_meta": doc_meta,
        "language": language,
        "main_text": main_text,
        "main_text_hash": sha256_prefixed(main_text),
        "blocks": block_dicts,
        "retrieval_chunks": retrieval_chunk_dicts,
        "chunks": chunk_dicts,
        "quality_report": {
            "boilerplate_removed_ratio": float(main_res.removed_ratio),
            "duplicate_blocks_removed": int(duplicate_removed),
            "avg_link_density": float(main_res.avg_link_density),
            "chunk_count": int(len(chunks)),
            "retrieval_chunk_count": int(len(retrieval_chunks)),
            "warnings": warnings,
        },
    }


def normalize_corpus(docs: list[dict[str, Any]], config: NormalizerConfig) -> list[dict[str, Any]]:
    return [normalize_document(doc, config) for doc in docs]


def _block_to_dict(block: Any) -> dict[str, Any]:
    d = asdict(block)
    d["heading_path"] = list(d["heading_path"])
    d["source_ref"] = {"paragraph_index": d.pop("paragraph_index"), "dom_path": None}
    return d


def _chunk_to_dict(chunk: Any) -> dict[str, Any]:
    d = asdict(chunk)
    d["block_ids"] = list(d["block_ids"])
    d["heading_path"] = list(d["heading_path"])
    return d


def _retrieval_chunk_to_dict(chunk: Any) -> dict[str, Any]:
    d = asdict(chunk)
    d["block_ids"] = list(d["block_ids"])
    d["heading_path"] = list(d["heading_path"])
    d["tags"] = list(d["tags"])
    return d
