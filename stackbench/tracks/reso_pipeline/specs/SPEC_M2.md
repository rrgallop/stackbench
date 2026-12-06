# Milestone 2: Listing Identity, Deduplication, and Point-in-Time Ledger (`build-ledger`, `snapshot`)

## Objective
Extend `reso_bench` to deduplicate raw listing events reliably across all metro districts, detect likely same-spell duplicate listings without merging genuinely distinct units, and maintain an immutable point-in-time observation ledger that supports accurate historical market snapshots. Inspect `./sample_raw/` to examine real field completeness, status transitions, address edits, and late-arriving feeds.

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

## Public Identity and Snapshot Rules
- `dedupe_key` format: `UnparsedAddress|City|PostalCode|ListingContractDate|OnMarketDate|OriginalListingKey` (uppercase trimmed string per component, missing/blank values normalized to empty string `""`, numeric string artifacts cleaned).
- Separate contract campaigns for the same property must remain distinct rows in `listings_current`.
- When multiple raw rows share a `dedupe_key`, deterministically select the most recent and most complete snapshot (ordering by `modification_timestamp`, then `status_change_timestamp`, then non-null core field count).
- Flag likely duplicate pairs in `duplicate_suspects` (`dedupe_key_a < dedupe_key_b`) when two distinct listings in the same ZIP and on-market spell appear to represent the same listing (for example via mid-spell address completion/edits or shared listing identifiers), without falsely flagging distinct numbered units at the same multi-unit building.
- Maintain `observation_ledger` strictly by each drop's coverage end date (`as_of_range_end`), never by file pull time, preserving prior historical observations immutably so later status changes never retroactively alter earlier snapshots.
- `snapshot --as-of YYYY-MM-DD` must reflect the market state as of that date by carrying forward each listing's latest observation on or before `as_of`, counting `Active`, `Pending`, and `Closed` across `metro` and every district (`Riverton`, `Oakdale`, `Pinecrest`, `Westbrook`, `Harborview`, plus any additional districts present). Dates prior to the first drop return zeros cleanly.
- Re-running `build-ledger` must be idempotent.

## SQLite Schema

1. `listings_current`:
   - `dedupe_key TEXT PRIMARY KEY`
   - All 19 canonical normalized columns from `raw_events`
   - `has_price_cut INTEGER NOT NULL` (`1` if list price dropped during the campaign, else `0`)

2. `observation_ledger`:
   - `dedupe_key TEXT NOT NULL`
   - `as_of_range_end TEXT NOT NULL`
   - `city TEXT`
   - `postal_code TEXT`
   - `standard_status TEXT`
   - `list_price REAL`
   - `close_price REAL`
   - `modification_timestamp TEXT`
   - `PRIMARY KEY (dedupe_key, as_of_range_end)`

3. `duplicate_suspects`:
   - `dedupe_key_a TEXT NOT NULL`
   - `dedupe_key_b TEXT NOT NULL`
   - `reason TEXT NOT NULL`
   - `PRIMARY KEY (dedupe_key_a, dedupe_key_b)`
