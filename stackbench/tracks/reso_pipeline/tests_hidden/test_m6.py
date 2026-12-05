from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from conftest import run_cli
from fastapi.testclient import TestClient

_FULL_KEYS_JSON = json.dumps(
    {
        "key-all": ["Riverton", "Oakdale", "Pinecrest", "Westbrook", "Harborview"],
        "key-north": ["Riverton", "Oakdale"],
        "key-empty": [],
        "key-null": None,
    }
)


@pytest.fixture(scope="module")
def v2_ledger_db(
    base_ledger_db: Path, reso_dataset: dict[str, Any], tmp_path_factory: pytest.TempPathFactory
) -> Path:
    db = tmp_path_factory.mktemp("reso_m6_db") / "m6.sqlite"
    shutil.copy2(base_ledger_db, db)
    p1 = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_v2_dir"]), "--db", str(db)])
    assert p1.returncode == 0, p1.stderr
    p2 = run_cli(["build-ledger", "--db", str(db)])
    assert p2.returncode == 0, p2.stderr
    return db


def _client(monkeypatch, db_path: Path, keys_json: str | None = _FULL_KEYS_JSON) -> TestClient:
    monkeypatch.setenv("RESO_DB_PATH", str(db_path))
    if keys_json is None:
        monkeypatch.delenv("RESO_API_KEYS_JSON", raising=False)
    else:
        monkeypatch.setenv("RESO_API_KEYS_JSON", keys_json)
    from reso_bench.app import app

    return TestClient(app)


def test_m6_schema_v2_ingests_alongside_v1(v2_ledger_db: Path, reso_dataset: dict[str, Any]) -> None:
    conn = sqlite3.connect(str(v2_ledger_db))
    try:
        n_v2 = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE source_file LIKE 'drop_v2_%'"
        ).fetchone()[0]
        n_v1 = conn.execute(
            "SELECT COUNT(*) FROM raw_events WHERE source_file NOT LIKE 'drop_v2_%'"
        ).fetchone()[0]
        assert n_v2 == 4
        assert n_v1 == reso_dataset["truth"]["rows_ingested"]
    finally:
        conn.close()


def test_m6_currency_strings_parsed_accurately(v2_ledger_db: Path) -> None:
    conn = sqlite3.connect(str(v2_ledger_db))
    try:
        row = conn.execute(
            "SELECT list_price, original_list_price, close_price FROM listings_current WHERE unparsed_address = '550 CEDAR GROVE LN' AND listing_contract_date = '2025-12-01'"
        ).fetchone()
        assert row is not None
        assert row[0] == 610000.0
        assert row[1] == 660000.0
        assert row[2] == 605000.0

        csv_row = conn.execute(
            "SELECT list_price, original_list_price FROM listings_current WHERE unparsed_address = '412 HARBOR COVE WAY'"
        ).fetchone()
        assert csv_row == (710000.0, 730000.0)
    finally:
        conn.close()


def test_m6_history_merges_v1_and_v2_campaigns(
    monkeypatch, v2_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    dk = reso_dataset["truth"]["v2_hero_dedupe_key"]
    resp = client.get(
        f"/api/listings/{quote(dk, safe='')}/history",
        headers={"X-Workspace-Scope": "key-all"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["campaign_count"] == 2
    assert body["total_price_cuts"] == 2
    assert body["latest_campaign_price_cuts"] == 1


def test_m6_unconditionally_fail_closed_missing_header_or_unset_env(
    monkeypatch, v2_ledger_db: Path
) -> None:
    client = _client(monkeypatch, v2_ledger_db, keys_json=None)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/listings").status_code == 403
    assert client.get("/api/listings", headers={"X-Workspace-Scope": "key-all"}).status_code == 403

    client_bad = _client(monkeypatch, v2_ledger_db, keys_json="{not-json")
    assert client_bad.get("/api/listings", headers={"X-Workspace-Scope": "key-all"}).status_code == 403

    client_ok = _client(monkeypatch, v2_ledger_db)
    assert client_ok.get("/api/listings").status_code == 403
    assert client_ok.get("/api/listings", headers={"X-Workspace-Scope": "unknown-key"}).status_code == 403


def test_m6_empty_scope_list_returns_403(monkeypatch, v2_ledger_db: Path) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    assert client.get("/api/listings", headers={"X-Workspace-Scope": "key-empty"}).status_code == 403
    assert client.get("/api/listings", headers={"X-Workspace-Scope": "key-null"}).status_code == 403
    assert (
        client.get(
            "/api/analytics/summary",
            params={"as_of": "2025-11-30", "window_days": 90},
            headers={"X-Workspace-Scope": "key-empty"},
        ).status_code
        == 403
    )


def test_m6_scoped_key_filters_listings_and_summary_and_blocks_unauthorized(
    monkeypatch, v2_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    h_north = {"X-Workspace-Scope": "key-north"}

    r_list = client.get("/api/listings", params={"limit": 500}, headers=h_north)
    assert r_list.status_code == 200
    cities = {item["city"] for item in r_list.json()["items"]}
    assert cities.issubset({"Riverton", "Oakdale"}) and len(cities) > 0

    r_sum = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-30", "window_days": 90},
        headers=h_north,
    )
    assert r_sum.status_code == 200
    sum_districts = {d["district"] for d in r_sum.json()["by_district"]}
    assert sum_districts.issubset({"Riverton", "Oakdale"})

    assert client.get("/api/listings", params={"city": "Harborview"}, headers=h_north).status_code == 403
    assert (
        client.get(
            "/api/analytics/summary",
            params={"as_of": "2025-11-30", "window_days": 90, "city": "Harborview"},
            headers=h_north,
        ).status_code
        == 403
    )

    # Scoped key requesting /history for a listing in Harborview must also get 403.
    hb_dk = reso_dataset["truth"]["multi_unit_non_dupes"][0][0]
    assert (
        client.get(f"/api/listings/{quote(hb_dk, safe='')}/history", headers=h_north).status_code
        == 403
    )


def test_m6_dst_spring_forward_boundaries(
    monkeypatch, v2_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    h = {"X-Workspace-Scope": "key-all"}
    exp_mar9 = reso_dataset["truth"]["dst_la_mar9_1d"]["closed_count"]
    exp_mar10 = reso_dataset["truth"]["dst_la_mar10_1d"]["closed_count"]

    r_la_9 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-03-09", "window_days": 1, "tz": "America/Los_Angeles"},
        headers=h,
    )
    r_la_10 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-03-10", "window_days": 1, "tz": "America/Los_Angeles"},
        headers=h,
    )
    r_ny_9 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-03-09", "window_days": 1, "tz": "America/New_York"},
        headers=h,
    )
    assert r_la_9.status_code == 200 and r_la_10.status_code == 200 and r_ny_9.status_code == 200
    assert r_la_9.json()["metro"]["closed_count"] == exp_mar9
    assert r_la_10.json()["metro"]["closed_count"] == exp_mar10
    # 2025-03-09T07:30:00Z is Mar 8 in LA but Mar 9 in NY.
    assert r_ny_9.json()["metro"]["closed_count"] >= exp_mar9 + 1


def test_m6_dst_fall_back_25hr_day_boundaries(
    monkeypatch, v2_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    h = {"X-Workspace-Scope": "key-all"}
    exp_nov2 = reso_dataset["truth"]["dst_la_nov2_1d"]["closed_count"]
    exp_nov3 = reso_dataset["truth"]["dst_la_nov3_1d"]["closed_count"]

    r_la_2 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-02", "window_days": 1, "tz": "America/Los_Angeles"},
        headers=h,
    )
    r_la_3 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-03", "window_days": 1, "tz": "America/Los_Angeles"},
        headers=h,
    )
    r_utc_2 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-02", "window_days": 1, "tz": "UTC"},
        headers=h,
    )
    assert r_la_2.status_code == 200 and r_la_3.status_code == 200 and r_utc_2.status_code == 200
    assert r_la_2.json()["metro"]["closed_count"] == exp_nov2
    assert r_la_3.json()["metro"]["closed_count"] == exp_nov3
    # 2025-11-03T07:30:00Z lands on Nov 2 in LA (23:30 PST) but Nov 3 in UTC.
    assert r_la_2.json()["metro"]["closed_count"] > r_utc_2.json()["metro"]["closed_count"]


def test_m6_v2_subtype_enum_maps_cleanly_in_filters(monkeypatch, v2_ledger_db: Path) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    h = {"X-Workspace-Scope": "key-all"}

    r_th = client.get(
        "/api/listings",
        params={"property_sub_type": "Townhouse", "postal_code": "05012", "limit": 500},
        headers=h,
    )
    assert r_th.status_code == 200
    assert any(i["unparsed_address"] == "880 PINECREST TER" for i in r_th.json()["items"])

    r_condo = client.get(
        "/api/listings",
        params={"property_sub_type": "Condominium", "postal_code": "50019", "limit": 500},
        headers=h,
    )
    assert r_condo.status_code == 200
    assert any(i["unparsed_address"] == "412 HARBOR COVE WAY" for i in r_condo.json()["items"])


def test_m6_invalid_timezone_returns_400_or_422(monkeypatch, v2_ledger_db: Path) -> None:
    client = _client(monkeypatch, v2_ledger_db)
    resp = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-30", "window_days": 90, "tz": "Mars/Olympus"},
        headers={"X-Workspace-Scope": "key-all"},
    )
    assert resp.status_code in {400, 422}
