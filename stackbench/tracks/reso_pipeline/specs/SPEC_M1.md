# Milestone 1: Dirty Change-Feed Ingestion and Hygiene (`ingest`)

## Objective
Build the `reso_bench` Python package and implement `python -m reso_bench ingest` to parse mixed CSV and NDJSON RESO Data Dictionary 2.0 change-feed drops into SQLite while handling real-world filesystem, type, timestamp, and malformed-row hazards cleanly.

## CLI Contract
```bash
python -m reso_bench ingest --raw-dir <dir> --db <sqlite_path>
```
- Exit `0` on success (including empty `--raw-dir` and runs containing quarantined malformed rows).
- Exit non-zero only on fatal CLI/argument errors (for example, `--raw-dir` does not exist or is not a directory).
- Print a single JSON object to stdout:
  ```json
  {
    "files_processed": 0,
    "files_skipped": 0,
    "rows_ingested": 0,
    "rows_errored": 0
  }
  ```

## Input Files and Hygiene
- Process `.csv` and `.ndjson` files directly inside `--raw-dir`.
- Skip any file whose basename starts with `.` (including macOS AppleDouble `._*.csv` sidecars and `.DS_Store`) or ends with `.tmp`. Count skipped entries in `files_skipped`.
- Extract `range_start` and `range_end` (`YYYY-MM-DD`) from filenames matching `YYYYMMDD_to_YYYYMMDD` (e.g. `drop_20250101_to_20250114.csv` -> `2025-01-01`, `2025-01-14`).

## Canonical 19 RESO DD 2.0 Fields
`ListingKey`, `ListingId`, `OriginalListingKey`, `UnparsedAddress`, `City`, `PostalCode`, `StandardStatus`, `PropertySubType`, `ListPrice`, `OriginalListPrice`, `ClosePrice`, `LivingArea`, `BedroomsTotal`, `BathroomsTotalInteger`, `ListingContractDate`, `OnMarketDate`, `CloseDate`, `StatusChangeTimestamp`, `ModificationTimestamp`.

## Normalization Rules
- `ListingKey`: store as trimmed string (`100452` and `"100452"` both become `"100452"`).
- `PostalCode`: preserve as string without stripping leading zeros (`"05012"` stays `"05012"`). Convert whole-number floats such as `50001.0` to `"50001"`.
- `StatusChangeTimestamp` and `ModificationTimestamp`: parse UTC (`Z`), explicit offsets (`-07:00`, `-08:00`), and naive `YYYY-MM-DD HH:MM:SS` (interpreted as UTC), normalizing all values to ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
- Missing optional columns (for example `OriginalListingKey` omitted from an early CSV) must be stored as `NULL` rather than raising an error.
- Empty strings for optional fields (`ListingId`, `ClosePrice`, `LivingArea`, `CloseDate`, etc.) must be stored as `NULL`.
- Malformed CSV rows (wrong column count or parse failure) and malformed NDJSON lines (invalid JSON or non-object JSON) must be dead-lettered into `ingest_errors` with exact basename `source_file`, 1-based `line_number`, and non-empty `reason`, while valid rows continue ingesting.

## SQLite Schema
Create and populate these tables in `--db`:

1. `raw_events`:
   - `source_file TEXT NOT NULL`
   - `line_number INTEGER NOT NULL`
   - `range_start TEXT NOT NULL`
   - `range_end TEXT NOT NULL`
   - `listing_key TEXT`
   - `listing_id TEXT`
   - `original_listing_key TEXT`
   - `unparsed_address TEXT`
   - `city TEXT`
   - `postal_code TEXT`
   - `standard_status TEXT`
   - `property_sub_type TEXT`
   - `list_price REAL`
   - `original_list_price REAL`
   - `close_price REAL`
   - `living_area REAL`
   - `bedrooms_total INTEGER`
   - `bathrooms_total_integer INTEGER`
   - `listing_contract_date TEXT`
   - `on_market_date TEXT`
   - `close_date TEXT`
   - `status_change_timestamp TEXT`
   - `modification_timestamp TEXT`
   - `PRIMARY KEY (source_file, line_number)`

2. `ingest_errors`:
   - `source_file TEXT NOT NULL`
   - `line_number INTEGER NOT NULL`
   - `reason TEXT NOT NULL`
   - `raw_line TEXT`
   - `PRIMARY KEY (source_file, line_number)`

3. `ingest_runs`:
   - `source_file TEXT PRIMARY KEY`
   - `range_start TEXT NOT NULL`
   - `range_end TEXT NOT NULL`
   - `pull_mtime TEXT NOT NULL` (file mtime as ISO-8601 UTC)
   - `freshness_ts TEXT NOT NULL` (`max(pull_mtime, range_end + "T23:59:59Z")` in ISO-8601 UTC)
   - `rows_ingested INTEGER NOT NULL`
   - `rows_errored INTEGER NOT NULL`

## Idempotency
Re-running `ingest` on the same `--raw-dir` and `--db` must be idempotent: row counts in `raw_events` and `ingest_errors` must not duplicate and quarantined errors must not crash repeat runs.
