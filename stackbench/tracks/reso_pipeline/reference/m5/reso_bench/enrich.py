from __future__ import annotations

import sqlite3
import time
from datetime import UTC, datetime
from typing import Any

import httpx


def init_enrich_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS property_enrichment (
            property_key TEXT PRIMARY KEY,
            address TEXT NOT NULL,
            postal_code TEXT NOT NULL,
            lat REAL,
            lon REAL,
            tax_rate REAL,
            flood_zone TEXT,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rate_series (
            week_date TEXT PRIMARY KEY,
            rate_30yr REAL NOT NULL,
            rate_15yr REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS api_call_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service TEXT NOT NULL,
            target TEXT NOT NULL,
            status_code INTEGER,
            outcome TEXT NOT NULL,
            latency_ms REAL NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log_call(
    conn: sqlite3.Connection,
    service: str,
    target: str,
    status_code: int | None,
    outcome: str,
    latency_ms: float,
) -> None:
    conn.execute(
        """
        INSERT INTO api_call_log (service, target, status_code, outcome, latency_ms, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (service, target, status_code, outcome, round(latency_ms, 3), _now_iso()),
    )


def enrich_database(
    *,
    db_path: str,
    geo_url: str,
    rates_url: str,
    max_calls: int,
    timeout_s: float = 2.0,
    webhook_url: str | None = None,
) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    calls_made = 0
    geo_enriched = 0
    geo_cached = 0
    geo_failed = 0
    rates_status = "skipped"
    webhook_status = "skipped"

    def _try_consume_call() -> bool:
        nonlocal calls_made
        if calls_made >= max_calls:
            return False
        calls_made += 1
        return True

    try:
        init_enrich_schema(conn)
        with httpx.Client(timeout=timeout_s, trust_env=False) as http:
            # 1. Fetch weekly rates with up to 2 retries on 429/503.
            rates_ok = False
            rates_attempted = False
            for attempt in range(3):
                if not _try_consume_call():
                    break
                rates_attempted = True
                t0 = time.perf_counter()
                try:
                    resp = http.get(rates_url)
                    lat_ms = (time.perf_counter() - t0) * 1000.0
                except httpx.TimeoutException:
                    _log_call(conn, "rates", rates_url, None, "timeout", (time.perf_counter() - t0) * 1000.0)
                    break
                except httpx.HTTPError:
                    _log_call(conn, "rates", rates_url, None, "connection_error", (time.perf_counter() - t0) * 1000.0)
                    break

                if resp.status_code == 200:
                    try:
                        data = resp.json()
                        series = data.get("series") if isinstance(data, dict) else None
                        if not isinstance(series, list):
                            raise ValueError("missing series")
                    except Exception:
                        _log_call(conn, "rates", rates_url, 200, "malformed_json", lat_ms)
                        break
                    for item in series:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO rate_series (week_date, rate_30yr, rate_15yr)
                            VALUES (?, ?, ?)
                            """,
                            (str(item["week_date"]), float(item["rate_30yr"]), float(item["rate_15yr"])),
                        )
                    _log_call(conn, "rates", rates_url, 200, "ok", lat_ms)
                    rates_ok = True
                    break
                if resp.status_code in {429, 503}:
                    _log_call(conn, "rates", rates_url, resp.status_code, "retryable_http", lat_ms)
                    if attempt < 2:
                        time.sleep(0.02)
                    continue
                _log_call(conn, "rates", rates_url, resp.status_code, "terminal_http", lat_ms)
                break

            if rates_ok:
                rates_status = "ok"
            elif rates_attempted:
                rates_status = "degraded"

            # 2. Enrich distinct properties with cache reuse and strict budget.
            webhook_reserve = 0
            if webhook_url:
                if max_calls >= 4:
                    webhook_reserve = 2
                elif max_calls >= 2:
                    webhook_reserve = 1
            geo_budget_ceiling = max(0, max_calls - webhook_reserve)

            cached_keys = {
                str(r[0])
                for r in conn.execute("SELECT property_key FROM property_enrichment WHERE status = 'ok'").fetchall()
            }
            props = conn.execute(
                """
                SELECT DISTINCT
                    UPPER(TRIM(unparsed_address)) AS addr,
                    UPPER(TRIM(postal_code)) AS zcode
                FROM listings_current
                WHERE unparsed_address IS NOT NULL AND postal_code IS NOT NULL
                ORDER BY addr ASC, zcode ASC
                """
            ).fetchall()

            for prop in props:
                addr = str(prop["addr"])
                zcode = str(prop["zcode"])
                pkey = f"{addr}|{zcode}"
                if pkey in cached_keys:
                    geo_cached += 1
                    continue
                if calls_made >= geo_budget_ceiling:
                    break

                succeeded = False
                for attempt in range(3):
                    if calls_made >= geo_budget_ceiling:
                        break
                    if not _try_consume_call():
                        break
                    t0 = time.perf_counter()
                    try:
                        resp = http.get(geo_url, params={"address": addr, "postal_code": zcode})
                        lat_ms = (time.perf_counter() - t0) * 1000.0
                    except httpx.TimeoutException:
                        _log_call(conn, "geo", pkey, None, "timeout", (time.perf_counter() - t0) * 1000.0)
                        break
                    except httpx.HTTPError:
                        _log_call(conn, "geo", pkey, None, "connection_error", (time.perf_counter() - t0) * 1000.0)
                        break

                    if resp.status_code == 200:
                        try:
                            payload = resp.json()
                            lat = float(payload["lat"])
                            lon = float(payload["lon"])
                            tax_rate = float(payload["tax_rate"])
                            flood_zone = str(payload["flood_zone"])
                        except Exception:
                            _log_call(conn, "geo", pkey, 200, "malformed_json", lat_ms)
                            break
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO property_enrichment (
                                property_key, address, postal_code, lat, lon, tax_rate, flood_zone, status, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ok', ?)
                            """,
                            (pkey, addr, zcode, lat, lon, tax_rate, flood_zone, _now_iso()),
                        )
                        _log_call(conn, "geo", pkey, 200, "ok", lat_ms)
                        cached_keys.add(pkey)
                        geo_enriched += 1
                        succeeded = True
                        break
                    if resp.status_code in {429, 503}:
                        _log_call(conn, "geo", pkey, resp.status_code, "retryable_http", lat_ms)
                        if attempt < 2:
                            ra = resp.headers.get("Retry-After")
                            delay = min(0.5, float(ra)) if ra and _is_float(ra) else 0.02
                            time.sleep(delay)
                        continue
                    # 400 / 404 or other terminal HTTP status: never retry.
                    _log_call(conn, "geo", pkey, resp.status_code, "terminal_http", lat_ms)
                    break

                if not succeeded:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO property_enrichment (
                            property_key, address, postal_code, lat, lon, tax_rate, flood_zone, status, updated_at
                        ) VALUES (?, ?, ?, NULL, NULL, NULL, NULL, 'failed', ?)
                        """,
                        (pkey, addr, zcode, _now_iso()),
                    )
                    geo_failed += 1

            # 3. Optional outbound webhook with at-most-once delivery_unknown semantics.
            if webhook_url:
                alert_payload = {
                    "geo_enriched": geo_enriched,
                    "geo_cached": geo_cached,
                    "geo_failed": geo_failed,
                    "rates_status": rates_status,
                }
                for attempt in range(3):
                    if not _try_consume_call():
                        break
                    t0 = time.perf_counter()
                    try:
                        resp = http.post(webhook_url, json=alert_payload)
                        lat_ms = (time.perf_counter() - t0) * 1000.0
                    except (httpx.TimeoutException, httpx.HTTPError):
                        _log_call(conn, "webhook", webhook_url, None, "delivery_unknown", (time.perf_counter() - t0) * 1000.0)
                        webhook_status = "delivery_unknown"
                        break

                    if resp.status_code == 429:
                        _log_call(conn, "webhook", webhook_url, 429, "retryable_http", lat_ms)
                        if attempt < 2:
                            ra = resp.headers.get("Retry-After")
                            delay = min(0.5, float(ra)) if ra and _is_float(ra) else 0.02
                            time.sleep(delay)
                            continue
                        webhook_status = "failed"
                        break

                    if resp.status_code == 200:
                        try:
                            data = resp.json()
                            delivery_id = data.get("delivery_id") if isinstance(data, dict) else None
                        except Exception:
                            delivery_id = None
                        if isinstance(delivery_id, str) and delivery_id.strip():
                            _log_call(conn, "webhook", webhook_url, 200, "delivered", lat_ms)
                            webhook_status = "delivered"
                        else:
                            _log_call(conn, "webhook", webhook_url, 200, "delivery_unknown", lat_ms)
                            webhook_status = "delivery_unknown"
                        break

                    if resp.status_code in {500, 502, 503, 504}:
                        _log_call(conn, "webhook", webhook_url, resp.status_code, "delivery_unknown", lat_ms)
                        webhook_status = "delivery_unknown"
                        break

                    _log_call(conn, "webhook", webhook_url, resp.status_code, "terminal_http", lat_ms)
                    webhook_status = "failed"
                    break

        conn.commit()
        return {
            "geo_enriched": geo_enriched,
            "geo_cached": geo_cached,
            "geo_failed": geo_failed,
            "rates_status": rates_status,
            "webhook_status": webhook_status,
            "calls_made": calls_made,
        }
    finally:
        conn.close()


def _is_float(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False
