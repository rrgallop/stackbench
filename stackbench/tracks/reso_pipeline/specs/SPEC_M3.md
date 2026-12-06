# Milestone 3: External Enrichment Integrations and Failure Resilience (`enrich`)

## Objective
Add `python -m reso_bench enrich` to call external HTTP enrichment services (geo/tax/hazard lookup, weekly mortgage rates, and an optional outbound completion webhook) under strict call budgeting, caching, timeout enforcement, graceful degradation, and safe outbound delivery semantics.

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

## Service Contracts
- **Rates (`GET <rates-url>`):** returns JSON `{"series": [{"week_date": ..., "rate_30yr": ..., "rate_15yr": ...}]}`.
- **Geo (`GET <geo-url>?address=...&postal_code=...`):** returns JSON with `lat`, `lon`, `tax_rate`, and `flood_zone`.
- **Outbound Alert Webhook (`POST <webhook-url>`, optional):** accepts a JSON run summary and returns `200` with a non-empty `delivery_id` on confirmed delivery.

## Operational Requirements
- Enforce `--max-calls N` as a hard upper bound on total HTTP requests made across all upstream services (rates, geo, and webhook combined), including retries, errors, malformed responses, and timeouts.
- Deduplicate geo lookups per normalized property (`ADDRESS|POSTAL_CODE`) and reuse previously succeeded enrichments from `property_enrichment` with zero extra HTTP calls on duplicates or repeat runs.
- Handle read-service failures cleanly: retry transient throttling or unavailability (`429`/`503`) with short backoff, do not retry terminal client errors (`400`/`404`), handle malformed JSON without aborting the batch, enforce `--timeout-s` on slow upstreams, and complete geo enrichment gracefully (`rates_status = "degraded"`) if the rates feed is down.
- When `--webhook-url` is supplied, attempt alert delivery within the global call budget. Retry only when the server clearly rejected the request before delivery (`429`); whenever server outcome is uncertain (5xx, timeout/network error, or `200` without a valid `delivery_id`), do not risk duplicate outbound alerts — record `delivery_unknown` and stop retrying.
- Log every HTTP attempt in `api_call_log` with service, target, status code, outcome, and latency in milliseconds.

## SQLite Schema

1. `property_enrichment`:
   - `property_key TEXT PRIMARY KEY` (`UPPER(TRIM(unparsed_address)) || '|' || UPPER(TRIM(postal_code))`)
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
