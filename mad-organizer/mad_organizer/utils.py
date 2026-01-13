from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8", errors="replace"))


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", delete=False, dir=str(path.parent), prefix=path.name, suffix=".tmp"
    ) as fp:
        fp.write(serialized)
        tmp_name = fp.name
    os.replace(tmp_name, path)


def iter_company_dirs(input_dir: Path) -> Iterable[Path]:
    if not input_dir.exists():
        return
    for child in sorted(input_dir.iterdir()):
        if child.is_dir():
            yield child


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n")
    lines = [ln.rstrip() for ln in text.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def trim_text(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return text
    if len(text) <= max_chars:
        return text
    # 기본적으로 페이지 하단(footer/저작권/쿠키 배너 등)은 노이즈인 경우가 많아
    # 앞부분을 우선적으로 사용한다.
    return text[:max_chars] + "\n...\n"


def safe_filename(value: str, max_length: int = 80) -> str:
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        value = value.replace(char, "_")
    value = value.replace(" ", "_").strip("_")
    while "__" in value:
        value = value.replace("__", "_")
    if len(value) > max_length:
        value = value[:max_length]
    return value.strip("_")
