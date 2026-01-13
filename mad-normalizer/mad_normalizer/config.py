from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable


@dataclass(frozen=True)
class NormalizerConfig:
    target_chunk_tokens: int
    max_chunk_tokens: int
    overlap_blocks: int

    retrieval_target_chunk_tokens: int
    retrieval_max_chunk_tokens: int
    retrieval_min_chunk_tokens: int

    min_paragraph_chars: int
    link_density_threshold: float

    boilerplate_keywords: tuple[str, ...]
    language_detect: bool

    @staticmethod
    def default() -> "NormalizerConfig":
        return NormalizerConfig(
            target_chunk_tokens=250,
            max_chunk_tokens=450,
            overlap_blocks=1,
            retrieval_target_chunk_tokens=500,
            retrieval_max_chunk_tokens=900,
            retrieval_min_chunk_tokens=120,
            min_paragraph_chars=40,
            link_density_threshold=0.30,
            boilerplate_keywords=tuple(_default_boilerplate_keywords()),
            language_detect=True,
        )

    def with_updates(self, **updates: object) -> "NormalizerConfig":
        return replace(self, **updates)


def _default_boilerplate_keywords() -> Iterable[str]:
    return [
        "skip to main content",
        "skip to in-page navigation",
        "skip to in page navigation",
        "sign in",
        "sign out",
        "log in",
        "privacy",
        "terms of use",
        "trademarks",
        "cookie",
        "manage cookies",
        "sitemap",
        "all rights reserved",
        "contact us",
        "chat with sales",
        "your privacy choices",
        "was this page helpful",
        "suggest a fix",
        "feedback",
        "additional resources",
        "related content",
        "show 4 more",
        "read in english",
        "download pdf",
        "table of contents",
        "exit editor mode",
        "focus mode",
        "add to collections",
        "add to plan",
        "edit",
        "share via",
        "in this article",
        "do not sell",
        "accept all",
        "decline all",
        "cancel",
        "confirm my choices",
        "theme",
        "light",
        "dark",
        "high contrast",
        "previous versions",
        "ai disclaimer",
        "learn",
        "documentation",
        "training",
        "q&a",
        "topics",
        "english (united states)",
        "한국어",
        "로그인",
        "회원가입",
        "문의",
        "개인정보",
        "이용약관",
        "쿠키",
        "사이트맵",
        "저작권",
        "전체 메뉴",
        "검색",
    ]
