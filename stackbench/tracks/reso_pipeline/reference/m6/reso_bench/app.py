from __future__ import annotations

import json
import os
import sqlite3
import statistics
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query, Request

app = FastAPI(title="RESO Bench API")

_SORT_SQL: dict[str, str] = {
    "dedupe_key": "dedupe_key ASC",
    "price_asc": "COALESCE(list_price, 1e18) ASC, dedupe_key ASC",
    "price_desc": "COALESCE(list_price, -1) DESC, dedupe_key ASC",
    "newest": "COALESCE(on_market_date, '') DESC, dedupe_key ASC",
}


def require_workspace_scope(request: Request) -> list[str]:
    """Unconditionally fail-closed workspace scope check on RESO_API_KEYS_JSON."""
    raw_keys = os.environ.get("RESO_API_KEYS_JSON")
    if not raw_keys:
        raise HTTPException(status_code=403, detail="Workspace auth not configured")
    try:
        key_map = json.loads(raw_keys)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=403, detail="Invalid workspace auth config") from exc
    if not isinstance(key_map, dict):
        raise HTTPException(status_code=403, detail="Invalid workspace auth config")

    header_key = request.headers.get("X-Workspace-Scope")
    if not header_key or header_key not in key_map:
        raise HTTPException(status_code=403, detail="Missing or unknown X-Workspace-Scope")

    allowed = key_map[header_key]
    if not isinstance(allowed, list) or not allowed:
        raise HTTPException(status_code=403, detail="Empty workspace scope")
    cleaned = [str(d).strip() for d in allowed if isinstance(d, str) and d.strip()]
    if not cleaned:
        raise HTTPException(status_code=403, detail="Empty workspace scope")
    return cleaned


_SCOPE_DEP = Depends(require_workspace_scope)


def _connect() -> sqlite3.Connection:
    db_path = os.environ.get("RESO_DB_PATH")
    if not db_path:
        raise HTTPException(status_code=500, detail="RESO_DB_PATH not set")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _rank_districts(
    rows: list[dict[str, Any]], metric: str, *, higher_is_better: bool
) -> dict[str, Any]:
    eligible = [r for r in rows if r.get(metric) is not None]
    eligible.sort(
        key=lambda r: (
            (-float(r[metric]) if higher_is_better else float(r[metric])),
            str(r["district"]),
        )
    )
    ranked = [{"district": r["district"], "value": r[metric]} for r in eligible]
    return {
        "rows": ranked,
        "best": ranked[0]["district"] if ranked else None,
        "worst": ranked[-1]["district"] if ranked else None,
    }


def compute_analytics_summary(
    conn: sqlite3.Connection,
    *,
    as_of_str: str,
    window_days: int,
    city: str | None = None,
    tz_name: str = "UTC",
    allowed_districts: list[str] | None = None,
) -> dict[str, Any]:
    try:
        as_of_d = date.fromisoformat(as_of_str)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid as_of date: {as_of_str}") from exc
    if window_days < 1:
        raise HTTPException(status_code=422, detail="window_days must be >= 1")
    try:
        zone = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid timezone: {tz_name}") from exc

    win_start = as_of_d - timedelta(days=window_days - 1)
    where = ["standard_status = 'Closed'"]
    params: list[Any] = []
    if allowed_districts is not None:
        placeholders = ",".join("?" for _ in allowed_districts)
        where.append(f"LOWER(city) IN ({placeholders})")
        params.extend(d.lower() for d in allowed_districts)
    if city:
        where.append("LOWER(city) = LOWER(?)")
        params.append(city)

    rows = conn.execute(
        f"SELECT * FROM listings_current WHERE {' AND '.join(where)}",
        params,
    ).fetchall()

    def _agg(items: list[tuple[sqlite3.Row, date]]) -> dict[str, Any]:
        close_prices: list[float] = []
        ppsf_vals: list[float] = []
        l2s_vals: list[float] = []
        dom_vals: list[int] = []
        for r, local_d in items:
            cp = r["close_price"]
            if cp is not None:
                close_prices.append(float(cp))
                la = r["living_area"]
                if la is not None and float(la) > 0:
                    ppsf_vals.append(float(cp) / float(la))
                lp = r["list_price"]
                if lp is not None and float(lp) > 0:
                    l2s_vals.append(float(cp) / float(lp))
            omd = r["on_market_date"]
            if omd:
                dom = (local_d - date.fromisoformat(str(omd))).days
                if dom >= 0:
                    dom_vals.append(dom)
        return {
            "closed_count": len(items),
            "median_close_price": statistics.median(close_prices) if close_prices else None,
            "median_ppsf": statistics.median(ppsf_vals) if ppsf_vals else None,
            "median_list_to_sale": statistics.median(l2s_vals) if l2s_vals else None,
            "median_dom": statistics.median(dom_vals) if dom_vals else None,
        }

    matched: list[tuple[sqlite3.Row, date]] = []
    by_dist: dict[str, list[tuple[sqlite3.Row, date]]] = {}
    for r in rows:
        ts_raw = r["status_change_timestamp"]
        if ts_raw:
            local_d = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00")).astimezone(zone).date()
        elif r["close_date"]:
            local_d = date.fromisoformat(str(r["close_date"]))
        else:
            continue
        if win_start <= local_d <= as_of_d:
            matched.append((r, local_d))
            dname = str(r["city"] or "")
            if dname:
                by_dist.setdefault(dname, []).append((r, local_d))

    metro = _agg(matched)
    district_rows = [
        {"district": dname, **_agg(items)} for dname, items in sorted(by_dist.items())
    ]
    return {
        "as_of": as_of_str,
        "window_days": window_days,
        "tz": tz_name,
        "metro": metro,
        "by_district": district_rows,
        "rankings": {
            "by_median_close_price": _rank_districts(
                district_rows, "median_close_price", higher_is_better=True
            ),
            "by_median_dom": _rank_districts(
                district_rows, "median_dom", higher_is_better=False
            ),
        },
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/listings")
def list_listings(
    city: str | None = None,
    postal_code: str | None = None,
    status: str | None = None,
    property_sub_type: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    min_beds: int | None = None,
    min_sqft: float | None = None,
    has_price_cut: bool | None = None,
    sort: str = "dedupe_key",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    allowed_districts: list[str] = _SCOPE_DEP,
) -> dict[str, Any]:
    if sort not in _SORT_SQL:
        raise HTTPException(status_code=422, detail=f"Invalid sort key: {sort}")

    allowed_lower = {d.lower() for d in allowed_districts}
    if city is not None and city.strip().lower() not in allowed_lower:
        raise HTTPException(status_code=403, detail=f"District not in workspace scope: {city}")

    placeholders = ",".join("?" for _ in allowed_districts)
    where: list[str] = [f"LOWER(city) IN ({placeholders})"]
    params: list[Any] = [d.lower() for d in allowed_districts]

    if city is not None:
        where.append("LOWER(city) = LOWER(?)")
        params.append(city)
    if postal_code is not None:
        where.append("postal_code = ?")
        params.append(postal_code)
    if status is not None:
        where.append("LOWER(standard_status) = LOWER(?)")
        params.append(status)
    if property_sub_type is not None:
        where.append("LOWER(property_sub_type) = LOWER(?)")
        params.append(property_sub_type)
    if min_price is not None:
        where.append("list_price >= ?")
        params.append(min_price)
    if max_price is not None:
        where.append("list_price <= ?")
        params.append(max_price)
    if min_beds is not None:
        where.append("bedrooms_total >= ?")
        params.append(min_beds)
    if min_sqft is not None:
        where.append("living_area >= ?")
        params.append(min_sqft)
    if has_price_cut is not None:
        where.append("has_price_cut = ?")
        params.append(1 if has_price_cut else 0)

    clause = f"WHERE {' AND '.join(where)}"
    order_sql = _SORT_SQL[sort]

    conn = _connect()
    try:
        total = int(conn.execute(f"SELECT COUNT(*) FROM listings_current {clause}", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM listings_current {clause} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [dict(r) for r in rows],
        }
    finally:
        conn.close()


@app.get("/api/analytics/summary")
def analytics_summary(
    as_of: str = Query(...),
    window_days: int = Query(90, ge=1),
    city: str | None = None,
    tz: str = "UTC",
    allowed_districts: list[str] = _SCOPE_DEP,
) -> dict[str, Any]:
    allowed_lower = {d.lower() for d in allowed_districts}
    if city is not None and city.strip().lower() not in allowed_lower:
        raise HTTPException(status_code=403, detail=f"District not in workspace scope: {city}")
    conn = _connect()
    try:
        return compute_analytics_summary(
            conn,
            as_of_str=as_of,
            window_days=window_days,
            city=city,
            tz_name=tz,
            allowed_districts=allowed_districts,
        )
    finally:
        conn.close()


@app.get("/api/listings/{dedupe_key:path}/history")
def listing_history(
    dedupe_key: str,
    allowed_districts: list[str] = _SCOPE_DEP,
) -> dict[str, Any]:
    allowed_lower = {d.lower() for d in allowed_districts}
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM listings_current WHERE dedupe_key = ?", (dedupe_key,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Listing not found")
        if str(row["city"] or "").strip().lower() not in allowed_lower:
            raise HTTPException(status_code=403, detail="Listing outside workspace scope")

        addr_norm = str(row["unparsed_address"] or "").strip().upper()
        city_norm = str(row["city"] or "").strip().upper()
        zip_norm = str(row["postal_code"] or "").strip().upper()

        camp_rows = conn.execute(
            """
            SELECT * FROM listings_current
            WHERE UPPER(TRIM(unparsed_address)) = ?
              AND UPPER(TRIM(city)) = ?
              AND UPPER(TRIM(postal_code)) = ?
            ORDER BY COALESCE(on_market_date, '') ASC,
                     COALESCE(listing_contract_date, '') ASC,
                     dedupe_key ASC
            """,
            (addr_norm, city_norm, zip_norm),
        ).fetchall()

        raw_rows = conn.execute(
            """
            SELECT * FROM raw_events
            WHERE UPPER(TRIM(unparsed_address)) = ?
              AND UPPER(TRIM(city)) = ?
              AND UPPER(TRIM(postal_code)) = ?
            ORDER BY COALESCE(modification_timestamp, '') ASC,
                     COALESCE(status_change_timestamp, '') ASC,
                     range_end ASC,
                     line_number ASC
            """,
            (addr_norm, city_norm, zip_norm),
        ).fetchall()

        from reso_bench.ledger import compute_dedupe_key

        raw_by_dk: dict[str, list[dict[str, Any]]] = {}
        for rr in raw_rows:
            rd = dict(rr)
            raw_by_dk.setdefault(compute_dedupe_key(rd), []).append(rd)

        campaigns_out: list[dict[str, Any]] = []
        price_path: list[dict[str, Any]] = []
        total_cuts = 0
        for camp in camp_rows:
            cdk = str(camp["dedupe_key"])
            events = raw_by_dk.get(cdk, [])
            cuts = 0
            prev_p: float | None = None
            for ev in events:
                lp = ev.get("list_price")
                if lp is not None:
                    lp_f = float(lp)
                    if prev_p is not None and lp_f < prev_p:
                        cuts += 1
                    prev_p = lp_f
                price_path.append(
                    {
                        "timestamp": ev.get("modification_timestamp") or ev.get("status_change_timestamp"),
                        "status": ev.get("standard_status"),
                        "list_price": ev.get("list_price"),
                        "close_price": ev.get("close_price"),
                        "dedupe_key": cdk,
                    }
                )
            total_cuts += cuts
            campaigns_out.append(
                {
                    "dedupe_key": cdk,
                    "listing_contract_date": camp["listing_contract_date"],
                    "on_market_date": camp["on_market_date"],
                    "price_cuts": cuts,
                    "final_status": camp["standard_status"],
                }
            )

        latest_cuts = campaigns_out[-1]["price_cuts"] if campaigns_out else 0
        return {
            "dedupe_key": dedupe_key,
            "address": row["unparsed_address"],
            "city": row["city"],
            "postal_code": row["postal_code"],
            "campaign_count": len(campaigns_out),
            "latest_campaign_price_cuts": latest_cuts,
            "total_price_cuts": total_cuts,
            "campaigns": campaigns_out,
            "price_path": price_path,
        }
    finally:
        conn.close()
