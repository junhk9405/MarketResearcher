from __future__ import annotations

import re
from dataclasses import dataclass

from .hashing import sha256_prefixed


@dataclass(frozen=True)
class Block:
    block_id: str
    block_type: str
    text: str
    text_normalized: str | None
    heading_level: int | None
    heading_path: tuple[str, ...]
    paragraph_index: int | None
    char_start: int
    char_end: int
    hash: str


_HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<title>.+?)\s*$")
_LIST_ITEM_RE = re.compile(r"^\s*([-*+]|\d+\.)\s+")
_CODE_FENCE_RE = re.compile(r"^\s*```")
_IMAGE_LINE_RE = re.compile(r"^\s*!\[[^\]]*\]\([^)]+\)\s*$")
_LINKED_IMAGE_LINE_RE = re.compile(r"^\s*\[\s*!\[[^\]]*\]\([^)]+\)\s*\]\([^)]+\)\s*$")


def build_blocks(main_text: str, *, enable_normalized: bool = True) -> list[Block]:
    text = (main_text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.splitlines(keepends=True)

    blocks: list[Block] = []
    heading_path: list[str] = []
    line_idx = 0
    char_pos = 0
    paragraph_index = 0

    def add_block(block_type: str, start: int, end: int, heading_level: int | None) -> None:
        nonlocal blocks, paragraph_index
        raw = text[start:end]
        raw = raw.rstrip("\n")
        if not raw.strip():
            return

        normalized = normalize_block_text(raw) if enable_normalized else None
        block_id = f"block-{len(blocks) + 1:04d}"
        blocks.append(
            Block(
                block_id=block_id,
                block_type=block_type,
                text=raw,
                text_normalized=normalized,
                heading_level=heading_level,
                heading_path=tuple(heading_path),
                paragraph_index=paragraph_index,
                char_start=start,
                char_end=start + len(raw),
                hash=sha256_prefixed(raw),
            )
        )
        paragraph_index += 1

    while line_idx < len(lines):
        line = lines[line_idx]

        if line.strip() == "":
            char_pos += len(line)
            line_idx += 1
            continue

        start = char_pos

        if _CODE_FENCE_RE.match(line):
            line_idx += 1
            char_pos += len(line)
            while line_idx < len(lines):
                l = lines[line_idx]
                char_pos += len(l)
                line_idx += 1
                if _CODE_FENCE_RE.match(l):
                    break
            add_block("code", start, char_pos, heading_level=None)
            continue

        if _IMAGE_LINE_RE.match(line.rstrip("\n")) or _LINKED_IMAGE_LINE_RE.match(line.rstrip("\n")):
            char_pos += len(line)
            line_idx += 1
            add_block("other", start, char_pos, heading_level=None)
            continue

        heading_m = _HEADING_RE.match(line.rstrip("\n"))
        if heading_m:
            hashes = heading_m.group("hashes")
            title = heading_m.group("title").strip()
            level = len(hashes)

            if level <= 1:
                heading_path[:] = [title]
            else:
                heading_path[:] = heading_path[: level - 1] + [title]

            char_pos += len(line)
            line_idx += 1
            add_block("heading", start, char_pos, heading_level=level)
            continue

        if _LIST_ITEM_RE.match(line):
            line_idx += 1
            char_pos += len(line)
            while line_idx < len(lines):
                l = lines[line_idx]
                if l.strip() == "":
                    break
                if _LIST_ITEM_RE.match(l):
                    char_pos += len(l)
                    line_idx += 1
                    continue
                if _looks_like_structure_start(l):
                    break
                char_pos += len(l)
                line_idx += 1
            add_block("list", start, char_pos, heading_level=None)
            continue

        if _looks_like_table_row(line):
            line_idx += 1
            char_pos += len(line)
            while line_idx < len(lines):
                l = lines[line_idx]
                if l.strip() == "":
                    break
                if _looks_like_table_row(l):
                    char_pos += len(l)
                    line_idx += 1
                    continue
                break
            add_block("table", start, char_pos, heading_level=None)
            continue

        line_idx += 1
        char_pos += len(line)
        while line_idx < len(lines):
            l = lines[line_idx]
            if l.strip() == "":
                break
            if _looks_like_structure_start(l):
                break
            char_pos += len(l)
            line_idx += 1

        add_block("paragraph", start, char_pos, heading_level=None)

    return blocks


def normalize_block_text(text: str) -> str:
    s = text.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _looks_like_table_row(line: str) -> bool:
    t = line.strip()
    if t.count("|") >= 2:
        return True
    return False


def _looks_like_structure_start(line: str) -> bool:
    if _CODE_FENCE_RE.match(line):
        return True
    if _IMAGE_LINE_RE.match(line.rstrip("\n")) or _LINKED_IMAGE_LINE_RE.match(line.rstrip("\n")):
        return True
    if _HEADING_RE.match(line.rstrip("\n")):
        return True
    if _LIST_ITEM_RE.match(line):
        return True
    if _looks_like_table_row(line):
        return True
    return False
