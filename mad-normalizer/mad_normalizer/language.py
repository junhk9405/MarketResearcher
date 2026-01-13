from __future__ import annotations


def detect_language(text: str) -> str:
    if not text.strip():
        return "unknown"

    hangul = 0
    latin = 0
    total = 0
    for ch in text:
        if ch.isspace():
            continue
        total += 1
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            hangul += 1
        elif ("a" <= ch.lower() <= "z") or (0x00C0 <= code <= 0x024F):
            latin += 1

    if total == 0:
        return "unknown"

    hangul_ratio = hangul / total
    latin_ratio = latin / total

    if hangul_ratio > 0.10 and latin_ratio > 0.10:
        return "mixed"
    if hangul_ratio > 0.20:
        return "ko"
    if latin_ratio > 0.20:
        return "en"
    return "unknown"

