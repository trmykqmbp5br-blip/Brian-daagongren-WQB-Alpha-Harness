"""CLI: python -m wqb_harness.pipelines.kb_digest [--min-chars N] [--max-chars N]

Merges kb/ markdown into theme-grouped digest volumes in kb_drive_export/.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from wqb_harness.core.kb_digest import (
    DEFAULT_EXPORT, DEFAULT_KB, MAX_CHARS, MIN_CHARS, build_volumes,
)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kb-dir", type=Path, default=DEFAULT_KB)
    ap.add_argument("--export-dir", type=Path, default=DEFAULT_EXPORT)
    ap.add_argument("--min-chars", type=int, default=MIN_CHARS)
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    args = ap.parse_args(argv)
    results = build_volumes(kb_dir=args.kb_dir, export_dir=args.export_dir,
                            min_chars=args.min_chars, max_chars=args.max_chars)
    print(json.dumps({"export_dir": str(args.export_dir), "volumes": results},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())