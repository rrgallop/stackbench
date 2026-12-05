from __future__ import annotations

import sqlite3
from typing import Any

BASE_DISTRICTS: tuple[str, ...] = (
    "Riverton",
    "Oakdale",
    "Pinecrest",
    "Westbrook",
    "Harborview",
)


def init_ledger_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS listings_current (
            dedupe_key TEXT PRIMARY KEY,
            listing_key TEXT,
            listing_id TEXT,
            original_listing_key TEXT,
            unparsed_address TEXT,
            city TEXT,
            postal_code TEXT,
            standard_status TEXT,
            property_sub_type TEXT,
            list_price REAL,
            original_list_price REAL,
            close_price REAL,
            living_area REAL,
            bedrooms_total INTEGER,
            bathrooms_total_integer INTEGER,
            listing_contract_date TEXT,
            on_market_date TEXT,
            close_date TEXT,
            status_change_timestamp TEXT,
            modification_timestamp TEXT,
            has_price_cut INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS observation_ledger (
            dedupe_key TEXT NOT NULL,
            as_of_range_end TEXT NOT NULL,
            city TEXT,
            postal_code TEXT,
            standard_status TEXT,
            list_price REAL,
            close_price REAL,
            modification_timestamp TEXT,
            PRIMARY KEY (dedupe_key, as_of_range_end)
        );
        CREATE TABLE IF NOT EXISTS duplicate_suspects (
            dedupe_key_a TEXT NOT NULL,
            dedupe_key_b TEXT NOT NULL,
            reason TEXT NOT NULL,
            PRIMARY KEY (dedupe_key_a, dedupe_key_b)
        );
        """
    )


def normalize_key_part(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        if val != val:
            return ""
        if val.is_integer():
            return str(int(val))
        return str(val).strip().upper()
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return ""
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s.upper()


def compute_dedupe_key(row: dict[str, Any]) -> str:
    return "|".join(
        [
            normalize_key_part(row.get("unparsed_address")),
            normalize_key_part(row.get("city")),
            normalize_key_part(row.get("postal_code")),
            normalize_key_part(row.get("listing_contract_date")),
            normalize_key_part(row.get("on_market_date")),
            normalize_key_part(row.get("original_listing_key")),
        ]
    )


def _winner_key(row: dict[str, Any]) -> tuple[str, str, int]:
    mod = row.get("modification_timestamp") or ""
    st = row.get("status_change_timestamp") or ""
    non_null = sum(
        1
        for k in (
            "listing_id",
            "original_listing_key",
            "list_price",
            "original_list_price",
            "close_price",
            "living_area",
            "bedrooms_total",
            "bathrooms_total_integer",
            "close_date",
        )
        if row.get(k) not in (None, "")
    )
    return (str(mod), str(st), non_null)


def _has_price_cut(rows: list[dict[str, Any]], winner: dict[str, Any]) -> int:
    lp = winner.get("list_price")
    olp = winner.get("original_list_price")
    if lp is not None and olp is not None and float(lp) < float(olp):
        return 1
    ordered = sorted(
        rows,
        key=lambda r: (
            str(r.get("modification_timestamp") or ""),
            str(r.get("status_change_timestamp") or ""),
            str(r.get("range_end") or ""),
            int(r.get("line_number") or 0),
        ),
    )
    prev: float | None = None
    for r in ordered:
        cur = r.get("list_price")
        if cur is None:
            continue
        cur_f = float(cur)
        if prev is not None and cur_f < prev:
            return 1
        prev = cur_f
    return 0


def build_ledger(db_path: str) -> dict[str, int]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        init_ledger_schema(conn)
        raw_rows = [dict(r) for r in conn.execute("SELECT * FROM raw_events").fetchall()]

        by_dk: dict[str, list[dict[str, Any]]] = {}
        by_dk_re: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for row in raw_rows:
            dk = compute_dedupe_key(row)
            by_dk.setdefault(dk, []).append(row)
            by_dk_re.setdefault((dk, str(row["range_end"])), []).append(row)

        # Immutable first-write-wins observation_ledger in ascending range_end order.
        for (dk, re_str), group in sorted(by_dk_re.items(), key=lambda x: (x[0][1], x[0][0])):
            win = max(group, key=_winner_key)
            conn.execute(
                """
                INSERT OR IGNORE INTO observation_ledger (
                    dedupe_key, as_of_range_end, city, postal_code,
                    standard_status, list_price, close_price, modification_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dk,
                    re_str,
                    win["city"],
                    win["postal_code"],
                    win["standard_status"],
                    win["list_price"],
                    win["close_price"],
                    win["modification_timestamp"],
                ),
            )

        # Rebuild listings_current deterministically from all raw_events.
        conn.execute("DELETE FROM listings_current")
        current_rows: list[tuple[str, dict[str, Any]]] = []
        for dk, group in sorted(by_dk.items()):
            win = max(group, key=_winner_key)
            cut = _has_price_cut(group, win)
            current_rows.append((dk, win))
            conn.execute(
                """
                INSERT INTO listings_current (
                    dedupe_key, listing_key, listing_id, original_listing_key,
                    unparsed_address, city, postal_code, standard_status,
                    property_sub_type, list_price, original_list_price, close_price,
                    living_area, bedrooms_total, bathrooms_total_integer,
                    listing_contract_date, on_market_date, close_date,
                    status_change_timestamp, modification_timestamp, has_price_cut
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dk,
                    win["listing_key"],
                    win["listing_id"],
                    win["original_listing_key"],
                    win["unparsed_address"],
                    win["city"],
                    win["postal_code"],
                    win["standard_status"],
                    win["property_sub_type"],
                    win["list_price"],
                    win["original_list_price"],
                    win["close_price"],
                    win["living_area"],
                    win["bedrooms_total"],
                    win["bathrooms_total_integer"],
                    win["listing_contract_date"],
                    win["on_market_date"],
                    win["close_date"],
                    win["status_change_timestamp"],
                    win["modification_timestamp"],
                    cut,
                ),
            )

        # Detect duplicate suspects (shared ListingId or strict prefix-nested address on same postal_code + on_market_date).
        conn.execute("DELETE FROM duplicate_suspects")
        buckets: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = {}
        for dk, win in current_rows:
            z = normalize_key_part(win.get("postal_code"))
            omd = normalize_key_part(win.get("on_market_date"))
            if z and omd:
                buckets.setdefault((z, omd), []).append((dk, win))

        for items in buckets.values():
            if len(items) < 2:
                continue
            items.sort(key=lambda x: x[0])
            for i in range(len(items)):
                dk_a, a = items[i]
                toks_a = normalize_key_part(a.get("unparsed_address")).split()
                lid_a = normalize_key_part(a.get("listing_id"))
                for j in range(i + 1, len(items)):
                    dk_b, b = items[j]
                    toks_b = normalize_key_part(b.get("unparsed_address")).split()
                    lid_b = normalize_key_part(b.get("listing_id"))
                    reason: str | None = None
                    if lid_a and lid_a == lid_b:
                        reason = "shared_listing_id"
                    elif toks_a and toks_b and len(toks_a) != len(toks_b):
                        short, long_ = (toks_a, toks_b) if len(toks_a) < len(toks_b) else (toks_b, toks_a)
                        if long_[: len(short)] == short:
                            reason = "prefix_nested_address"
                    if reason:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO duplicate_suspects (dedupe_key_a, dedupe_key_b, reason)
                            VALUES (?, ?, ?)
                            """,
                            (dk_a, dk_b, reason),
                        )

        conn.commit()
        n_cur = int(conn.execute("SELECT COUNT(*) FROM listings_current").fetchone()[0])
        n_obs = int(conn.execute("SELECT COUNT(*) FROM observation_ledger").fetchone()[0])
        n_dup = int(conn.execute("SELECT COUNT(*) FROM duplicate_suspects").fetchone()[0])
        return {
            "listings_current": n_cur,
            "observation_rows": n_obs,
            "duplicate_suspects": n_dup,
        }
    finally:
        conn.close()


def compute_snapshot(db_path: str, as_of: str) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cities = {
            str(r[0])
            for r in conn.execute("SELECT DISTINCT city FROM observation_ledger WHERE city IS NOT NULL").fetchall()
        }
        all_districts = sorted(set(BASE_DISTRICTS) | cities)
        metro = {"active": 0, "pending": 0, "closed": 0}
        by_district = {d: {"active": 0, "pending": 0, "closed": 0} for d in all_districts}

        rows = conn.execute(
            """
            SELECT o.dedupe_key, o.city, o.standard_status
            FROM observation_ledger o
            INNER JOIN (
                SELECT dedupe_key, MAX(as_of_range_end) AS max_re
                FROM observation_ledger
                WHERE as_of_range_end <= ?
                GROUP BY dedupe_key
            ) latest
            ON o.dedupe_key = latest.dedupe_key AND o.as_of_range_end = latest.max_re
            """,
            (as_of,),
        ).fetchall()

        for row in rows:
            status = row["standard_status"]
            city = row["city"]
            bucket = None
            if status == "Active":
                bucket = "active"
            elif status == "Pending":
                bucket = "pending"
            elif status == "Closed":
                bucket = "closed"
            if bucket:
                metro[bucket] += 1
                if city in by_district:
                    by_district[city][bucket] += 1

        return {"as_of": as_of, "metro": metro, "by_district": by_district}
    finally:
        conn.close()
