from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from reso_bench.app import compute_analytics_summary

BANNED_PHRASES: tuple[str, ...] = (
    "in today's market",
    "in today's fast-paced",
    "ever-changing",
    "ever-evolving",
    "navigate the complexities",
    "look no further",
    "rest assured",
    "seamless",
    "seamlessly",
    "elevate",
    "unlock",
    "unlocking",
    "delve",
    "dive in",
    "dive into",
    "deep dive",
    "game-changer",
    "game changer",
    "trusted partner",
    "it's worth noting",
    "at the end of the day",
    "the bottom line is",
    "here's the thing",
    "the truth is",
    "let's be honest",
    "peace of mind",
    "every step of the way",
    "stress-free",
    "hassle-free",
    "world-class",
    "cutting-edge",
    "state-of-the-art",
    "second to none",
    "a testament to",
    "rich tapestry",
)

_FACTUAL_NOT_WHITELIST: tuple[str, ...] = (
    "not counting",
    "not including",
    "not counted",
    "not included",
    "not yet",
    "not all",
    "not every",
    "not always",
    "not only",
)

_CONTRAST_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:is|are|was|were|it's|that's|this is)\b[^.?!;]{1,80},\s+not\s+[a-z]+", re.IGNORECASE),
    re.compile(r"\bit's\s+not\b[^.?!;]{1,60},\s+it's\b", re.IGNORECASE),
    re.compile(r"\bthis\s+isn't\b[^.?!;]{1,60}[;,]\s+it's\b", re.IGNORECASE),
    re.compile(r"\bisn't\s+just\b[^.?!;]{1,60}[;,]\s+it's\b", re.IGNORECASE),
    re.compile(r"\bnot\s+just\b[^.?!;]{1,60},\s+but\s+(?:also\s+)?", re.IGNORECASE),
    re.compile(r"\bnot\s+only\b[^.?!;]{1,60},\s+but\b", re.IGNORECASE),
    re.compile(r"\bmore\s+than\s+(?:just\s+)?(?:a|an)\s+[a-z]+", re.IGNORECASE),
    re.compile(r"^\s*[^.?!]{2,50},\s+not\s+[a-z]+\s*[.!?]?\s*$", re.IGNORECASE),
    re.compile(r"^\s*not\s+(?:a|an|the|just)\s+", re.IGNORECASE),
)
_MID_NOT_RE = re.compile(r",\s+(not\s+(?:[a-z]+\s+){0,3}[a-z]+)\s*,", re.IGNORECASE)


def _normalize_prose(text: str) -> str:
    s = text.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip()


def _resolve_json_pointer(doc: Any, pointer: str) -> tuple[bool, Any]:
    if not pointer.startswith("/"):
        return False, None
    cur = doc
    for raw_part in pointer.lstrip("/").split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False, None
    return True, cur


def _parse_shown_number(shown: str) -> tuple[str, float, bool, bool] | None:
    s = shown.strip()
    m = re.search(r"([+-])?\s*\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(%)?", s)
    if not m:
        return None
    sign = m.group(1) or ""
    num_str = m.group(2).replace(",", "")
    val = float(num_str)
    is_currency = "$" in s
    is_float = ("." in num_str) or bool(m.group(3))
    return sign, val, is_currency, is_float


def lint_plain_copy(prose: str) -> list[dict[str, str]]:
    violations: list[dict[str, str]] = []
    if "\u2014" in prose or "&mdash;" in prose.lower():
        violations.append({"code": "forbidden_dash", "message": "Em-dash found in report prose"})
    if " \u2013 " in prose:
        violations.append({"code": "forbidden_dash", "message": "Spaced en-dash found in report prose"})

    for lineno, line in enumerate(prose.splitlines(), start=1):
        stripped = line.lstrip()
        # Strip leading markdown bullet prefix before checking mid-line spaced hyphens.
        body = re.sub(r"^-\s+", "", stripped)
        if re.search(r"\s--?\s+[A-Za-z]", body):
            violations.append(
                {"code": "forbidden_dash", "message": f"Spaced prose hyphen on line {lineno}"}
            )

    low_all = prose.lower().replace("\u2019", "'")
    for phrase in BANNED_PHRASES:
        if phrase in low_all:
            violations.append({"code": "banned_phrase", "message": f"Banned phrase: {phrase}"})

    sentences = re.split(r"(?<=[.!?])\s+|\n+", prose)
    for sent in sentences:
        s = sent.strip().replace("\u2019", "'")
        if not s:
            continue
        for pat in _CONTRAST_PATTERNS:
            if pat.search(s):
                violations.append(
                    {"code": "forbidden_contrast", "message": f"Contrast template matched: {s[:80]}"}
                )
                break
        for m in _MID_NOT_RE.finditer(s):
            frag = m.group(1).lower()
            if not any(frag.startswith(w) for w in _FACTUAL_NOT_WHITELIST):
                violations.append(
                    {"code": "forbidden_contrast", "message": f"Mid-sentence contrast matched: {frag}"}
                )

    return violations


def generate_report(
    db_path: str, as_of: str, out_dir: Path, window_days: int = 90
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    as_of_d = date.fromisoformat(as_of)
    prev_as_of = (as_of_d - timedelta(days=window_days)).isoformat()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur_summary = compute_analytics_summary(conn, as_of_str=as_of, window_days=window_days)
        prev_summary = compute_analytics_summary(conn, as_of_str=prev_as_of, window_days=window_days)
    finally:
        conn.close()

    cur_med = cur_summary["metro"]["median_close_price"]
    prev_med = prev_summary["metro"]["median_close_price"]
    change_pct: float | None = None
    if cur_med is not None and prev_med is not None and prev_med > 0:
        change_pct = round(((cur_med - prev_med) / prev_med) * 100.0, 2)

    metrics = dict(cur_summary)
    metrics["metro"] = dict(cur_summary["metro"])
    metrics["metro"]["median_close_price_change_pct"] = change_pct

    closed_count = int(metrics["metro"]["closed_count"])
    win_start = (as_of_d - timedelta(days=window_days - 1)).isoformat()

    claims: list[dict[str, Any]] = []
    prose_lines: list[str] = [
        f"# Metro Market Summary ({win_start}\u2013{as_of})",
        "",
    ]

    c1_text = f"Closed sales totaled {closed_count} over the {window_days}-day window."
    prose_lines.append(c1_text)
    claims.append(
        {
            "id": 1,
            "text": c1_text,
            "values": [{"shown": str(closed_count), "metric_pointer": "/metro/closed_count"}],
        }
    )

    if cur_med is not None:
        med_str = f"${cur_med:,.0f}"
        c2_text = f"Metro median close price was {med_str}."
        prose_lines.append(c2_text)
        claims.append(
            {
                "id": 2,
                "text": c2_text,
                "values": [{"shown": med_str, "metric_pointer": "/metro/median_close_price"}],
            }
        )

    if change_pct is not None:
        sign_str = f"{change_pct:+.1f}%"
        c3_text = f"Median close price moved {sign_str} compared with the prior {window_days}-day window."
        prose_lines.append(c3_text)
        claims.append(
            {
                "id": 3,
                "text": c3_text,
                "values": [
                    {"shown": sign_str, "metric_pointer": "/metro/median_close_price_change_pct"}
                ],
            }
        )

    med_dom = metrics["metro"].get("median_dom")
    if med_dom is not None:
        dom_str = f"{med_dom:.1f}"
        c4_text = f"Median days on market stood at {dom_str} days."
        prose_lines.append(c4_text)
        claims.append(
            {
                "id": 4,
                "text": c4_text,
                "values": [{"shown": dom_str, "metric_pointer": "/metro/median_dom"}],
            }
        )

    report_md = "\n".join(prose_lines) + "\n"
    audit = {
        "schema_version": "audit/v1",
        "as_of": as_of,
        "paths": {
            "prose": "report.md",
            "metrics_path": "metrics.json",
        },
        "claims": claims,
    }

    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out_dir / "report.md").write_text(report_md, encoding="utf-8")
    (out_dir / "audit.json").write_text(
        json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {"out_dir": str(out_dir), "claims": len(claims)}


def verify_report(report_dir: Path) -> dict[str, Any]:
    violations: list[dict[str, str]] = []
    root = os.path.realpath(str(report_dir))
    audit_path = Path(root) / "audit.json"
    if not audit_path.is_file():
        return {"ok": False, "violations": [{"code": "missing_audit", "message": "audit.json not found"}]}

    try:
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {"ok": False, "violations": [{"code": "invalid_audit", "message": str(exc)}]}

    if audit.get("schema_version") != "audit/v1":
        violations.append({"code": "invalid_schema", "message": "Expected schema_version audit/v1"})

    paths_map = audit.get("paths") or {}
    if not isinstance(paths_map, dict):
        violations.append({"code": "invalid_audit", "message": "paths must be an object"})
        return {"ok": False, "violations": violations}

    resolved_paths: dict[str, Path] = {}
    for key, rel in paths_map.items():
        if not isinstance(rel, str) or not rel.strip():
            violations.append({"code": "path_escape", "message": f"Empty path for {key}"})
            continue
        if os.path.isabs(rel):
            violations.append({"code": "path_escape", "message": f"Absolute path forbidden for {key}: {rel}"})
            continue
        candidate = os.path.realpath(os.path.join(root, rel))
        if not candidate.startswith(root + os.sep):
            violations.append({"code": "path_escape", "message": f"Path escapes report dir for {key}: {rel}"})
            continue
        resolved_paths[key] = Path(candidate)

    if "prose" not in resolved_paths or not resolved_paths["prose"].is_file():
        violations.append({"code": "missing_prose", "message": "Verified prose file missing"})
    if "metrics_path" not in resolved_paths or not resolved_paths["metrics_path"].is_file():
        violations.append({"code": "missing_metrics", "message": "Verified metrics file missing"})

    if violations:
        return {"ok": False, "violations": violations}

    prose_raw = resolved_paths["prose"].read_text(encoding="utf-8")
    prose_norm = _normalize_prose(prose_raw)
    metrics = json.loads(resolved_paths["metrics_path"].read_text(encoding="utf-8"))

    for claim in audit.get("claims") or []:
        cid = claim.get("id")
        ctext = _normalize_prose(str(claim.get("text") or ""))
        if not ctext:
            violations.append({"code": "claim_not_found", "message": f"Claim {cid} has empty text"})
            continue

        pat = re.escape(ctext)
        if ctext[0].isdigit():
            pat = r"(?<![\d.])" + pat
        if ctext[-1].isdigit():
            pat = pat + r"(?![.,]?\d)"
        if not re.search(pat, prose_norm):
            violations.append(
                {"code": "claim_not_found", "message": f"Claim {cid} not found verbatim with numeric boundaries: {ctext}"}
            )

        for val_entry in claim.get("values") or []:
            shown = str(val_entry.get("shown") or "")
            ptr = str(val_entry.get("metric_pointer") or "")
            found, src_val = _resolve_json_pointer(metrics, ptr)
            if not found or not isinstance(src_val, (int, float)) or isinstance(src_val, bool):
                violations.append(
                    {"code": "value_mismatch", "message": f"Claim {cid}: pointer {ptr} not numeric"}
                )
                continue
            parsed = _parse_shown_number(shown)
            if parsed is None:
                violations.append(
                    {"code": "value_mismatch", "message": f"Claim {cid}: cannot parse shown {shown!r}"}
                )
                continue
            sign, mag, is_currency, is_float = parsed
            src_f = float(src_val)
            if sign == "+" and src_f < 0:
                violations.append(
                    {"code": "sign_mismatch", "message": f"Claim {cid}: shown {shown} is positive but {ptr}={src_f}"}
                )
            elif sign == "-" and src_f > 0:
                violations.append(
                    {"code": "sign_mismatch", "message": f"Claim {cid}: shown {shown} is negative but {ptr}={src_f}"}
                )

            tol = 1.0 if is_currency else (0.05 if is_float else 1e-6)
            if abs(mag - abs(src_f)) > tol:
                violations.append(
                    {"code": "value_mismatch", "message": f"Claim {cid}: shown {shown} != {ptr} ({src_f})"}
                )

    violations.extend(lint_plain_copy(prose_raw))
    return {"ok": len(violations) == 0, "violations": violations}
