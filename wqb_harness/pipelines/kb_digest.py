"""CLI: python -m wqb_harness.pipelines.kb_digest [--word-limit N]

Merges kb/ markdown into NotebookLM-sized volumes in kb_drive_export/.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from wqb_harness.core.kb_digest import DEFAULT_EXPORT, DEFAULT_KB, PACK_LIMIT, build_volumes


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kb-dir", type=Path, default=DEFAULT_KB)
    ap.add_argument("--export-dir", type=Path, default=DEFAULT_EXPORT)
    ap.add_argument("--word-limit", type=int, default=PACK_LIMIT)
    args = ap.parse_args(argv)
    results = build_volumes(kb_dir=args.kb_dir, export_dir=args.export_dir,
                            word_limit=args.word_limit)
    print(json.dumps({"export_dir": str(args.export_dir), "volumes": results},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())