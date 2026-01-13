from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from .config import OrganizerConfig, resolve_path
from .organizer import organize_all
from .prompt_loader import load_prompts


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name)
    if raw is None:
        return default
    raw = raw.strip().lower()
    if raw in {"1", "true", "yes", "y", "on"}:
        return True
    if raw in {"0", "false", "no", "n", "off"}:
        return False
    return default


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mad-organizer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="회사별 문서 요약 생성")
    run.add_argument("--input", default=_env("MAD_INPUT_DIR", r"..\mad-crawler\data\companies"))
    run.add_argument("--output", default=_env("MAD_OUTPUT_DIR", r".\output"))
    run.add_argument(
        "--output-naming",
        default=_env("MAD_OUTPUT_NAMING", "subcategory_name_id"),
        choices=["id", "name", "name_id", "subcategory_name_id"],
        help="출력 파일명 규칙: id|name|name_id|subcategory_name_id (기본: subcategory_name_id)",
    )
    run.add_argument("--prompt-dir", default=_env("MAD_PROMPT_DIR", r".\prompts"))
    run.add_argument("--company-id", action="append", default=[])
    run.add_argument("--limit-docs", type=int, default=None)
    run.add_argument("--max-companies", type=int, default=None)
    run.add_argument("--min-text-length", type=int, default=int(_env("MAD_MIN_TEXT_LENGTH", "800")))
    run.add_argument("--max-chars", type=int, default=int(_env("MAD_MAX_CHARS", "12000")))
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--resume", action="store_true", help="기존 출력이 있으면 문서별 재요약을 건너뜀")
    run.add_argument(
        "--verbose",
        action=argparse.BooleanOptionalAction,
        default=_env_bool("MAD_VERBOSE", True),
        help="처리 진행 상황 출력 (기본: 켬)",
    )
    run.add_argument("--model", default=_env("OPENAI_MODEL", "gpt-5-mini"))
    run.add_argument(
        "--reasoning-effort",
        default=_env("OPENAI_REASONING_EFFORT"),
        choices=[None, "none", "minimal", "low", "medium", "high", "xhigh"],
        help="gpt-5/o-series reasoning effort (env: OPENAI_REASONING_EFFORT)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    # 프로젝트 루트의 .env 로드 (실행 위치와 무관하게 동작)
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd == "run":
        api_key = _env("OPENAI_API_KEY")
        if not args.dry_run and not api_key:
            raise SystemExit("OPENAI_API_KEY 가 필요합니다. mad-organizer/.env 를 설정해주세요.")

        ca_bundle = _env("OPENAI_CA_BUNDLE")
        ssl_verify = _env_bool("OPENAI_SSL_VERIFY", True)

        cfg = OrganizerConfig(
            input_dir=resolve_path(args.input),
            output_dir=resolve_path(args.output),
            prompt_dir=resolve_path(args.prompt_dir),
            openai_api_key=api_key or "",
            openai_model=args.model,
            openai_reasoning_effort=args.reasoning_effort,
            openai_ca_bundle=ca_bundle,
            openai_ssl_verify=ssl_verify,
            output_naming=args.output_naming,
            min_text_length=args.min_text_length,
            max_chars=args.max_chars,
            company_ids=list(args.company_id or []),
            limit_docs=args.limit_docs,
            max_companies=args.max_companies,
            dry_run=bool(args.dry_run),
            resume=bool(args.resume),
            verbose=bool(args.verbose),
        )
        prompts = load_prompts(cfg.prompt_dir)
        organize_all(cfg, prompts)
        return 0

    raise SystemExit(f"unknown command: {args.cmd}")
