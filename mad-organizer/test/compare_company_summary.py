from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from string import Template
from typing import Any

from dotenv import load_dotenv

# 스크립트를 파일로 실행할 때도 `mad_organizer`를 import 할 수 있도록 경로를 보정한다.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mad_organizer.openai_client import LlmSettings, OpenAiSummarizer
from mad_organizer.prompt_loader import load_prompts
from mad_organizer.utils import normalize_text, read_json, trim_text, write_json_atomic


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


def _resolve(path_str: str, *, base_dir: Path) -> Path:
    p = Path(path_str).expanduser()
    if p.is_absolute():
        return p.resolve()
    return (base_dir / p).resolve()


def _load_index_order(company_dir: Path) -> list[str] | None:
    index_path = company_dir / "index.json"
    if not index_path.exists():
        return None
    try:
        data = read_json(index_path)
        docs = data.get("documents")
        if not isinstance(docs, list):
            return None
        order: list[str] = []
        for item in docs:
            if isinstance(item, dict) and isinstance(item.get("doc_id"), str):
                order.append(item["doc_id"])
        return order or None
    except Exception:
        return None


def _find_company_dir(input_dir: Path, company_id: str) -> Path:
    direct = input_dir / company_id
    if direct.exists():
        return direct
    for child in input_dir.iterdir():
        if not child.is_dir():
            continue
        meta_path = child / "meta.json"
        if not meta_path.exists():
            continue
        try:
            meta = read_json(meta_path)
            if isinstance(meta, dict) and str(meta.get("company_id") or "") == company_id:
                return child
        except Exception:
            continue
    return direct


def _collect_crawled_docs(
    *,
    company_dir: Path,
    min_text_length: int,
    max_chars_per_doc: int,
    limit_docs: int | None,
) -> list[dict[str, Any]]:
    crawled_dir = company_dir / "crawled"
    if not crawled_dir.exists():
        return []

    docs_by_id: dict[str, Path] = {p.stem: p for p in crawled_dir.glob("*.json")}
    order = _load_index_order(company_dir)
    if order:
        ordered_paths = [docs_by_id[doc_id] for doc_id in order if doc_id in docs_by_id]
        remaining = sorted([p for k, p in docs_by_id.items() if k not in set(order)])
        doc_paths = ordered_paths + remaining
    else:
        doc_paths = sorted(docs_by_id.values())

    selected: list[dict[str, Any]] = []
    for doc_path in doc_paths:
        data = read_json(doc_path)
        text_length = int(data.get("text_length") or 0)
        if text_length < min_text_length:
            continue
        if not bool(data.get("success")):
            continue

        cleaned_text = normalize_text(str(data.get("cleaned_text") or ""))
        cleaned_text = trim_text(cleaned_text, max_chars_per_doc)

        selected.append(
            {
                "doc_id": str(data.get("doc_id") or doc_path.stem),
                "url": str(data.get("url") or ""),
                "domain": str(data.get("domain") or ""),
                "title": data.get("title") or "",
                "text_length": text_length,
                "content": cleaned_text,
            }
        )
        if limit_docs is not None and len(selected) >= limit_docs:
            break

    return selected


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument("--company-id", required=True)
    p.add_argument(
        "--mode",
        choices=["compare", "raw", "two_step"],
        default="compare",
        help="compare: A(문서별→회사) vs B(원문통합→회사), raw: B만, two_step: A만",
    )
    p.add_argument(
        "--input",
        default=_env(
            "MAD_INPUT_DIR",
            str((PROJECT_ROOT / ".." / "mad-crawler" / "data" / "companies").resolve()),
        ),
    )
    p.add_argument("--output", default=r".\test\results")
    p.add_argument("--limit-docs", type=int, default=None)
    p.add_argument("--min-text-length", type=int, default=int(_env("MAD_MIN_TEXT_LENGTH", "800")))
    p.add_argument("--max-chars-per-doc", type=int, default=int(_env("MAD_MAX_CHARS", "12000")))
    p.add_argument(
        "--company-max-chars",
        type=int,
        default=int(_env("MAD_COMPANY_MAX_CHARS", "60000")),
        help="원문통합 방식(B)에서 회사 전체 입력 최대 글자수(초과 시 앞에서부터 자름)",
    )
    p.add_argument("--model", default=_env("OPENAI_MODEL", "gpt-5-mini"))
    p.add_argument(
        "--reasoning-effort",
        default=_env("OPENAI_REASONING_EFFORT"),
        help="gpt-5/o-series reasoning effort (env: OPENAI_REASONING_EFFORT)",
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--verbose", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    project_root = PROJECT_ROOT
    load_dotenv(project_root / ".env")

    args = build_parser().parse_args(argv)
    if args.dry_run:
        print("[dry-run] LLM 호출을 하지 않아서 요약 결과가 비어있는 상태로 저장됩니다.", flush=True)

    input_dir = _resolve(args.input, base_dir=project_root)
    company_dir = _find_company_dir(input_dir, args.company_id)
    if not company_dir.exists():
        raise SystemExit(f"company dir not found: {company_dir}")

    meta_path = company_dir / "meta.json"
    meta = read_json(meta_path) if meta_path.exists() else {}
    company_name = meta.get("name") or meta.get("company_name") or ""

    docs = _collect_crawled_docs(
        company_dir=company_dir,
        min_text_length=args.min_text_length,
        max_chars_per_doc=args.max_chars_per_doc,
        limit_docs=args.limit_docs,
    )
    if not docs:
        raise SystemExit("no documents after filtering (success=true and text_length>=min)")

    if args.verbose:
        print(f"[input] company_id={args.company_id} name={company_name} docs={len(docs)} model={args.model}")

    verify: bool | str = _env_bool("OPENAI_SSL_VERIFY", True)
    ca_bundle = _env("OPENAI_CA_BUNDLE")
    if ca_bundle:
        verify = ca_bundle

    summarizer = None
    if not args.dry_run:
        api_key = _env("OPENAI_API_KEY")
        if not api_key:
            raise SystemExit("OPENAI_API_KEY 가 필요합니다.")
        summarizer = OpenAiSummarizer(
            LlmSettings(
                api_key=api_key,
                model=args.model,
                ssl_verify=verify,
                reasoning_effort=args.reasoning_effort,
            )
        )

    prompts = load_prompts(project_root / "prompts")
    raw_template = Template((project_root / "test" / "prompts" / "company_raw_user_ko.txt").read_text(encoding="utf-8"))

    company_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "company_summary_kr": {"type": "string"},
            "key_insights_kr": {"type": "array", "items": {"type": "string"}},
            "unknowns_kr": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["company_summary_kr", "key_insights_kr", "unknowns_kr"],
    }

    # 공통: sources는 문서 순서(1..n)로 고정
    sources = [
        {"id": idx, "doc_id": doc["doc_id"], "url": doc["url"], "domain": doc["domain"], "title": doc["title"]}
        for idx, doc in enumerate(docs, start=1)
    ]

    company_summary_a = None
    company_summary_b = None
    payload_a = None
    payload_b = None

    # --- Method B: raw documents combined -> company summary ---
    raw_docs_b = []
    total_chars = 0
    for idx, doc in enumerate(docs, start=1):
        content = doc["content"]
        room = args.company_max_chars - total_chars
        if room <= 0:
            break
        if len(content) > room:
            content = content[:room] + "\n...\n"
        total_chars += len(content)
        raw_docs_b.append(
            {
                "source_id": idx,
                "doc_id": doc["doc_id"],
                "url": doc["url"],
                "title": doc["title"],
                "content": content,
            }
        )

    if args.mode in {"raw", "compare"}:
        if args.verbose:
            print(f"[B:company] docs_included={len(raw_docs_b)} total_chars={total_chars}", flush=True)

        if args.dry_run:
            company_summary_b = {"company_summary_kr": "", "key_insights_kr": [], "unknowns_kr": []}
        else:
            assert summarizer is not None
            company_prompt_b = raw_template.safe_substitute(
                COMPANY_ID=args.company_id,
                COMPANY_NAME=company_name,
                SOURCES_JSON=json.dumps(sources, ensure_ascii=False),
                DOCUMENTS_RAW_JSON=json.dumps(raw_docs_b, ensure_ascii=False),
            )
            company_summary_b = summarizer.summarize_json(
                system_prompt=prompts.system,
                user_prompt=company_prompt_b,
                schema_name="company_summary_raw",
                schema=company_schema,
            )

        payload_b = {
            "company_id": args.company_id,
            "company_name": company_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "method": "B_raw_combined_company",
            "model": args.model,
            "sources": sources,
            "documents_raw": raw_docs_b,
            "company_summary": company_summary_b,
            "stats": {
                "docs_included": len(raw_docs_b),
                "total_chars": total_chars,
                "company_max_chars": args.company_max_chars,
            },
        }

    # --- Method A: document summaries -> company summary ---
    if args.mode in {"two_step", "compare"}:
        doc_schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "summary_kr": {"type": "string"},
                "key_points_kr": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary_kr", "key_points_kr"],
        }

        doc_inputs_a = []
        documents_out_a = []
        for idx, doc in enumerate(docs, start=1):
            if args.verbose:
                print(f"[A:doc] {idx} {doc['doc_id']} ({doc['text_length']})", flush=True)

            if args.dry_run:
                summary = {"summary_kr": "", "key_points_kr": []}
            else:
                assert summarizer is not None
                user_prompt = prompts.user_template.safe_substitute(
                    COMPANY_ID=args.company_id,
                    COMPANY_NAME=company_name,
                    DOC_ID=doc["doc_id"],
                    URL=doc["url"],
                    DOMAIN=doc["domain"],
                    TITLE=doc["title"],
                    TEXT_LENGTH=str(doc["text_length"]),
                    CONTENT=doc["content"],
                )
                summary = summarizer.summarize_json(
                    system_prompt=prompts.system,
                    user_prompt=user_prompt,
                    schema_name="document_summary",
                    schema=doc_schema,
                )

            documents_out_a.append(
                {
                    "doc_id": doc["doc_id"],
                    "url": doc["url"],
                    "domain": doc["domain"],
                    "title": doc["title"],
                    "text_length": doc["text_length"],
                    "summary": summary,
                }
            )
            doc_inputs_a.append(
                {
                    "source_id": idx,
                    "doc_id": doc["doc_id"],
                    "summary_kr": summary.get("summary_kr", ""),
                    "key_points_kr": summary.get("key_points_kr", []),
                }
            )

        if args.verbose:
            print(f"[A:company] docs={len(docs)}", flush=True)

        if args.dry_run:
            company_summary_a = {"company_summary_kr": "", "key_insights_kr": [], "unknowns_kr": []}
        else:
            assert summarizer is not None
            company_prompt_a = prompts.company_user_template.safe_substitute(
                COMPANY_ID=args.company_id,
                COMPANY_NAME=company_name,
                SOURCES_JSON=json.dumps(sources, ensure_ascii=False),
                DOCUMENTS_JSON=json.dumps(doc_inputs_a, ensure_ascii=False),
            )
            company_summary_a = summarizer.summarize_json(
                system_prompt=prompts.system,
                user_prompt=company_prompt_a,
                schema_name="company_summary",
                schema=company_schema,
            )

        payload_a = {
            "company_id": args.company_id,
            "company_name": company_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "method": "A_document_then_company",
            "model": args.model,
            "documents": documents_out_a,
            "company_summary": company_summary_a,
        }

    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = _resolve(args.output, base_dir=project_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    suffix = "_dryrun" if args.dry_run else ""
    saved_paths: list[Path] = []

    if args.mode in {"two_step", "compare"} and payload_a is not None:
        a_path = out_dir / f"{args.company_id}_{now}_A{suffix}.json"
        write_json_atomic(a_path, payload_a)
        saved_paths.append(a_path)

    if args.mode in {"raw", "compare"} and payload_b is not None:
        b_tag = "B" if args.mode == "compare" else "raw"
        b_path = out_dir / f"{args.company_id}_{now}_{b_tag}{suffix}.json"
        write_json_atomic(b_path, payload_b)
        saved_paths.append(b_path)

    if args.mode == "compare" and payload_a is not None and payload_b is not None:
        compare_path = out_dir / f"{args.company_id}_{now}_compare{suffix}.json"
        payload_compare = {
            "company_id": args.company_id,
            "company_name": company_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model": args.model,
            "params": {
                "mode": args.mode,
                "min_text_length": args.min_text_length,
                "max_chars_per_doc": args.max_chars_per_doc,
                "company_max_chars": args.company_max_chars,
                "limit_docs": args.limit_docs,
                "dry_run": bool(args.dry_run),
            },
            "A": payload_a["company_summary"],
            "B": payload_b["company_summary"],
        }
        write_json_atomic(compare_path, payload_compare)
        saved_paths.insert(0, compare_path)

    for path in saved_paths:
        print(f"[saved] {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
