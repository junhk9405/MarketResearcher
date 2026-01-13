from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterable

from .config import NormalizerConfig
from .normalize import normalize_document
from .reporting import format_text_report


def _iter_input_files(input_path: Path, glob_pattern: str) -> Iterable[Path]:
    if input_path.is_file():
        yield input_path
        return
    if not input_path.is_dir():
        raise FileNotFoundError(f"Input path not found: {input_path}")
    yield from sorted(input_path.glob(glob_pattern))


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def run_cli(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="mad-normalizer preview",
        description="Preview normalization/chunking result for crawled documents.",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Input JSON file or directory.",
    )
    parser.add_argument(
        "--glob",
        default="**/*.json",
        help="When --input is a directory, file glob pattern (default: **/*.json).",
    )
    parser.add_argument("--limit", type=int, default=None, help="Limit documents processed.")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="If set, writes normalized JSON per input file into this directory.",
    )
    parser.add_argument(
        "--print-json",
        action="store_true",
        help="Print normalized JSON to stdout (single input file recommended).",
    )

    parser.add_argument("--target-chunk-tokens", type=int, default=None)
    parser.add_argument("--max-chunk-tokens", type=int, default=None)
    parser.add_argument("--overlap-blocks", type=int, default=None)
    parser.add_argument("--retrieval-target-chunk-tokens", type=int, default=None)
    parser.add_argument("--retrieval-max-chunk-tokens", type=int, default=None)
    parser.add_argument("--retrieval-min-chunk-tokens", type=int, default=None)
    parser.add_argument("--min-paragraph-chars", type=int, default=None)
    parser.add_argument("--link-density-threshold", type=float, default=None)
    parser.add_argument(
        "--boilerplate-keyword",
        action="append",
        default=None,
        help="Add boilerplate keyword (can be repeated).",
    )

    args = parser.parse_args(argv)

    config = NormalizerConfig.default()
    if args.target_chunk_tokens is not None:
        config = config.with_updates(target_chunk_tokens=args.target_chunk_tokens)
    if args.max_chunk_tokens is not None:
        config = config.with_updates(max_chunk_tokens=args.max_chunk_tokens)
    if args.overlap_blocks is not None:
        config = config.with_updates(overlap_blocks=args.overlap_blocks)
    if args.retrieval_target_chunk_tokens is not None:
        config = config.with_updates(retrieval_target_chunk_tokens=args.retrieval_target_chunk_tokens)
    if args.retrieval_max_chunk_tokens is not None:
        config = config.with_updates(retrieval_max_chunk_tokens=args.retrieval_max_chunk_tokens)
    if args.retrieval_min_chunk_tokens is not None:
        config = config.with_updates(retrieval_min_chunk_tokens=args.retrieval_min_chunk_tokens)
    if args.min_paragraph_chars is not None:
        config = config.with_updates(min_paragraph_chars=args.min_paragraph_chars)
    if args.link_density_threshold is not None:
        config = config.with_updates(link_density_threshold=args.link_density_threshold)
    if args.boilerplate_keyword:
        config = config.with_updates(
            boilerplate_keywords=tuple(config.boilerplate_keywords) + tuple(args.boilerplate_keyword)
        )

    input_path = Path(args.input)
    out_dir = Path(args.output_dir) if args.output_dir else None

    processed = 0
    for path in _iter_input_files(input_path, args.glob):
        doc = _load_json(path)
        normalized = normalize_document(doc, config)

        if out_dir is not None:
            out_path = out_dir / f"{normalized.get('doc_id') or path.stem}.normalized.json"
            _write_json(out_path, normalized)

        if args.print_json:
            print(json.dumps(normalized, ensure_ascii=False, indent=2))
        else:
            print(format_text_report(path, normalized, config))

        processed += 1
        if args.limit is not None and processed >= args.limit:
            break

    return 0


def config_as_dict(config: NormalizerConfig) -> dict[str, Any]:
    return asdict(config)
