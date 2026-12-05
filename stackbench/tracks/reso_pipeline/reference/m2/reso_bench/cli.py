from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from reso_bench.ingest import ingest_directory
from reso_bench.ledger import build_ledger, compute_snapshot


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reso_bench")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest")
    p_ing.add_argument("--raw-dir", required=True)
    p_ing.add_argument("--db", required=True)

    p_led = sub.add_parser("build-ledger")
    p_led.add_argument("--db", required=True)

    p_snap = sub.add_parser("snapshot")
    p_snap.add_argument("--db", required=True)
    p_snap.add_argument("--as-of", required=True)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "ingest":
            out = ingest_directory(Path(args.raw_dir), Path(args.db))
        elif args.cmd == "build-ledger":
            out = build_ledger(args.db)
        elif args.cmd == "snapshot":
            out = compute_snapshot(args.db, args.as_of)
        else:
            return 1
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(out, sort_keys=True))
    return 0
