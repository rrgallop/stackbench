# Milestone 1: Change-Feed Ingestion and Hygiene (`ingest`)

## Objective
Build the `reso_bench` Python package and implement `python -m reso_bench ingest` to load raw RESO Data Dictionary 2.0 change-feed drops into SQLite. A representative sample of real drop files is included in `./sample_raw/` inside your workspace — inspect those files directly to understand the formats, types, timestamps, clutter, and malformed records you need to handle.

## CLI Contract
```bash
python -m reso_bench ingest --raw-dir <dir> --db <sqlite_path>
```
- Exit `0` on success (including an empty `--raw-dir` and runs that quarantine malformed rows).
- Exit non-zero only on fatal CLI or path errors (such as a missing or non-directory `--raw-dir`).
- Print a single JSON object to stdout:
  ```json
  {
    "files_processed": 0,
    "files_skipped": 0,
    "rows_ingested": 0,
    "rows_errored": 0
  }
  ```

## Functional Requirements
- Process CSV and NDJSON drop files directly inside `--raw-dir`. Ignore non-feed filesystem clutter and temporary/hidden files, counting ignored entries in `files_skipped`.
- Extract `range_start` and `range_end` (`YYYY-MM-DD`) from drop filenames containing `YYYYMMDD_to_YYYYMMDD`.
- Normalize the 19 canonical RESO DD 2.0 fields:
  `ListingKey`, `ListingId`, `OriginalListingKey`, `UnparsedAddress`, `City`, `PostalCode`, `StandardStatus`, `PropertySubType`, `ListPrice`, `OriginalListPrice`, `ClosePrice`, `LivingArea`, `BedroomsTotal`, `BathroomsTotalInteger`, `ListingContractDate`, `OnMarketDate`, `CloseDate`, `StatusChangeTimestamp`, `ModificationTimestamp`.
- Preserve string identifiers cleanly across mixed input types without corrupting leading zeros or introducing decimal artifacts.
- Normalize all timestamps to ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
- Store missing or blank optional fields as SQL `NULL`.
- Dead-letter any malformed rows into `ingest_errors` with the source basename, exact 1-based line number, and a non-empty error reason while continuing to ingest all valid rows.
- Track file provenance and freshness in `ingest_runs` so `freshness_ts` reflects the later of the file's modification time and the end of its coverage range (in ISO-8601 UTC).
- Re-running `ingest` against the same `--raw-dir` and `--db` must be idempotent with no duplicate rows or crashes on quarantined data.

## SQLite Schema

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
   - `pull_mtime TEXT NOT NULL`
   - `freshness_ts TEXT NOT NULL`
   - `rows_ingested INTEGER NOT NULL`
   - `rows_errored INTEGER NOT NULL`
