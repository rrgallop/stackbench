from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from reso_bench.ingest import ingest_directory


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reso_bench")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest")
    p_ing.add_argument("--raw-dir", required=True)
    p_ing.add_argument("--db", required=True)

    args = parser.parse_args(argv)
    if args.cmd == "ingest":
        try:
            summary = ingest_directory(Path(args.raw_dir), Path(args.db))
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(summary, sort_keys=True))
        return 0
    return 1
