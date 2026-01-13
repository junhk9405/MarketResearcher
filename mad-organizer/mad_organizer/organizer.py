from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import OrganizerConfig
from .openai_client import LlmSettings, OpenAiSummarizer
from .prompt_loader import PromptBundle
from .utils import iter_company_dirs, normalize_text, read_json, safe_filename, trim_text, write_json_atomic


def _load_company_meta(company_dir: Path) -> dict[str, Any]:
    meta_path = company_dir / "meta.json"
    if meta_path.exists():
        try:
            return read_json(meta_path)
        except Exception:
            return {}
    return {}


def _load_index_order(company_dir: Path) -> list[str] | None:
    index_path = company_dir / "index.json"
    if not index_path.exists():
        return None
    try:
        data = read_json(index_path)
        docs = data.get("documents")
        if isinstance(docs, list):
            order: list[str] = []
            for item in docs:
                if isinstance(item, dict) and isinstance(item.get("doc_id"), str):
                    order.append(item["doc_id"])
            return order or None
    except Exception:
        return None
    return None


def _default_title(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def organize_all(config: OrganizerConfig, prompts: PromptBundle) -> None:
    verify: bool | str = config.openai_ssl_verify
    if config.openai_ca_bundle:
        verify = config.openai_ca_bundle

    summarizer = None if config.dry_run else OpenAiSummarizer(
        LlmSettings(
            api_key=config.openai_api_key,
            model=config.openai_model,
            ssl_verify=verify,
            reasoning_effort=config.openai_reasoning_effort,
        )
    )

    if config.verbose:
        print(
            f"[start] input={config.input_dir} output={config.output_dir} model={config.openai_model} "
            f"reasoning_effort={config.openai_reasoning_effort} min_text_length={config.min_text_length} "
            f"max_chars={config.max_chars} dry_run={config.dry_run} resume={config.resume}",
            flush=True,
        )

    companies_processed = 0
    for company_dir in iter_company_dirs(config.input_dir):
        meta = _load_company_meta(company_dir)
        company_id = str(meta.get("company_id") or company_dir.name)
        if config.company_ids and company_id not in config.company_ids:
            continue

        if config.verbose:
            print(f"[company] {company_id} ({company_dir.name})", flush=True)

        organize_company(
            company_dir=company_dir,
            company_id=company_id,
            config=config,
            prompts=prompts,
            summarizer=summarizer,
        )
        companies_processed += 1
        if config.max_companies is not None and companies_processed >= config.max_companies:
            break


def organize_company(
    *,
    company_dir: Path,
    company_id: str,
    config: OrganizerConfig,
    prompts: PromptBundle,
    summarizer: OpenAiSummarizer | None,
) -> None:
    crawled_dir = company_dir / "crawled"
    if not crawled_dir.exists():
        return

    meta = _load_company_meta(company_dir)
    company_name = meta.get("name") or meta.get("company_name") or ""

    output_key = _company_output_key(
        company_name=company_name,
        company_id=company_id,
        subcategory=str(meta.get("subcategory") or ""),
        naming=config.output_naming,
    )
    output_path = (config.output_dir / "companies" / f"{output_key}.json").resolve()

    existing_by_doc_id: dict[str, Any] = {}
    if config.resume and output_path.exists():
        try:
            existing = read_json(output_path)
            for item in existing.get("documents", []) if isinstance(existing, dict) else []:
                if isinstance(item, dict) and isinstance(item.get("doc_id"), str):
                    existing_by_doc_id[item["doc_id"]] = item
        except Exception:
            existing_by_doc_id = {}

    docs_by_id: dict[str, Path] = {p.stem: p for p in crawled_dir.glob("*.json")}
    order = _load_index_order(company_dir)
    if order:
        ordered_paths = [docs_by_id[doc_id] for doc_id in order if doc_id in docs_by_id]
        remaining = sorted([p for k, p in docs_by_id.items() if k not in set(order)])
        doc_paths = ordered_paths + remaining
    else:
        doc_paths = sorted(docs_by_id.values())

    skipped_short: list[dict[str, Any]] = []
    documents: list[dict[str, Any]] = []
    crawled_total = 0
    skipped_failed = 0

    doc_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "summary_kr": {"type": "string"},
            "key_points_kr": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["summary_kr", "key_points_kr"],
    }

    for doc_path in doc_paths:
        crawled_total += 1
        data = read_json(doc_path)
        doc_id = str(data.get("doc_id") or doc_path.stem)
        url = str(data.get("url") or "")
        domain = str(data.get("domain") or "")
        title = _default_title(data.get("title"))
        text_length = int(data.get("text_length") or 0)
        success = bool(data.get("success"))

        if text_length < config.min_text_length:
            skipped_short.append({"doc_id": doc_id, "url": url, "text_length": text_length})
            continue

        if not success:
            # 요구사항상 "short만 기록"이므로 여기서는 조용히 제외
            skipped_failed += 1
            continue

        if config.limit_docs is not None and len(documents) >= config.limit_docs:
            # 문서 요약 개수 제한은 적용하되, short 카운트는 끝까지 수집한다.
            continue

        if config.resume and doc_id in existing_by_doc_id:
            documents.append(existing_by_doc_id[doc_id])
            continue

        cleaned_text = normalize_text(str(data.get("cleaned_text") or ""))
        cleaned_text = trim_text(cleaned_text, config.max_chars)

        if config.dry_run:
            summary = {"summary_kr": "", "key_points_kr": []}
        else:
            assert summarizer is not None
            user_prompt = prompts.user_template.safe_substitute(
                COMPANY_ID=company_id,
                COMPANY_NAME=company_name,
                DOC_ID=doc_id,
                URL=url,
                DOMAIN=domain,
                TITLE=title,
                TEXT_LENGTH=str(text_length),
                CONTENT=cleaned_text,
            )
            if config.verbose:
                print(f"  [doc] {doc_id} ({text_length}) {url}", flush=True)
            try:
                summary = summarizer.summarize_json(
                    system_prompt=prompts.system,
                    user_prompt=user_prompt,
                    schema_name="document_summary",
                    schema=doc_schema,
                )
            except Exception as exc:  # noqa: BLE001 - add context
                raise RuntimeError(f"LLM 요약 실패: company_id={company_id} doc_id={doc_id} url={url}") from exc

        documents.append(
            {
                "doc_id": doc_id,
                "url": url,
                "domain": domain,
                "title": title,
                "text_length": text_length,
                "summary": summary,
            }
        )

    payload: dict[str, Any] = {
        "company_id": company_id,
        "company_name": company_name,
        "meta": meta,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "min_text_length": config.min_text_length,
            "max_chars": config.max_chars,
            "openai_model": config.openai_model,
            "openai_reasoning_effort": config.openai_reasoning_effort,
        },
        "stats": {
            "crawled_total": crawled_total,
            "summarized": len(documents),
            "skipped_short": len(skipped_short),
            "skipped_failed": skipped_failed,
        },
        "skipped": {"short": skipped_short},
        "documents": documents,
    }

    if not config.dry_run and len(documents) > 0:
        assert summarizer is not None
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

        sources = []
        doc_inputs = []
        for idx, doc in enumerate(documents, start=1):
            sources.append(
                {
                    "id": idx,
                    "doc_id": doc.get("doc_id", ""),
                    "url": doc.get("url", ""),
                    "domain": doc.get("domain", ""),
                    "title": doc.get("title", ""),
                }
            )
            doc_inputs.append(
                {
                    "source_id": idx,
                    "doc_id": doc.get("doc_id", ""),
                    "summary_kr": (doc.get("summary") or {}).get("summary_kr", ""),
                    "key_points_kr": (doc.get("summary") or {}).get("key_points_kr", []),
                }
            )

        company_prompt = prompts.company_user_template.safe_substitute(
            COMPANY_ID=company_id,
            COMPANY_NAME=company_name,
            SOURCES_JSON=json.dumps(sources, ensure_ascii=False),
            DOCUMENTS_JSON=json.dumps(doc_inputs, ensure_ascii=False),
        )

        if config.verbose:
            print(f"  [company_summary] docs={len(documents)}", flush=True)

        payload["company_summary"] = summarizer.summarize_json(
            system_prompt=prompts.system,
            user_prompt=company_prompt,
            schema_name="company_summary",
            schema=company_schema,
        )

    write_json_atomic(output_path, payload)
    if config.verbose:
        print(
            f"  [done] crawled={crawled_total} summarized={len(documents)} short={len(skipped_short)} failed={skipped_failed}",
            flush=True,
        )


def _company_output_key(*, company_name: str, company_id: str, subcategory: str, naming: str) -> str:
    naming = (naming or "name_id").strip().lower()
    if naming not in {"id", "name", "name_id", "subcategory_name_id"}:
        naming = "name_id"
    if naming == "id":
        return company_id
    base = safe_filename(company_name or "", max_length=80) or company_id
    if naming == "subcategory_name_id":
        sub = safe_filename(subcategory or "", max_length=60) or "uncategorized"
        return f"{sub}__{base}__{company_id}"
    if naming == "name_id":
        return f"{base}__{company_id}"
    return base
