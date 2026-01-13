from __future__ import annotations

import hashlib


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_prefixed(text: str) -> str:
    return f"sha256:{sha256_text(text)}"

