from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OrganizerConfig:
    input_dir: Path
    output_dir: Path
    prompt_dir: Path
    openai_api_key: str
    openai_model: str
    openai_reasoning_effort: str | None
    openai_ca_bundle: str | None
    openai_ssl_verify: bool
    output_naming: str  # id | name | name_id | subcategory_name_id
    min_text_length: int
    max_chars: int
    company_ids: list[str]
    limit_docs: int | None
    max_companies: int | None
    dry_run: bool
    resume: bool
    verbose: bool


def resolve_path(path_str: str) -> Path:
    return Path(path_str).expanduser().resolve()
