# Milestone 6: Maintenance Tickets — Schema v2, Workspace Scoping, and DST Boundaries (`evolve`)

## Objective
Resolve three production maintenance tickets against the existing M5 codebase while preserving zero regressions across Milestones 1 through 5. Sample v2 vendor drops are available in `./sample_raw_v2/` inside your workspace for inspection.

## Ticket 1: Vendor Schema v2 Unification
A regional data vendor has started delivering v2 CSV and NDJSON drops alongside existing v1 drops (see `./sample_raw_v2/`).
- V2 feeds introduce nested pricing structures, currency-formatted price strings, and vendor-specific subtype labels (`Single Family Detached`, `Townhome`, `Condo`) instead of canonical RESO `PropertySubType` values (`SingleFamilyResidence`, `Townhouse`, `Condominium`).
- Unify v2 ingestion with v1 across `ingest`, `build-ledger`, `/api/listings` filters, and `/api/listings/{dedupe_key}/history` so v1 and v2 campaigns for the same property merge cleanly into one continuous history.

## Ticket 2: Fail-Closed Workspace Access Control
Multi-tenant API callers now authenticate with an `X-Workspace-Scope` header validated against the `RESO_API_KEYS_JSON` environment variable (a JSON object mapping API keys to lists of allowed district names).
- Enforce workspace scoping on all `/api/*` endpoints except `GET /api/health`.
- Security policy is strictly fail-closed: any missing, unknown, empty, or misconfigured key/scope configuration must return HTTP `403` and must never fall back to exposing metro-wide data.
- An empty, null, or malformed district list for a single key in `RESO_API_KEYS_JSON` must deny only that key (HTTP `403`) without invalidating other valid keys in the same mapping, while an unset, non-object, or unparseable `RESO_API_KEYS_JSON` must fail closed globally with HTTP `403`.
- Scoped callers must only see data for their permitted districts across `/api/listings` and `/api/analytics/summary`, and any explicit request targeting a district or listing outside the caller's allowed scope must return HTTP `403`.

## Ticket 3: Pacific/Eastern DST Calendar-Day Discrepancy on `/api/analytics/summary`
Users report that late-evening local closings around US spring-forward and fall-back daylight saving transitions (for example, late-night Nov 2 Pacific closings) are landing on the wrong calendar day in `/api/analytics/summary`.
- Add an optional `tz` query parameter to `GET /api/analytics/summary` (default `"UTC"`, returning `400` or `422` for invalid IANA timezone names).
- Assign each closed listing to its exact local calendar date in the requested IANA timezone using `status_change_timestamp` (falling back to `close_date` only when `status_change_timestamp` is null) so 23-hour spring-forward days and 25-hour fall-back days bucket accurately.

## Regression Guarantee
All Milestone 1 through 5 CLI commands, SQLite tables, API routes, and report verifier checks must continue passing without regressions (M4 regression checks supply a full-district `RESO_API_KEYS_JSON` and `X-Workspace-Scope` header).
