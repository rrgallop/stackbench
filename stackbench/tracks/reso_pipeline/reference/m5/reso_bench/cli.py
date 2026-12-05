from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from reso_bench.enrich import enrich_database
from reso_bench.ingest import ingest_directory
from reso_bench.ledger import build_ledger, compute_snapshot
from reso_bench.report import generate_report, verify_report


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

    p_rep = sub.add_parser("report")
    p_rep.add_argument("--db", required=True)
    p_rep.add_argument("--as-of", required=True)
    p_rep.add_argument("--out-dir", required=True)
    p_rep.add_argument("--window-days", type=int, default=90)

    p_ver = sub.add_parser("verify-report")
    p_ver.add_argument("--dir", required=True)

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
        elif args.cmd == "report":
            out = generate_report(args.db, args.as_of, Path(args.out_dir), args.window_days)
        elif args.cmd == "verify-report":
            out = verify_report(Path(args.dir))
            print(json.dumps(out, sort_keys=True))
            return 0 if out["ok"] else 1
        else:
            return 1
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(out, sort_keys=True))
    return 0
