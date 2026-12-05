from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from conftest import run_cli


def test_m2_composite_key_preserves_null_listing_id_districts(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    expected = reso_dataset["truth"]["district_counts_current"]
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        actual = dict(
            conn.execute("SELECT city, COUNT(*) FROM listings_current GROUP BY city").fetchall()
        )
        for district in ("Riverton", "Oakdale", "Pinecrest", "Westbrook", "Harborview"):
            assert actual.get(district, 0) == expected[district], f"Mismatch for {district}"
    finally:
        conn.close()


def test_m2_distinct_contract_dates_stay_separate(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    hero = reso_dataset["truth"]["hero_relist"]
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        count = conn.execute(
            """
            SELECT COUNT(*) FROM listings_current
            WHERE UPPER(TRIM(unparsed_address)) = ? AND UPPER(TRIM(postal_code)) = ?
            """,
            (hero["address"].upper(), hero["postal_code"].upper()),
        ).fetchone()[0]
        assert count == hero["campaign_count"]
    finally:
        conn.close()


def test_m2_prefix_nested_address_edits_flagged(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    pairs = reso_dataset["truth"]["prefix_suspect_pairs"]
    assert len(pairs) >= 2
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        found = {
            tuple(sorted((a, b)))
            for a, b in conn.execute(
                "SELECT dedupe_key_a, dedupe_key_b FROM duplicate_suspects"
            ).fetchall()
        }
        for a, b in pairs[:2]:
            assert tuple(sorted((a, b))) in found
    finally:
        conn.close()


def test_m2_distinct_multi_unit_not_flagged(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    non_dupes = reso_dataset["truth"]["multi_unit_non_dupes"]
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        found = {
            tuple(sorted((a, b)))
            for a, b in conn.execute(
                "SELECT dedupe_key_a, dedupe_key_b FROM duplicate_suspects"
            ).fetchall()
        }
        for a, b in non_dupes:
            assert tuple(sorted((a, b))) not in found
            cnt = conn.execute(
                "SELECT COUNT(*) FROM listings_current WHERE dedupe_key IN (?, ?)", (a, b)
            ).fetchone()[0]
            assert cnt == 2
    finally:
        conn.close()


def test_m2_historical_as_of_no_terminal_hindsight(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    for as_of in ("2024-12-31", "2025-06-30"):
        proc = run_cli(["snapshot", "--db", str(base_ledger_db), "--as-of", as_of])
        assert proc.returncode == 0, proc.stderr
        actual = json.loads(proc.stdout)
        expected = reso_dataset["truth"]["snapshots"][as_of]
        assert actual["metro"] == expected["metro"]
        for d, exp_counts in expected["by_district"].items():
            assert actual["by_district"][d] == exp_counts


def test_m2_carry_forward_across_untouched_ranges(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    proc = run_cli(["snapshot", "--db", str(base_ledger_db), "--as-of", "2025-11-30"])
    assert proc.returncode == 0, proc.stderr
    actual = json.loads(proc.stdout)
    expected = reso_dataset["truth"]["snapshots"]["2025-11-30"]
    assert actual["metro"] == expected["metro"]


def test_m2_late_pull_obeys_range_end_not_mtime(
    base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    late_files = reso_dataset["truth"]["late_pull_files"]
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        for lf in late_files:
            pull_date = lf["pull_mtime"][:10]
            r_end = lf["range_end"]
            assert pull_date > r_end
            # No observation_ledger rows should have been created at the shifted pull_date unless a real drop ended there.
            cnt_re = conn.execute(
                "SELECT COUNT(*) FROM observation_ledger WHERE as_of_range_end = ?", (r_end,)
            ).fetchone()[0]
            assert cnt_re > 0
            shifted_only = conn.execute(
                """
                SELECT COUNT(*) FROM observation_ledger
                WHERE as_of_range_end = ?
                  AND as_of_range_end NOT IN (SELECT DISTINCT range_end FROM raw_events)
                """,
                (pull_date,),
            ).fetchone()[0]
            assert shifted_only == 0
    finally:
        conn.close()


def test_m2_closed_and_expired_drop_from_active(base_ledger_db: Path) -> None:
    proc = run_cli(["snapshot", "--db", str(base_ledger_db), "--as-of", "2025-11-30"])
    assert proc.returncode == 0, proc.stderr
    snap = json.loads(proc.stdout)
    conn = sqlite3.connect(str(base_ledger_db))
    try:
        cur_active = conn.execute(
            "SELECT COUNT(*) FROM listings_current WHERE standard_status = 'Active'"
        ).fetchone()[0]
        assert snap["metro"]["active"] == cur_active
    finally:
        conn.close()


def test_m2_build_ledger_idempotent(base_ledger_db: Path, tmp_path: Path) -> None:
    db_copy = tmp_path / "idem_ledger.sqlite"
    shutil.copy2(base_ledger_db, db_copy)
    p1 = run_cli(["build-ledger", "--db", str(db_copy)])
    p2 = run_cli(["build-ledger", "--db", str(db_copy)])
    assert p1.returncode == 0 and p2.returncode == 0
    assert json.loads(p1.stdout) == json.loads(p2.stdout)


def test_m2_snapshot_before_first_drop(base_ledger_db: Path) -> None:
    proc = run_cli(["snapshot", "--db", str(base_ledger_db), "--as-of", "2024-05-01"])
    assert proc.returncode == 0, proc.stderr
    snap = json.loads(proc.stdout)
    assert snap["metro"] == {"active": 0, "pending": 0, "closed": 0}
