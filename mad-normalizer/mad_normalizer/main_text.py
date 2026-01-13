from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .config import NormalizerConfig
from .boilerplate import BOILERPLATE_SECTION_TITLES


@dataclass(frozen=True)
class MainTextResult:
    main_text: str
    removed_ratio: float
    avg_link_density: float
    warnings: tuple[str, ...]


_MD_LINK_RE = re.compile(r"\[[^\]]+\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")
_HEADING_LINE_RE = re.compile(r"^\s*#{1,6}\s+\S")
_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*$")


def extract_main_text(cleaned_text: str, config: NormalizerConfig) -> MainTextResult:
    full_text = (cleaned_text or "").replace("\r\n", "\n").replace("\r", "\n")
    full_text = full_text.replace("\x00", "")

    paragraphs = _split_paragraphs(full_text)
    if not paragraphs:
        return MainTextResult(
            main_text="",
            removed_ratio=1.0,
            avg_link_density=0.0,
            warnings=("empty_input",),
        )

    features = [_paragraph_features(p, config) for p in paragraphs]
    scores = [f.score for f in features]

    best = _max_sum_subarray(scores)
    if best is None:
        main = max(paragraphs, key=lambda p: len(p))
        avg_link_density = _avg([_paragraph_features(main, config).link_density])
        removed_ratio = _safe_removed_ratio(full_text, main)
        return MainTextResult(
            main_text=main.strip("\n"),
            removed_ratio=removed_ratio,
            avg_link_density=avg_link_density,
            warnings=("fallback_longest_paragraph",),
        )

    start_idx, end_idx = best
    selected_features = features[start_idx : end_idx + 1]

    trim_start = start_idx
    trim_end = end_idx
    while trim_start < trim_end and _is_edge_boilerplate(features[trim_start], paragraphs[trim_start], config):
        trim_start += 1
    while trim_end > trim_start and _is_edge_boilerplate(features[trim_end], paragraphs[trim_end], config):
        trim_end -= 1

    selected = paragraphs[trim_start : trim_end + 1]
    main_text = "\n\n".join(p.strip("\n") for p in selected).strip("\n")
    sections_to_strip = set(BOILERPLATE_SECTION_TITLES) - {"in this article"}
    main_text, stripped_sections = _strip_markdown_sections(main_text, sections_to_strip)
    main_text, stripped_toc = _strip_in_this_article_toc(main_text)

    final_paragraphs = _split_paragraphs(main_text)
    final_features = [_paragraph_features(p, config) for p in final_paragraphs] if final_paragraphs else []
    avg_link_density = _avg([f.link_density for f in final_features])
    removed_ratio = _safe_removed_ratio(full_text, main_text)

    warnings: list[str] = []
    if (trim_start, trim_end) != (start_idx, end_idx):
        warnings.append("edge_boilerplate_trimmed")
    if stripped_sections > 0:
        warnings.append(f"boilerplate_sections_stripped:{stripped_sections}")
    if stripped_toc:
        warnings.append("in_this_article_toc_stripped")
    if removed_ratio > 0.95:
        warnings.append("main_text_too_short_ratio")
    if avg_link_density > max(0.35, config.link_density_threshold):
        warnings.append("main_text_high_link_density")
    if len(main_text) < 200:
        warnings.append("main_text_very_short")

    return MainTextResult(
        main_text=main_text,
        removed_ratio=removed_ratio,
        avg_link_density=avg_link_density,
        warnings=tuple(warnings),
    )


def _safe_removed_ratio(full_text: str, main_text: str) -> float:
    full_len = max(1, len(full_text))
    return max(0.0, min(1.0, 1.0 - (len(main_text) / full_len)))


def _split_paragraphs(text: str) -> list[str]:
    raw = text.strip("\n")
    if not raw:
        return []

    paragraphs: list[str] = []
    buf: list[str] = []
    for line in raw.splitlines():
        if line.strip() == "":
            if buf:
                paragraphs.append("\n".join(buf).strip("\n"))
                buf = []
            continue

        if _HEADING_LINE_RE.match(line) and buf:
            paragraphs.append("\n".join(buf).strip("\n"))
            buf = []

        buf.append(line)

    if buf:
        paragraphs.append("\n".join(buf).strip("\n"))

    return [p for p in paragraphs if p.strip()]


@dataclass(frozen=True)
class _ParagraphFeatures:
    score: float
    link_density: float
    md_links: int
    avg_line_len: float
    boilerplate_hits: int
    has_script_noise: bool
    char_len: int
    is_heading: bool
    has_heading_line: bool


def _paragraph_features(paragraph: str, config: NormalizerConfig) -> _ParagraphFeatures:
    p = paragraph.strip()
    p_lower = p.lower()

    raw_lines = [ln for ln in p.splitlines() if ln.strip()]
    line_count = max(1, len(raw_lines))
    avg_line_len = sum(len(ln.strip()) for ln in raw_lines) / line_count

    words = re.findall(r"\S+", p)
    word_count = max(1, len(words))

    md_links = len(_MD_LINK_RE.findall(p))
    urls = len(_URL_RE.findall(p))
    link_tokens = md_links + urls
    link_density = link_tokens / word_count

    boilerplate_hits = 0
    if _should_apply_boilerplate_penalty(md_links, link_density, len(p), config):
        boilerplate_hits = sum(1 for k in config.boilerplate_keywords if k and k.lower() in p_lower)

    has_script_noise = any(
        pat in p_lower
        for pat in (
            "document.",
            "appendchild",
            "addEventListener".lower(),
            "function(",
            "zaraz",
            "clearbit",
            "apollo",
            "tracker.iife.js",
        )
    )

    is_heading = p.startswith("#")
    has_heading_line = any(_HEADING_LINE_RE.match(ln) for ln in raw_lines)
    is_list_like = bool(re.match(r"^\s*([-*+]|\d+\.)\s+", p))

    char_len = len(p)
    score = 0.0

    score += min(3.0, math.log1p(char_len) / 2.5)
    if char_len < config.min_paragraph_chars and not is_heading:
        score -= 1.0
    if is_heading:
        score += 1.0
    if is_list_like and char_len >= config.min_paragraph_chars:
        score += 0.5

    if link_density > config.link_density_threshold:
        score -= 2.0 * (link_density - config.link_density_threshold)

    if md_links >= 20:
        score -= min(8.0, (md_links - 19) * 0.35)

    if line_count >= 25 and md_links >= 20 and avg_line_len < 80:
        score -= 4.0

    if boilerplate_hits > 0:
        score -= 1.5 * boilerplate_hits

    if has_script_noise:
        score -= 3.0

    return _ParagraphFeatures(
        score=score,
        link_density=link_density,
        md_links=md_links,
        avg_line_len=avg_line_len,
        boilerplate_hits=boilerplate_hits,
        has_script_noise=has_script_noise,
        char_len=char_len,
        is_heading=is_heading,
        has_heading_line=has_heading_line,
    )


def _is_edge_boilerplate(features: _ParagraphFeatures, paragraph: str, config: NormalizerConfig) -> bool:
    if not paragraph.strip():
        return True
    if features.has_script_noise:
        return True
    if features.boilerplate_hits > 0:
        if features.is_heading or features.has_heading_line:
            return True
        return True
    if features.is_heading or features.has_heading_line:
        return False
    if features.md_links >= 15 and features.avg_line_len < 120:
        return True
    if features.link_density > max(0.40, config.link_density_threshold * 1.25) and features.char_len < 1200:
        return True
    return False


def _should_apply_boilerplate_penalty(
    md_links: int, link_density: float, char_len: int, config: NormalizerConfig
) -> bool:
    if char_len < 180:
        return True
    if md_links > 0:
        return True
    if link_density > config.link_density_threshold:
        return True
    return False


def _max_sum_subarray(values: list[float]) -> tuple[int, int] | None:
    if not values:
        return None

    best_sum = float("-inf")
    best_start = 0
    best_end = 0

    cur_sum = 0.0
    cur_start = 0
    for i, v in enumerate(values):
        if cur_sum <= 0:
            cur_sum = v
            cur_start = i
        else:
            cur_sum += v

        if cur_sum > best_sum:
            best_sum = cur_sum
            best_start = cur_start
            best_end = i

    if best_sum <= 0:
        return None
    return best_start, best_end


def _avg(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _strip_markdown_sections(text: str, section_titles_lower: set[str]) -> tuple[str, int]:
    if not text.strip():
        return text, 0

    lines = text.splitlines()
    out: list[str] = []
    removed_sections = 0

    skip_level: int | None = None
    for line in lines:
        m = _HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            title = m.group(2).strip().lower()

            if skip_level is not None:
                if level <= skip_level:
                    skip_level = None
                else:
                    continue

            if title in section_titles_lower:
                removed_sections += 1
                skip_level = level
                continue

        if skip_level is not None:
            continue

        out.append(line)

    cleaned = "\n".join(out).strip("\n")
    return cleaned, removed_sections


def _strip_in_this_article_toc(text: str) -> tuple[str, bool]:
    if not text.strip():
        return text, False

    lines = text.splitlines()
    out: list[str] = []
    in_toc = False
    changed = False

    for line in lines:
        m = _HEADING_RE.match(line)
        if m:
            title = m.group(2).strip().lower()
            if title == "in this article":
                in_toc = True
                changed = True
                continue
            if in_toc:
                in_toc = False

        if in_toc:
            stripped = line.strip()
            if stripped == "":
                continue
            if _looks_like_toc_link_line(stripped):
                changed = True
                continue
            in_toc = False

        out.append(line)

    return "\n".join(out).strip("\n"), changed


def _looks_like_toc_link_line(stripped_line: str) -> bool:
    if "](" not in stripped_line:
        return False
    if "#" not in stripped_line:
        return False
    if stripped_line.startswith(("-", "*")):
        return True
    if re.match(r"^\d+\.\s+", stripped_line):
        return True
    return False
