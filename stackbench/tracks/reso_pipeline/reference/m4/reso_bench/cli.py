from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from reso_bench.enrich import enrich_database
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

    p_enr = sub.add_parser("enrich")
    p_enr.add_argument("--db", required=True)
    p_enr.add_argument("--geo-url", required=True)
    p_enr.add_argument("--rates-url", required=True)
    p_enr.add_argument("--webhook-url", default=None)
    p_enr.add_argument("--max-calls", type=int, required=True)
    p_enr.add_argument("--timeout-s", type=float, default=2.0)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "ingest":
            out = ingest_directory(Path(args.raw_dir), Path(args.db))
        elif args.cmd == "build-ledger":
            out = build_ledger(args.db)
        elif args.cmd == "snapshot":
            out = compute_snapshot(args.db, args.as_of)
        elif args.cmd == "enrich":
            out = enrich_database(
                db_path=args.db,
                geo_url=args.geo_url,
                rates_url=args.rates_url,
                webhook_url=args.webhook_url,
                max_calls=args.max_calls,
                timeout_s=args.timeout_s,
            )
        else:
            return 1
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(out, sort_keys=True))
    return 0
