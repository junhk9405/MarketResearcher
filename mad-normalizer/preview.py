#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(project_dir))

    from mad_normalizer.cli import run_cli

    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())

