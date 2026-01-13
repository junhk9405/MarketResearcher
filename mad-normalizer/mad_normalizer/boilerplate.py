from __future__ import annotations

from .blocks import Block


BOILERPLATE_SECTION_TITLES = {
    "share via",
    "in this article",
    "feedback",
    "related content",
    "additional resources",
}


def filter_boilerplate_sections(blocks: list[Block]) -> tuple[list[Block], int]:
    removed = 0
    kept: list[Block] = []
    for block in blocks:
        if _is_in_boilerplate_section(block):
            removed += 1
            continue
        kept.append(block)
    return kept, removed


def _is_in_boilerplate_section(block: Block) -> bool:
    for title in block.heading_path:
        if title.strip().lower() in BOILERPLATE_SECTION_TITLES:
            return True
    if block.block_type == "heading":
        if (block.text or "").lstrip("#").strip().lower() in BOILERPLATE_SECTION_TITLES:
            return True
    return False
