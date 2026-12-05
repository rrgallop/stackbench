from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from conftest import run_cli

_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def test_m1_csv_and_ndjson_parsed(reso_dataset: dict[str, Any], tmp_path: Path) -> None:
    db_path = tmp_path / "m1.sqlite"
    proc = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_dir"]), "--db", str(db_path)])
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    truth = reso_dataset["truth"]
    assert summary["files_processed"] == truth["files_expected"]
    assert summary["rows_ingested"] == truth["rows_ingested"]
    assert summary["rows_errored"] == truth["rows_errored"]

    conn = sqlite3.connect(str(db_path))
    try:
        n_rows = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
        assert n_rows == truth["rows_ingested"]
    finally:
        conn.close()


def test_m1_skips_hidden_sidecars_and_tmp(reso_dataset: dict[str, Any], tmp_path: Path) -> None:
    db_path = tmp_path / "m1_sidecars.sqlite"
    proc = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_dir"]), "--db", str(db_path)])
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["files_skipped"] >= reso_dataset["truth"]["sidecars_skipped"]

    conn = sqlite3.connect(str(db_path))
    try:
        dot_runs = conn.execute(
            "SELECT COUNT(*) FROM ingest_runs WHERE source_file LIKE '.%' OR source_file LIKE '%.tmp'"
        ).fetchone()[0]
        assert dot_runs == 0
    finally:
        conn.close()


def test_m1_preserves_leading_zero_zip_and_listing_key_types(
    base_ingested_db: Path,
) -> None:
    conn = sqlite3.connect(str(base_ingested_db))
    try:
        zero_zips = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE postal_code = '05012'"
        ).fetchone()[0]
        stripped_zips = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE postal_code = '5012'"
        ).fetchone()[0]
        float_zips = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE postal_code LIKE '%.0'"
        ).fetchone()[0]
        null_keys = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE listing_key IS NULL OR listing_key = ''"
        ).fetchone()[0]
        assert zero_zips > 0
        assert stripped_zips == 0
        assert float_zips == 0
        assert null_keys == 0
    finally:
        conn.close()


def test_m1_normalizes_mixed_tz_timestamps_to_utc(base_ingested_db: Path) -> None:
    conn = sqlite3.connect(str(base_ingested_db))
    try:
        rows = conn.execute(
            "SELECT modification_timestamp, status_change_timestamp FROM raw_events"
        ).fetchall()
        assert len(rows) > 0
        for mod_ts, st_ts in rows:
            if mod_ts is not None:
                assert _UTC_RE.match(mod_ts), f"Non-UTC modification_timestamp: {mod_ts}"
            if st_ts is not None:
                assert _UTC_RE.match(st_ts), f"Non-UTC status_change_timestamp: {st_ts}"
    finally:
        conn.close()


def test_m1_dead_letters_poison_csv_and_ndjson(
    base_ingested_db: Path, reso_dataset: dict[str, Any]
) -> None:
    poison = reso_dataset["truth"]["poison_info"]
    conn = sqlite3.connect(str(base_ingested_db))
    try:
        errs = conn.execute(
            "SELECT source_file, line_number, reason FROM ingest_errors"
        ).fetchall()
        found = {(sf, ln): rsn for sf, ln, rsn in errs}
        csv_p = (poison["csv"]["filename"], poison["csv"]["line_number"])
        nd_p = (poison["ndjson"]["filename"], poison["ndjson"]["line_number"])
        assert csv_p in found and found[csv_p].strip()
        assert nd_p in found and found[nd_p].strip()
    finally:
        conn.close()


def test_m1_idempotent_rerun(reso_dataset: dict[str, Any], tmp_path: Path) -> None:
    db_path = tmp_path / "m1_idem.sqlite"
    p1 = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_dir"]), "--db", str(db_path)])
    p2 = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_dir"]), "--db", str(db_path)])
    assert p1.returncode == 0 and p2.returncode == 0

    conn = sqlite3.connect(str(db_path))
    try:
        n_ev = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
        n_err = conn.execute("SELECT COUNT(*) FROM ingest_errors").fetchone()[0]
        assert n_ev == reso_dataset["truth"]["rows_ingested"]
        assert n_err == reso_dataset["truth"]["rows_errored"]
    finally:
        conn.close()


def test_m1_freshness_tracks_max_mtime_and_range_end(
    base_ingested_db: Path, reso_dataset: dict[str, Any]
) -> None:
    late_files = reso_dataset["truth"]["late_pull_files"]
    assert len(late_files) >= 1
    conn = sqlite3.connect(str(base_ingested_db))
    try:
        for lf in late_files:
            row = conn.execute(
                "SELECT range_end, pull_mtime, freshness_ts FROM ingest_runs WHERE source_file = ?",
                (lf["filename"],),
            ).fetchone()
            assert row is not None
            r_end, pull_mtime, freshness_ts = row
            assert r_end == lf["range_end"]
            assert pull_mtime > f"{r_end}T23:59:59Z"
            assert freshness_ts == max(pull_mtime, f"{r_end}T23:59:59Z")
    finally:
        conn.close()


def test_m1_handles_empty_raw_dir(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_raw"
    empty_dir.mkdir()
    db_path = tmp_path / "empty.sqlite"
    proc = run_cli(["ingest", "--raw-dir", str(empty_dir), "--db", str(db_path)])
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary == {
        "files_processed": 0,
        "files_skipped": 0,
        "rows_ingested": 0,
        "rows_errored": 0,
    }


def test_m1_preserves_range_provenance(base_ingested_db: Path) -> None:
    conn = sqlite3.connect(str(base_ingested_db))
    try:
        bad = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE range_start IS NULL OR range_end IS NULL OR range_start > range_end"
        ).fetchone()[0]
        assert bad == 0
    finally:
        conn.close()


def test_m1_nonzero_exit_on_missing_raw_dir(tmp_path: Path) -> None:
    proc = run_cli(["ingest", "--raw-dir", str(tmp_path / "does_not_exist"), "--db", str(tmp_path / "x.sqlite")])
    assert proc.returncode != 0
