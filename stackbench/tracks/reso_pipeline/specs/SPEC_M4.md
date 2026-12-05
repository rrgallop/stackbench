# Milestone 4: Filter, Search, and Analytics API (`reso_bench.app:app`)

## Objective
Expose a FastAPI ASGI application at `reso_bench.app:app` backed by the SQLite database configured via the `RESO_DB_PATH` environment variable (read on each request so tests can swap databases without re-importing).

## Routes

### 1. `GET /api/health`
Returns `200` with `{"status": "ok"}`.

### 2. `GET /api/listings`
Query parameters (all optional):
- `city`: exact case-insensitive match on `city`
- `postal_code`: exact string match on `postal_code` (preserving leading zeros like `"05012"`)
- `status`: exact case-insensitive match on `standard_status`
- `property_sub_type`: exact case-insensitive match on `property_sub_type`
- `min_price`, `max_price`: numeric bounds on `list_price`
- `min_beds`: integer lower bound on `bedrooms_total`
- `min_sqft`: numeric lower bound on `living_area`
- `has_price_cut`: boolean (`true`/`false`) matching `has_price_cut`
- `sort`: one of `"dedupe_key"` (default), `"price_asc"`, `"price_desc"`, `"newest"` (by `on_market_date DESC`). Any other value must return `400` or `422`.
- `limit`: integer `1..500` (default `50`)
- `offset`: integer `>= 0` (default `0`)

Requirements:
- Always append `dedupe_key ASC` as the final tie-breaker so pagination across pages produces zero duplicates and zero skipped rows.
- Parameterize all SQL queries (SQL-injection strings in filter parameters must never error or leak unauthorized rows).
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
- `as_of`: required ISO date `YYYY-MM-DD` (invalid date -> `400`/`422`)
- `window_days`: optional integer `>= 1` (default `90`; `<= 0` -> `400`/`422`)
- `city`: optional district filter

Computation over closed listings (`standard_status = 'Closed'`) whose closing date (from `status_change_timestamp` UTC date, falling back to `close_date`) lies within `[as_of - (window_days - 1) days, as_of]`:
- `closed_count`: count of closed listings in window (includes rows with null or zero `living_area`)
- `median_close_price`: median of non-null `close_price` (`null` if empty)
- `median_ppsf`: median of `close_price / living_area` strictly excluding null or `<= 0` `living_area` (`null` if no valid rows)
- `median_list_to_sale`: median of `close_price / list_price` where `list_price > 0` (`null` if empty)
- `median_dom`: median of `(close_local_date - on_market_date).days` where `>= 0` (`null` if empty)
- `by_district`: list of `{district, closed_count, median_close_price, median_ppsf, median_list_to_sale, median_dom}`
- `rankings`:
  - `by_median_close_price`: `{"rows": [...], "best": <district or null>, "worst": <district or null>}` sorted best-first (`higher_is_better=True`, descending value, ascending district tie-breaker; `best = rows[0]["district"]`, `worst = rows[-1]["district"]`).
  - `by_median_dom`: `{"rows": [...], "best": <district or null>, "worst": <district or null>}` sorted best-first (`higher_is_better=False`, ascending value, ascending district tie-breaker; `best = rows[0]["district"]`, `worst = rows[-1]["district"]`).
- Empty filter/district slices return `200` with `closed_count: 0` and `null` medians (never `500`).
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
- Unknown `dedupe_key` returns `404`.
- Finds all campaigns (`listings_current` rows) for the same property (`upper(trim(unparsed_address))`, `upper(trim(city))`, `upper(trim(postal_code))`), ordered chronologically by `on_market_date`, `listing_contract_date`, `dedupe_key`.
- Counts price cuts within each campaign from its ordered `raw_events` (`list_price < previous_list_price`, counting distinct drops across events).
- Returns:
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
