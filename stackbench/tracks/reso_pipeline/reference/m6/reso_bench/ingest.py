from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_RANGE_RE = re.compile(r"(\d{8})_to_(\d{8})")

_SUBTYPE_ALIASES: dict[str, str] = {
    "single family detached": "SingleFamilyResidence",
    "singlefamilyresidence": "SingleFamilyResidence",
    "townhome": "Townhouse",
    "townhouse": "Townhouse",
    "condo": "Condominium",
    "condominium": "Condominium",
}


def init_ingest_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS raw_events (
            source_file TEXT NOT NULL,
            line_number INTEGER NOT NULL,
            range_start TEXT NOT NULL,
            range_end TEXT NOT NULL,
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
            PRIMARY KEY (source_file, line_number)
        );
        CREATE TABLE IF NOT EXISTS ingest_errors (
            source_file TEXT NOT NULL,
            line_number INTEGER NOT NULL,
            reason TEXT NOT NULL,
            raw_line TEXT,
            PRIMARY KEY (source_file, line_number)
        );
        CREATE TABLE IF NOT EXISTS ingest_runs (
            source_file TEXT PRIMARY KEY,
            range_start TEXT NOT NULL,
            range_end TEXT NOT NULL,
            pull_mtime TEXT NOT NULL,
            freshness_ts TEXT NOT NULL,
            rows_ingested INTEGER NOT NULL,
            rows_errored INTEGER NOT NULL
        );
        """
    )


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, float):
        if val != val:
            return None
        if val.is_integer():
            return str(int(val))
    s = str(val).strip()
    if not s or s.lower() in {"none", "null", "nan"}:
        return None
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s


def _clean_price(val: Any) -> float | None:
    s = _clean_str(val)
    if s is None:
        return None
    s = s.replace("$", "").replace(",", "").strip()
    if not s:
        return None
    return float(s)


def _clean_float(val: Any) -> float | None:
    s = _clean_str(val)
    if s is None:
        return None
    return float(s)


def _clean_int(val: Any) -> int | None:
    f = _clean_float(val)
    if f is None:
        return None
    return int(round(f))


def _normalize_subtype(val: Any) -> str | None:
    s = _clean_str(val)
    if s is None:
        return None
    return _SUBTYPE_ALIASES.get(s.lower(), s)


def normalize_timestamp_utc(val: Any) -> str | None:
    s = _clean_str(val)
    if s is None:
        return None
    iso = s[:-1] + "+00:00" if s.endswith("Z") else s
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_range(filename: str) -> tuple[str, str]:
    m = _RANGE_RE.search(filename)
    if not m:
        raise ValueError(f"Filename missing YYYYMMDD_to_YYYYMMDD range: {filename}")
    s_raw, e_raw = m.group(1), m.group(2)
    return (
        f"{s_raw[:4]}-{s_raw[4:6]}-{s_raw[6:8]}",
        f"{e_raw[:4]}-{e_raw[4:6]}-{e_raw[6:8]}",
    )


def _normalize_record(rec: dict[str, Any]) -> dict[str, Any]:
    pricing = rec.get("pricing") if isinstance(rec.get("pricing"), dict) else {}
    list_price_raw = rec.get("ListPrice") if rec.get("ListPrice") not in (None, "") else pricing.get("current")
    orig_price_raw = (
        rec.get("OriginalListPrice")
        if rec.get("OriginalListPrice") not in (None, "")
        else pricing.get("original")
    )
    close_price_raw = rec.get("ClosePrice") if rec.get("ClosePrice") not in (None, "") else pricing.get("close")
    subtype_raw = rec.get("PropertySubType") if rec.get("PropertySubType") not in (None, "") else rec.get("subtype")

    return {
        "listing_key": _clean_str(rec.get("ListingKey")),
        "listing_id": _clean_str(rec.get("ListingId")),
        "original_listing_key": _clean_str(rec.get("OriginalListingKey")),
        "unparsed_address": _clean_str(rec.get("UnparsedAddress")),
        "city": _clean_str(rec.get("City")),
        "postal_code": _clean_str(rec.get("PostalCode")),
        "standard_status": _clean_str(rec.get("StandardStatus")),
        "property_sub_type": _normalize_subtype(subtype_raw),
        "list_price": _clean_price(list_price_raw),
        "original_list_price": _clean_price(orig_price_raw),
        "close_price": _clean_price(close_price_raw),
        "living_area": _clean_float(rec.get("LivingArea")),
        "bedrooms_total": _clean_int(rec.get("BedroomsTotal")),
        "bathrooms_total_integer": _clean_int(rec.get("BathroomsTotalInteger")),
        "listing_contract_date": _clean_str(rec.get("ListingContractDate")),
        "on_market_date": _clean_str(rec.get("OnMarketDate")),
        "close_date": _clean_str(rec.get("CloseDate")),
        "status_change_timestamp": normalize_timestamp_utc(rec.get("StatusChangeTimestamp")),
        "modification_timestamp": normalize_timestamp_utc(rec.get("ModificationTimestamp")),
    }


def _insert_event(
    conn: sqlite3.Connection,
    source_file: str,
    line_number: int,
    range_start: str,
    range_end: str,
    norm: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO raw_events (
            source_file, line_number, range_start, range_end,
            listing_key, listing_id, original_listing_key, unparsed_address,
            city, postal_code, standard_status, property_sub_type,
            list_price, original_list_price, close_price, living_area,
            bedrooms_total, bathrooms_total_integer,
            listing_contract_date, on_market_date, close_date,
            status_change_timestamp, modification_timestamp
        ) VALUES (
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?,
            ?, ?, ?,
            ?, ?
        )
        """,
        (
            source_file,
            line_number,
            range_start,
            range_end,
            norm["listing_key"],
            norm["listing_id"],
            norm["original_listing_key"],
            norm["unparsed_address"],
            norm["city"],
            norm["postal_code"],
            norm["standard_status"],
            norm["property_sub_type"],
            norm["list_price"],
            norm["original_list_price"],
            norm["close_price"],
            norm["living_area"],
            norm["bedrooms_total"],
            norm["bathrooms_total_integer"],
            norm["listing_contract_date"],
            norm["on_market_date"],
            norm["close_date"],
            norm["status_change_timestamp"],
            norm["modification_timestamp"],
        ),
    )


def _insert_error(
    conn: sqlite3.Connection, source_file: str, line_number: int, reason: str, raw_line: str
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO ingest_errors (source_file, line_number, reason, raw_line)
        VALUES (?, ?, ?, ?)
        """,
        (source_file, line_number, reason, raw_line[:1000]),
    )


def ingest_directory(raw_dir: Path, db_path: Path) -> dict[str, int]:
    if not raw_dir.is_dir():
        raise FileNotFoundError(f"raw_dir does not exist or is not a directory: {raw_dir}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        init_ingest_schema(conn)
        files_processed = 0
        files_skipped = 0
        total_ingested = 0
        total_errored = 0

        for entry in sorted(raw_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_file():
                continue
            name = entry.name
            if name.startswith(".") or name.endswith(".tmp"):
                files_skipped += 1
                continue
            suffix = entry.suffix.lower()
            if suffix not in {".csv", ".ndjson"}:
                files_skipped += 1
                continue

            r_start, r_end = _extract_range(name)
            mtime_iso = datetime.fromtimestamp(entry.stat().st_mtime, tz=UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            freshness_ts = max(mtime_iso, f"{r_end}T23:59:59Z")
            file_ingested = 0
            file_errored = 0

            if suffix == ".csv":
                raw_lines = entry.read_text(encoding="utf-8", errors="replace").splitlines()
                if raw_lines:
                    header = next(csv.reader(io.StringIO(raw_lines[0])))
                    expected_len = len(header)
                    for lineno, raw_line in enumerate(raw_lines[1:], start=2):
                        if not raw_line.strip():
                            continue
                        try:
                            fields = next(csv.reader(io.StringIO(raw_line)))
                            if len(fields) != expected_len:
                                raise ValueError(
                                    f"column_count_mismatch: expected {expected_len}, got {len(fields)}"
                                )
                            rec = dict(zip(header, fields, strict=True))
                            norm = _normalize_record(rec)
                            _insert_event(conn, name, lineno, r_start, r_end, norm)
                            file_ingested += 1
                        except Exception as exc:
                            _insert_error(conn, name, lineno, str(exc), raw_line)
                            file_errored += 1
            else:
                raw_lines = entry.read_text(encoding="utf-8", errors="replace").splitlines()
                for lineno, raw_line in enumerate(raw_lines, start=1):
                    if not raw_line.strip():
                        continue
                    try:
                        rec = json.loads(raw_line)
                        if not isinstance(rec, dict):
                            raise ValueError("ndjson_not_object")
                        norm = _normalize_record(rec)
                        _insert_event(conn, name, lineno, r_start, r_end, norm)
                        file_ingested += 1
                    except Exception as exc:
                        _insert_error(conn, name, lineno, str(exc), raw_line)
                        file_errored += 1

            conn.execute(
                """
                INSERT INTO ingest_runs (
                    source_file, range_start, range_end, pull_mtime, freshness_ts,
                    rows_ingested, rows_errored
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_file) DO UPDATE SET
                    range_start=excluded.range_start,
                    range_end=excluded.range_end,
                    pull_mtime=excluded.pull_mtime,
                    freshness_ts=excluded.freshness_ts,
                    rows_ingested=excluded.rows_ingested,
                    rows_errored=excluded.rows_errored
                """,
                (name, r_start, r_end, mtime_iso, freshness_ts, file_ingested, file_errored),
            )
            files_processed += 1
            total_ingested += file_ingested
            total_errored += file_errored

        conn.commit()
        return {
            "files_processed": files_processed,
            "files_skipped": files_skipped,
            "rows_ingested": total_ingested,
            "rows_errored": total_errored,
        }
    finally:
        conn.close()
