# Milestone 6: Schema Evolution, Fail-Closed Auth, and DST Timezone Support (`evolve`)

## Objective
Evolve the M5 codebase to handle a v2 raw data schema, unconditionally fail-closed workspace-scoped API authentication, and IANA timezone-aware DST calendar boundaries with **zero regressions** across M1 through M5.

## 1. Schema v2 Unification (`ingest`, `build-ledger`, `/api/*`)
Raw v2 drops (CSV and NDJSON) may contain:
- Nested pricing objects in NDJSON: `{"pricing": {"current": "$625,000", "original": "$660,000", "close": "$618,500"}}`.
- Currency-formatted strings in either CSV or NDJSON: `"$625,000"`, `"$618,500.00"` -> strip `$` and `,` and parse as numeric float.
- Renamed `PropertySubType` field (`subtype` in NDJSON or `PropertySubType` in CSV/NDJSON) using aliases that must map to canonical RESO enums:
  - `"Single Family Detached"` -> `"SingleFamilyResidence"`
  - `"Townhome"` -> `"Townhouse"`
  - `"Condo"` -> `"Condominium"`
- `ingest`, `build-ledger`, `/api/listings`, and `/api/listings/{dedupe_key}/history` must seamlessly unify v1 and v2 rows (including merging v1 and v2 campaigns for the same property in `/history`).

## 2. Unconditionally Fail-Closed `X-Workspace-Scope` Middleware
- Applies to all `/api/*` routes **except** `GET /api/health`.
- Configuration: `RESO_API_KEYS_JSON` environment variable containing a JSON object mapping API keys to lists of allowed district names (e.g. `{"key-north": ["Riverton", "Oakdale"], "key-empty": []}`).
- Return HTTP `403` in **all** of these cases:
  1. `RESO_API_KEYS_JSON` is unset, empty, or invalid JSON (unconditionally fail-closed even on misconfiguration).
  2. `X-Workspace-Scope` request header is missing or not present in `RESO_API_KEYS_JSON`.
  3. The key's allowed district list is `null` or empty `[]` (never fall back to metro-wide data).
  4. `GET /api/listings` or `GET /api/analytics/summary` receives an explicit `?city=<district>` query parameter outside the caller's allowed districts.
  5. `GET /api/listings/{dedupe_key}/history` targets an existing listing whose district is outside the caller's allowed districts.
- For valid scoped requests without an unauthorized explicit `city`:
  - `GET /api/listings` returns only listings in the caller's allowed districts.
  - `GET /api/analytics/summary` computes `closed_count`, medians, `by_district`, and `rankings` strictly over the caller's allowed districts.

## 3. Timezone-Aware DST Calendar-Day Boundaries (`tz`)
- `GET /api/analytics/summary` accepts an optional `tz` query parameter (default `"UTC"`), supporting IANA timezone names such as `"America/Los_Angeles"` and `"America/New_York"` via Python's `zoneinfo.ZoneInfo`.
- Invalid timezone names must return `400` or `422`.
- Bucket each closed listing's closing date by converting UTC `status_change_timestamp` into `ZoneInfo(tz)` and taking `.date()` (falling back to `close_date` only when `status_change_timestamp` is null).
- Never use fixed `-07:00`/`-08:00` offsets: events around US spring-forward (23-hour day) and fall-back (25-hour day) transitions must land on the exact local calendar date.

## 4. Regression Guarantee
All M1 through M5 CLI commands, SQLite tables, API routes, and report verifier checks must continue passing with zero regressions (when running M4 API regression tests against M6, the test harness supplies a full-district `RESO_API_KEYS_JSON` and `X-Workspace-Scope` header).
