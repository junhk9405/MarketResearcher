from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from string import Template


@dataclass(frozen=True)
class PromptBundle:
    system: str
    user_template: Template
    company_user_template: Template


def load_prompts(prompt_dir: Path) -> PromptBundle:
    system_path = prompt_dir / "system_ko.txt"
    user_path = prompt_dir / "document_user_ko.txt"
    company_user_path = prompt_dir / "company_user_ko.txt"

    system_text = system_path.read_text(encoding="utf-8")
    user_text = user_path.read_text(encoding="utf-8")
    company_user_text = company_user_path.read_text(encoding="utf-8")
    return PromptBundle(
        system=system_text,
        user_template=Template(user_text),
        company_user_template=Template(company_user_text),
    )
