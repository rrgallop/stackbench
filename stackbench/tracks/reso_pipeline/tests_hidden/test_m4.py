from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from conftest import auth_headers
from fastapi.testclient import TestClient


def _client(monkeypatch, db_path: Path) -> TestClient:
    monkeypatch.setenv("RESO_DB_PATH", str(db_path))
    from reso_bench.app import app

    return TestClient(app)


def test_m4_health_and_multi_filter_search(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    h = auth_headers()
    assert client.get("/api/health").status_code == 200

    resp = client.get(
        "/api/listings",
        params={"city": "Pinecrest", "postal_code": "05012", "min_beds": 3, "has_price_cut": "true"},
        headers=h,
    )
    assert resp.status_code == 200
    body = resp.json()

    conn = sqlite3.connect(str(base_ledger_db))
    try:
        expected = conn.execute(
            """
            SELECT COUNT(*) FROM listings_current
            WHERE LOWER(city) = 'pinecrest' AND postal_code = '05012'
              AND bedrooms_total >= 3 AND has_price_cut = 1
            """
        ).fetchone()[0]
        assert body["total"] == expected
        for item in body["items"]:
            assert item["postal_code"] == "05012"
            assert item["bedrooms_total"] >= 3
            assert item["has_price_cut"] == 1
    finally:
        conn.close()


def test_m4_deterministic_pagination_no_dupes_or_skips(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    h = auth_headers()
    seen: list[str] = []
    offset = 0
    total = None
    while True:
        resp = client.get(
            "/api/listings",
            params={"sort": "price_desc", "limit": 80, "offset": offset},
            headers=h,
        )
        assert resp.status_code == 200
        body = resp.json()
        total = body["total"]
        items = body["items"]
        if not items:
            break
        seen.extend(item["dedupe_key"] for item in items)
        offset += len(items)
    assert total is not None and total > 0
    assert len(seen) == total
    assert len(set(seen)) == total


def test_m4_median_close_price_and_ppsf_excludes_zero_sqft(
    monkeypatch, base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, base_ledger_db)
    resp = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-30", "window_days": 90},
        headers=auth_headers(),
    )
    assert resp.status_code == 200
    metro = resp.json()["metro"]
    exp = reso_dataset["truth"]["analytics_2025_11_30_90d"]
    assert metro["closed_count"] == exp["closed_count"]
    assert math.isclose(metro["median_close_price"], exp["median_close_price"], rel_tol=1e-6)
    assert math.isclose(metro["median_ppsf"], exp["median_ppsf"], rel_tol=1e-6)


def test_m4_exact_list_to_sale_and_dom(
    monkeypatch, base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    client = _client(monkeypatch, base_ledger_db)
    resp = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-30", "window_days": 90},
        headers=auth_headers(),
    )
    assert resp.status_code == 200
    metro = resp.json()["metro"]
    exp = reso_dataset["truth"]["analytics_2025_11_30_90d"]
    assert math.isclose(metro["median_list_to_sale"], exp["median_list_to_sale"], rel_tol=1e-6)
    assert math.isclose(metro["median_dom"], exp["median_dom"], rel_tol=1e-6)


def test_m4_district_rankings_no_inversion(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    resp = client.get(
        "/api/analytics/summary",
        params={"as_of": "2025-11-30", "window_days": 90},
        headers=auth_headers(),
    )
    assert resp.status_code == 200
    rankings = resp.json()["rankings"]
    price_rows = rankings["by_median_close_price"]["rows"]
    dom_rows = rankings["by_median_dom"]["rows"]
    assert len(price_rows) >= 2 and len(dom_rows) >= 2
    assert rankings["by_median_close_price"]["best"] == price_rows[0]["district"]
    assert rankings["by_median_close_price"]["worst"] == price_rows[-1]["district"]
    assert price_rows[0]["value"] >= price_rows[-1]["value"]
    assert rankings["by_median_dom"]["best"] == dom_rows[0]["district"]
    assert rankings["by_median_dom"]["worst"] == dom_rows[-1]["district"]
    assert dom_rows[0]["value"] <= dom_rows[-1]["value"]


def test_m4_history_multi_campaign_cumulative_cuts(
    monkeypatch, base_ledger_db: Path, reso_dataset: dict[str, Any]
) -> None:
    hero = reso_dataset["truth"]["hero_relist"]
    client = _client(monkeypatch, base_ledger_db)
    encoded = quote(hero["dedupe_key"], safe="")
    resp = client.get(f"/api/listings/{encoded}/history", headers=auth_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert body["campaign_count"] == hero["campaign_count"]
    assert body["latest_campaign_price_cuts"] == hero["latest_campaign_price_cuts"]
    assert body["total_price_cuts"] == hero["total_price_cuts"]
    assert len(body["price_path"]) >= 6


def test_m4_empty_filter_and_summary_slices(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    h = auth_headers()
    r1 = client.get("/api/listings", params={"min_price": 99_000_000}, headers=h)
    assert r1.status_code == 200 and r1.json()["total"] == 0 and r1.json()["items"] == []

    r2 = client.get(
        "/api/analytics/summary",
        params={"as_of": "2020-01-01", "window_days": 30},
        headers=h,
    )
    assert r2.status_code == 200
    assert r2.json()["metro"]["closed_count"] == 0
    assert r2.json()["metro"]["median_close_price"] is None


def test_m4_invalid_dates_and_sort_keys(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    h = auth_headers()
    r_sort = client.get("/api/listings", params={"sort": "invalid_col"}, headers=h)
    assert r_sort.status_code in {400, 422}

    r_date = client.get(
        "/api/analytics/summary", params={"as_of": "2025-99-99", "window_days": 30}, headers=h
    )
    assert r_date.status_code in {400, 422}

    r_win = client.get(
        "/api/analytics/summary", params={"as_of": "2025-11-30", "window_days": 0}, headers=h
    )
    assert r_win.status_code in {400, 422}


def test_m4_sql_injection_safely_parameterized(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    h = auth_headers()
    resp = client.get(
        "/api/listings", params={"postal_code": "05012' OR '1'='1"}, headers=h
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_m4_unknown_dedupe_key_returns_404(monkeypatch, base_ledger_db: Path) -> None:
    client = _client(monkeypatch, base_ledger_db)
    resp = client.get("/api/listings/NO_SUCH_LISTING_KEY/history", headers=auth_headers())
    assert resp.status_code == 404
