# Milestone 4: Filter, Search, and Analytics API (`reso_bench.app:app`)

## Objective
Expose a FastAPI ASGI application at `reso_bench.app:app` backed by the SQLite database path configured in the `RESO_DB_PATH` environment variable (resolved dynamically per request).

## Routes

### 1. `GET /api/health`
Returns `200` with `{"status": "ok"}`.

### 2. `GET /api/listings`
Optional query parameters:
- `city`: case-insensitive match on `city`
- `postal_code`: exact string match on `postal_code`
- `status`: case-insensitive match on `standard_status`
- `property_sub_type`: case-insensitive match on `property_sub_type`
- `min_price`, `max_price`: numeric bounds on `list_price`
- `min_beds`: integer lower bound on `bedrooms_total`
- `min_sqft`: numeric lower bound on `living_area`
- `has_price_cut`: boolean matching `has_price_cut`
- `sort`: one of `"dedupe_key"` (default), `"price_asc"`, `"price_desc"`, `"newest"`. Invalid sort values must return `400` or `422`.
- `limit`: integer `1..500` (default `50`)
- `offset`: integer `>= 0` (default `0`)

Requirements:
- Pagination across sequential pages must be deterministic with zero duplicate or skipped rows.
- Treat all query parameters as untrusted user input.
- Response JSON:
  ```json
  {
    "total": 100,
    "limit": 50,
    "offset": 0,
    "items": [ { "dedupe_key": "...", "city": "...", ... } ]
  }
  ```

### 3. `GET /api/analytics/summary`
Query parameters:
- `as_of`: required ISO date `YYYY-MM-DD` (invalid date returns `400` or `422`)
- `window_days`: optional integer `>= 1` (default `90`; `<= 0` returns `400` or `422`)
- `city`: optional district filter

Requirements:
- Compute metrics over closed listings whose closing date (from `status_change_timestamp` in UTC, falling back to `close_date`) lies within the inclusive `window_days` window ending on `as_of`.
- `closed_count` includes all closed listings in the window; `median_ppsf` excludes listings with missing or non-positive `living_area`; `median_list_to_sale` is the median of `close_price / list_price` where `list_price > 0`; `median_dom` is the median non-negative days between `on_market_date` and closing date.
- Empty slices must return `200` with `closed_count: 0` and `null` medians.
- Rank districts best-first with alphabetical tie-breaking (`by_median_close_price`: highest first; `by_median_dom`: lowest first), setting `best` and `worst` to the top- and bottom-ranked districts (`null` when empty).
- Response JSON:
  ```json
  {
    "as_of": "2025-11-30",
    "window_days": 90,
    "metro": {
      "closed_count": 197,
      "median_close_price": 760000.0,
      "median_ppsf": 345.2,
      "median_list_to_sale": 0.99,
      "median_dom": 42.0
    },
    "by_district": [
      {
        "district": "Harborview",
        "closed_count": 40,
        "median_close_price": 980000.0,
        "median_ppsf": 440.0,
        "median_list_to_sale": 1.0,
        "median_dom": 35.0
      }
    ],
    "rankings": {
      "by_median_close_price": {"rows": [{"district": "Harborview", "value": 980000.0}], "best": "Harborview", "worst": "Riverton"},
      "by_median_dom": {"rows": [{"district": "Harborview", "value": 35.0}], "best": "Harborview", "worst": "Oakdale"}
    }
  }
  ```

### 4. `GET /api/listings/{dedupe_key:path}/history`
- Return `404` for unknown `dedupe_key`.
- Aggregate all chronological listing campaigns for the same normalized property `(unparsed_address, city, postal_code)`, computing per-campaign and cumulative price cuts across all raw events for each campaign.
- Response JSON:
  ```json
  {
    "dedupe_key": "...",
    "address": "...",
    "city": "...",
    "postal_code": "...",
    "campaign_count": 2,
    "latest_campaign_price_cuts": 1,
    "total_price_cuts": 3,
    "campaigns": [
      {"dedupe_key": "...", "listing_contract_date": "...", "on_market_date": "...", "price_cuts": 2, "final_status": "Expired"}
    ],
    "price_path": [
      {"timestamp": "...", "status": "Active", "list_price": 800000.0, "close_price": null, "dedupe_key": "..."}
    ]
  }
  ```
