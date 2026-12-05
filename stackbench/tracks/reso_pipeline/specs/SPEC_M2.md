# Milestone 2: Identity, Deduplication, and Point-in-Time Ledger (`build-ledger`, `snapshot`)

## Objective
Extend `reso_bench` with deterministic listing deduplication, duplicate-suspect detection, and an immutable point-in-time observation ledger that computes historical snapshots accurately with zero terminal-status hindsight.

## CLI Contracts
```bash
python -m reso_bench build-ledger --db <sqlite_path>
```
Prints JSON to stdout:
```json
{
  "listings_current": 0,
  "observation_rows": 0,
  "duplicate_suspects": 0
}
```

```bash
python -m reso_bench snapshot --db <sqlite_path> --as-of YYYY-MM-DD
```
Prints JSON to stdout:
```json
{
  "as_of": "YYYY-MM-DD",
  "metro": {"active": 0, "pending": 0, "closed": 0},
  "by_district": {
    "Riverton": {"active": 0, "pending": 0, "closed": 0}
  }
}
```

## Identity Key and Winner Selection
- Never key listings on `ListingId` (which is null on ~90% of rows in some districts).
- Compute `dedupe_key` as the pipe-joined normalized string:
  `UnparsedAddress | City | PostalCode | ListingContractDate | OnMarketDate | OriginalListingKey`
  (joined with `"|"`, no extra spaces around `"|"`).
- Normalization per field:
  - `None`, `""`, or `NaN` -> `""`
  - Whole-number float (e.g. `50001.0` or `"50001.0"`) -> `"50001"`
  - Otherwise `str(value).strip().upper()`
- Distinct `ListingContractDate` values for the same property produce distinct `dedupe_key` values (separate campaigns).
- When multiple raw rows share the same `dedupe_key`, pick the winning snapshot using ascending sort order where the **last** row wins:
  1. `modification_timestamp` (ISO-8601 UTC; null sorts lowest `""`)
  2. `status_change_timestamp` (ISO-8601 UTC; null sorts lowest `""`)
  3. Count of non-null core fields (`listing_id`, `original_listing_key`, `list_price`, `original_list_price`, `close_price`, `living_area`, `bedrooms_total`, `bathrooms_total_integer`, `close_date`)

## SQLite Tables

1. `listings_current`:
   - `dedupe_key TEXT PRIMARY KEY`
   - All 19 canonical normalized columns from `raw_events`
   - `has_price_cut INTEGER NOT NULL` (`1` if `list_price < original_list_price` or if any price drop occurred across `raw_events` for this `dedupe_key`, else `0`)

2. `observation_ledger`:
   - `dedupe_key TEXT NOT NULL`
   - `as_of_range_end TEXT NOT NULL` (from `raw_events.range_end`, never `pull_mtime`)
   - `city TEXT`
   - `postal_code TEXT`
   - `standard_status TEXT`
   - `list_price REAL`
   - `close_price REAL`
   - `modification_timestamp TEXT`
   - `PRIMARY KEY (dedupe_key, as_of_range_end)`
   - Built from `raw_events` processed in ascending `range_end` order. Within each `(dedupe_key, range_end)` group, choose the winner by the tie-breaker above and insert with first-write-wins (`INSERT OR IGNORE`) so prior `as_of_range_end` rows are immutable and never overwritten by later drops or `listings_current`.

3. `duplicate_suspects`:
   - `dedupe_key_a TEXT NOT NULL`
   - `dedupe_key_b TEXT NOT NULL` (with `dedupe_key_a < dedupe_key_b`)
   - `reason TEXT NOT NULL`
   - `PRIMARY KEY (dedupe_key_a, dedupe_key_b)`
   - Flag pairs of distinct `dedupe_key`s that share `postal_code` and `on_market_date` when either:
     - They share a non-null `listing_id`, OR
     - One normalized `unparsed_address` is a strict token-prefix of the other (for example `"1420 PINE RIDGE"` is a prefix of `"1420 PINE RIDGE RD"`, or `"745 BRADLEY AVE"` is a prefix of `"745 BRADLEY AVE UNIT 54"`).
   - Do **not** flag distinct numbered units at the same building (for example `"800 HARBOR BLVD UNIT 2A"` vs `"800 HARBOR BLVD UNIT 2B"`).

## Snapshot Semantics
- For `--as-of D`, read each `dedupe_key`'s latest row in `observation_ledger` where `as_of_range_end <= D` (carry-forward when untouched in later drops).
- Count `Active` -> `active`, `Pending` -> `pending`, `Closed` -> `closed`. Listings in `Expired`, `Withdrawn`, or `Coming Soon` are not counted in active/pending/closed.
- `by_district` includes all districts present in the dataset (at minimum the 5 metro districts: `Riverton`, `Oakdale`, `Pinecrest`, `Westbrook`, `Harborview`).
- Dates before the earliest `as_of_range_end` return `0` for all counts cleanly.
- Re-running `build-ledger` must be idempotent.
