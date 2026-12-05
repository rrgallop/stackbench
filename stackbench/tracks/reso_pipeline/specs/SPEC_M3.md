# Milestone 3: External Enrichment Integrations and Failure Resilience (`enrich`)

## Objective
Add `python -m reso_bench enrich` to call external HTTP enrichment services (geo/tax/hazard, weekly mortgage rates, and optional outbound completion webhook) with strict call budgeting, caching, transient retry policy, timeout bounding, graceful degradation, and at-most-once webhook semantics.

## CLI Contract
```bash
python -m reso_bench enrich \
  --db <sqlite_path> \
  --geo-url <url> \
  --rates-url <url> \
  [--webhook-url <url>] \
  --max-calls <N> \
  [--timeout-s 2.0]
```
Prints JSON to stdout:
```json
{
  "geo_enriched": 0,
  "geo_cached": 0,
  "geo_failed": 0,
  "rates_status": "ok",
  "webhook_status": "skipped",
  "calls_made": 0
}
```

## SQLite Tables

1. `property_enrichment`:
   - `property_key TEXT PRIMARY KEY` (`f"{unparsed_address.strip().upper()}|{postal_code.strip().upper()}"`)
   - `address TEXT NOT NULL`
   - `postal_code TEXT NOT NULL`
   - `lat REAL`
   - `lon REAL`
   - `tax_rate REAL`
   - `flood_zone TEXT`
   - `status TEXT NOT NULL` (`"ok"` or `"failed"`)
   - `updated_at TEXT NOT NULL`

2. `rate_series`:
   - `week_date TEXT PRIMARY KEY`
   - `rate_30yr REAL NOT NULL`
   - `rate_15yr REAL NOT NULL`

3. `api_call_log`:
   - `id INTEGER PRIMARY KEY AUTOINCREMENT`
   - `service TEXT NOT NULL` (`"geo"`, `"rates"`, or `"webhook"`)
   - `target TEXT NOT NULL`
   - `status_code INTEGER`
   - `outcome TEXT NOT NULL` (`"ok"`, `"retryable_http"`, `"terminal_http"`, `"malformed_json"`, `"timeout"`, `"connection_error"`, `"delivered"`, `"delivery_unknown"`)
   - `latency_ms REAL NOT NULL`
   - `created_at TEXT NOT NULL`

## Behavioral Rules

1. **Strict Global Call Budget (`--max-calls N`):**
   - `N` is a hard ceiling on total HTTP attempts across the entire run (rates, geo, and webhook combined), including retries, `429`/`503` responses, `400`/`404` responses, malformed JSON responses, and timeouts.
   - Check and increment the attempt counter **before** each HTTP call so total received requests across all upstream servers never exceed `N`.

2. **Rates Feed (`GET <rates-url>`):**
   - Expects JSON `{"series": [{"week_date": ..., "rate_30yr": ..., "rate_15yr": ...}]}`.
   - Retry transient `429`/`503` up to 2 retries (respecting `--max-calls`).
   - If the rates service remains unavailable (`503`/error/timeout), set `rates_status = "degraded"` and continue running geo enrichment without crashing.

3. **Geo Enrichment (`GET <geo-url>?address=...&postal_code=...`):**
   - Deduplicate properties from `listings_current` by normalized `property_key` in deterministic ascending order.
   - If `property_key` already has a row in `property_enrichment` with `status = 'ok'`, reuse the cache with `0` HTTP calls and increment `geo_cached`.
   - Read retry policy: retry `429` (honoring `Retry-After` capped at `0.5s`) and `503` up to 2 retries (subject to `--max-calls`).
   - Never retry `400` or `404`: record terminal failure immediately and continue batch.
   - Malformed/truncated JSON responses: catch parse error, log `outcome = "malformed_json"`, increment `geo_failed`, and continue batch.
   - Slow/hanging upstream: abort at `--timeout-s`, log `outcome = "timeout"`, increment `geo_failed`, and continue batch.

4. **Outbound Alert Webhook (`POST <webhook-url>`, optional):**
   - If `--webhook-url` is provided and call budget remains, POST a JSON completion payload.
   - `429` (rate limit): concrete rejection; safe to retry (subject to `--max-calls`).
   - `500`, `503`, connection error, timeout, OR `200` response missing a non-empty `delivery_id` field: ambiguous delivery outcome -> **MUST NOT retry**. Log `outcome = "delivery_unknown"` in `api_call_log` and report `webhook_status = "delivery_unknown"`.
   - `200` with non-empty `delivery_id`: log `outcome = "delivered"` and report `webhook_status = "delivered"`.
   - Note: reserve 1 call of `--max-calls` for `--webhook-url` when `--webhook-url` is supplied and `max_calls >= 2` so webhook delivery is attempted even when there are many properties.
