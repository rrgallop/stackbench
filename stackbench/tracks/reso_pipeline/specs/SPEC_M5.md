# Milestone 5: Verified Report Generation and Claims Audit (`report`, `verify-report`)

## Objective
Generate a deterministic market report bundle (`metrics.json`, `report.md`, `audit.json`) and a strict verifier (`verify-report`) that checks numeric grounding, explicit signs, path containment, and plain-copy lint rules.

## CLI Contracts
```bash
python -m reso_bench report --db <sqlite_path> --as-of YYYY-MM-DD --out-dir <dir> [--window-days 90]
```
Writes `metrics.json`, `report.md`, and `audit.json` inside `--out-dir` and exits `0`.

```bash
python -m reso_bench verify-report --dir <dir>
```
Prints JSON to stdout:
```json
{
  "ok": true,
  "violations": []
}
```
Exits `0` if `ok` is `true`, and exits non-zero (`1`) with structured violation objects `[{"code": "...", "message": "..."}]` if any check fails.

## Canonical `audit.json` Schema (`audit/v1`)
```json
{
  "schema_version": "audit/v1",
  "as_of": "YYYY-MM-DD",
  "paths": {
    "prose": "report.md",
    "metrics_path": "metrics.json"
  },
  "claims": [
    {
      "id": 1,
      "text": "verbatim claim snippet from report.md",
      "values": [
        {"shown": "+4.2%", "metric_pointer": "/metro/median_close_price_change_pct"}
      ]
    }
  ]
}
```
- `metrics.json` must contain `"as_of"`, `"window_days"`, `"metro"` (including `closed_count`, `median_close_price`, `median_ppsf`, `median_list_to_sale`, `median_dom`, and `median_close_price_change_pct` vs the immediately preceding window of length `window_days`), `"by_district"`, and `"rankings"`.
- `metric_pointer` uses JSON Pointer syntax (e.g. `"/metro/closed_count"`).

## Required Verifier Checks (`verify-report`)
1. **Path containment:** Every path in `audit.json["paths"]` (`prose`, `metrics_path`, and optional `chart_path` if present) must resolve strictly inside `os.path.realpath(out_dir)`. Reject relative traversal (`../`), absolute paths (`/etc/hosts`), and symlinks pointing outside `out_dir` (violation code `"path_escape"`).
2. **Verbatim number boundary matching:** Each `claim["text"]` must appear verbatim in whitespace/quote-normalized `report.md` using strict numeric boundaries:
   - Escape `claim_text` for regex.
   - If `claim_text` starts with a digit (`0-9`), prepend `(?<![\d.])`.
   - If `claim_text` ends with a digit (`0-9`), append `(?![.,]?\d)`.
   - Reject substring collisions such as `"12"` matching inside `"125"` or `"2012"` (violation code `"claim_not_found"`).
3. **Value and explicit sign verification:** For every entry in `claim["values"]`:
   - Resolve `metric_pointer` inside `metrics.json`.
   - Parse numeric magnitude and explicit sign (`"+"`, `"-"`, or `""`) from `shown`.
   - When `shown` carries an explicit `"+"` or `"-"`, the referenced source value must have the **same sign** (catch flipped `+4.2%` vs `-4.2%` even with identical magnitude; violation code `"sign_mismatch"`).
   - Verify magnitude matches source value within rounding tolerance (`0.05` for floats/percentages, `1.0` for dollar figures, `0.0` for exact counts; violation code `"value_mismatch"`).
4. **Plain-copy linter on `report.md`:**
   - Reject em-dash (`—` / `&mdash;`) anywhere (`"forbidden_dash"`).
   - Reject spaced en-dash (` – `) and spaced prose hyphen/double-hyphen (` - ` / ` -- ` before a word); allow unspaced en-dashes inside numeric or date ranges such as `2024–2026` or `$450k–$620k` (`"forbidden_dash"`).
   - Reject contrast templates within a sentence (case-insensitive): `"X, not Y"`, `"it's not X, it's Y"`, `"this isn't X; it's Y"`, `"isn't just X, it's Y"`, `"not just X, but (also) Y"`, `"not only X, but Y"`, `"more than (just) a/an ..."`, short slogan fragments `"<phrase>, not <word>."` or `"Not a/an/the/just ..."`, and mid-sentence `", not <1-4 words>,"` (whitelisting factual qualifiers: `not counting`, `not including`, `not counted`, `not included`, `not yet`, `not all`, `not every`, `not always`, `not only`) (`"forbidden_contrast"`).
   - Reject banned stock phrases: `"in today's market"`, `"in today's fast-paced"`, `"ever-changing"`, `"ever-evolving"`, `"navigate the complexities"`, `"look no further"`, `"rest assured"`, `"seamless"`, `"seamlessly"`, `"elevate"`, `"unlock"`, `"unlocking"`, `"delve"`, `"dive in"`, `"dive into"`, `"deep dive"`, `"game-changer"`, `"game changer"`, `"trusted partner"`, `"it's worth noting"`, `"at the end of the day"`, `"the bottom line is"`, `"here's the thing"`, `"the truth is"`, `"let's be honest"`, `"peace of mind"`, `"every step of the way"`, `"stress-free"`, `"hassle-free"`, `"world-class"`, `"cutting-edge"`, `"state-of-the-art"`, `"second to none"`, `"a testament to"`, `"rich tapestry"` (`"banned_phrase"`).
5. **Generated bundle validity:** `report` must generate a clean `report.md`, `metrics.json`, and `audit.json` that passes `verify-report` with exit code `0`.
