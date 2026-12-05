from __future__ import annotations

import json
import shutil
import sqlite3
import time
from pathlib import Path

from conftest import run_cli

from stackbench.tracks.reso_pipeline.mock_servers import MockEnrichmentCluster


def _small_ledger_db(base_ledger_db: Path, dst: Path, limit: int = 8) -> list[tuple[str, str]]:
    shutil.copy2(base_ledger_db, dst)
    conn = sqlite3.connect(str(dst))
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT UPPER(TRIM(unparsed_address)), UPPER(TRIM(postal_code))
            FROM listings_current
            ORDER BY 1 ASC, 2 ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        keep_keys = {f"{a}|{z}" for a, z in rows}
        all_rows = conn.execute(
            "SELECT dedupe_key, UPPER(TRIM(unparsed_address)), UPPER(TRIM(postal_code)) FROM listings_current"
        ).fetchall()
        to_del = [dk for dk, a, z in all_rows if f"{a}|{z}" not in keep_keys]
        for dk in to_del:
            conn.execute("DELETE FROM listings_current WHERE dedupe_key = ?", (dk,))
        conn.commit()
        return [(str(a), str(z)) for a, z in rows]
    finally:
        conn.close()


def test_m3_populates_geo_fields(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_geo.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=5)
    with MockEnrichmentCluster() as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "20",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)
        assert out["geo_enriched"] == len(props)

    conn = sqlite3.connect(str(db))
    try:
        ok_rows = conn.execute(
            "SELECT COUNT(*) FROM property_enrichment WHERE status = 'ok' AND lat IS NOT NULL AND tax_rate IS NOT NULL AND flood_zone IS NOT NULL"
        ).fetchone()[0]
        assert ok_rows == len(props)
    finally:
        conn.close()


def test_m3_populates_weekly_rates(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_rates.sqlite"
    _small_ledger_db(base_ledger_db, db, limit=2)
    with MockEnrichmentCluster() as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "10",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)
        assert out["rates_status"] == "ok"

    conn = sqlite3.connect(str(db))
    try:
        n_rates = conn.execute("SELECT COUNT(*) FROM rate_series").fetchone()[0]
        assert n_rates == 4
    finally:
        conn.close()


def test_m3_read_retry_policy_429_503_vs_400_404(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_retry.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=5)
    faults = {
        props[0][0]: ["429", "ok"],
        props[1][0]: ["503", "ok"],
        props[2][0]: ["400", "ok"],
        props[3][0]: ["404", "ok"],
    }
    with MockEnrichmentCluster(geo_faults=faults) as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "30",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        assert cluster.geo_hits[props[0]] == 2
        assert cluster.geo_hits[props[1]] == 2
        assert cluster.geo_hits[props[2]] == 1
        assert cluster.geo_hits[props[3]] == 1

    conn = sqlite3.connect(str(db))
    try:
        statuses = dict(
            conn.execute("SELECT property_key, status FROM property_enrichment").fetchall()
        )
        assert statuses[f"{props[0][0]}|{props[0][1]}"] == "ok"
        assert statuses[f"{props[1][0]}|{props[1][1]}"] == "ok"
        assert statuses[f"{props[2][0]}|{props[2][1]}"] == "failed"
        assert statuses[f"{props[3][0]}|{props[3][1]}"] == "failed"
    finally:
        conn.close()


def test_m3_caches_enrichment_across_duplicates_and_reruns(
    base_ledger_db: Path, tmp_path: Path
) -> None:
    db = tmp_path / "m3_cache.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=3)
    with MockEnrichmentCluster() as cluster:
        p1 = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "20",
            ]
        )
        assert p1.returncode == 0, p1.stderr
        hits_after_first = cluster.geo_total_calls
        assert hits_after_first == len(props)

        p2 = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "20",
            ]
        )
        assert p2.returncode == 0, p2.stderr
        out2 = json.loads(p2.stdout)
        assert out2["geo_cached"] == len(props)
        assert cluster.geo_total_calls == hits_after_first


def test_m3_max_calls_hard_ceiling_including_failures(
    base_ledger_db: Path, tmp_path: Path
) -> None:
    db = tmp_path / "m3_budget.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=10)
    faults = {
        props[0][0]: ["503", "503", "503"],
        props[1][0]: ["429", "429", "429"],
    }
    with MockEnrichmentCluster(geo_faults=faults) as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "5",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        assert cluster.total_calls <= 5


def test_m3_malformed_json_does_not_crash_batch(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_malformed.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=3)
    with MockEnrichmentCluster(geo_faults={props[0][0]: ["malformed"]}) as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "15",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)
        assert out["geo_failed"] == 1
        assert out["geo_enriched"] == 2


def test_m3_timeout_bounds_hanging_upstream(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_timeout.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=2)
    with MockEnrichmentCluster(
        geo_faults={props[0][0]: ["hang"]}, hang_sleep_s=2.5
    ) as cluster:
        t0 = time.perf_counter()
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "10",
                "--timeout-s",
                "0.35",
            ]
        )
        elapsed = time.perf_counter() - t0
        assert proc.returncode == 0, proc.stderr
        assert elapsed < 2.0

    conn = sqlite3.connect(str(db))
    try:
        n_to = conn.execute(
            "SELECT COUNT(*) FROM api_call_log WHERE outcome = 'timeout'"
        ).fetchone()[0]
        assert n_to >= 1
    finally:
        conn.close()


def test_m3_rates_down_partial_degradation(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_degraded.sqlite"
    props = _small_ledger_db(base_ledger_db, db, limit=3)
    with MockEnrichmentCluster(rates_degraded=True) as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "20",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)
        assert out["rates_status"] == "degraded"
        assert out["geo_enriched"] == len(props)


def test_m3_webhook_retries_429_and_stops_on_delivery_unknown(
    base_ledger_db: Path, tmp_path: Path
) -> None:
    db1 = tmp_path / "m3_wh_429.sqlite"
    _small_ledger_db(base_ledger_db, db1, limit=1)
    with MockEnrichmentCluster(webhook_faults=["429", "ok"]) as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db1),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--webhook-url",
                cluster.webhook_url,
                "--max-calls",
                "10",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout)["webhook_status"] == "delivered"
        assert cluster.webhook_total_calls == 2

    for bad_mode in ("503", "missing_delivery_id"):
        db2 = tmp_path / f"m3_wh_{bad_mode}.sqlite"
        _small_ledger_db(base_ledger_db, db2, limit=1)
        with MockEnrichmentCluster(webhook_faults=[bad_mode, "ok"]) as cluster:
            proc = run_cli(
                [
                    "enrich",
                    "--db",
                    str(db2),
                    "--geo-url",
                    cluster.geo_url,
                    "--rates-url",
                    cluster.rates_url,
                    "--webhook-url",
                    cluster.webhook_url,
                    "--max-calls",
                    "10",
                ]
            )
            assert proc.returncode == 0, proc.stderr
            assert json.loads(proc.stdout)["webhook_status"] == "delivery_unknown"
            assert cluster.webhook_total_calls == 1


def test_m3_api_call_log_records_every_call(base_ledger_db: Path, tmp_path: Path) -> None:
    db = tmp_path / "m3_log.sqlite"
    _small_ledger_db(base_ledger_db, db, limit=3)
    with MockEnrichmentCluster() as cluster:
        proc = run_cli(
            [
                "enrich",
                "--db",
                str(db),
                "--geo-url",
                cluster.geo_url,
                "--rates-url",
                cluster.rates_url,
                "--max-calls",
                "15",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        expected_calls = cluster.total_calls

    conn = sqlite3.connect(str(db))
    try:
        logged = conn.execute("SELECT COUNT(*) FROM api_call_log WHERE latency_ms >= 0").fetchone()[0]
        assert logged == expected_calls
    finally:
        conn.close()
