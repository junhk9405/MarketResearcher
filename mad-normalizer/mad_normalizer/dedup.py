from __future__ import annotations

from dataclasses import replace

from .blocks import Block


def deduplicate_blocks(blocks: list[Block]) -> tuple[list[Block], int]:
    seen: set[str] = set()
    kept: list[Block] = []
    removed = 0
    for block in blocks:
        if block.hash in seen:
            removed += 1
            continue
        seen.add(block.hash)
        kept.append(block)

    renumbered = [
        replace(block, block_id=f"block-{i + 1:04d}", paragraph_index=i) for i, block in enumerate(kept)
    ]
    return renumbered, removed

