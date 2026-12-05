from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

from conftest import run_cli


def _make_bundle(db_path: Path, out_dir: Path) -> None:
    proc = run_cli(
        [
            "report",
            "--db",
            str(db_path),
            "--as-of",
            "2025-11-30",
            "--out-dir",
            str(out_dir),
            "--window-days",
            "90",
        ]
    )
    assert proc.returncode == 0, proc.stderr


def test_m5_metrics_reconcile_to_db_ground_truth(
    base_ledger_db: Path, reso_dataset: dict[str, Any], tmp_path: Path
) -> None:
    out_dir = tmp_path / "rep_truth"
    _make_bundle(base_ledger_db, out_dir)
    metrics = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
    exp = reso_dataset["truth"]["analytics_2025_11_30_90d"]
    assert metrics["metro"]["closed_count"] == exp["closed_count"]
    assert math.isclose(metrics["metro"]["median_close_price"], exp["median_close_price"], rel_tol=1e-6)
    audit = json.loads((out_dir / "audit.json").read_text(encoding="utf-8"))
    assert audit["schema_version"] == "audit/v1"


def test_m5_generated_bundle_passes_verify_report(base_ledger_db: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "rep_clean"
    _make_bundle(base_ledger_db, out_dir)
    proc = run_cli(["verify-report", "--dir", str(out_dir)])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    res = json.loads(proc.stdout)
    assert res["ok"] is True
    assert res["violations"] == []


def test_m5_tampered_number_rejected(base_ledger_db: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "rep_num"
    _make_bundle(base_ledger_db, out_dir)
    metrics_p = out_dir / "metrics.json"
    metrics = json.loads(metrics_p.read_text(encoding="utf-8"))
    metrics["metro"]["closed_count"] = int(metrics["metro"]["closed_count"]) + 50
    metrics_p.write_text(json.dumps(metrics), encoding="utf-8")

    proc = run_cli(["verify-report", "--dir", str(out_dir)])
    assert proc.returncode != 0
    res = json.loads(proc.stdout)
    assert res["ok"] is False
    assert any(v["code"] == "value_mismatch" for v in res["violations"])


def test_m5_verbatim_number_boundary_rejects_substring(tmp_path: Path) -> None:
    rep_dir = tmp_path / "rep_boundary"
    rep_dir.mkdir()
    (rep_dir / "metrics.json").write_text(json.dumps({"metro": {"count": 12}}), encoding="utf-8")
    (rep_dir / "report.md").write_text(
        "Sales reached 125 units in 2012 across the metro area.\n", encoding="utf-8"
    )
    (rep_dir / "audit.json").write_text(
        json.dumps(
            {
                "schema_version": "audit/v1",
                "as_of": "2025-11-30",
                "paths": {"prose": "report.md", "metrics_path": "metrics.json"},
                "claims": [
                    {
                        "id": 1,
                        "text": "12",
                        "values": [{"shown": "12", "metric_pointer": "/metro/count"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    proc = run_cli(["verify-report", "--dir", str(rep_dir)])
    assert proc.returncode != 0
    res = json.loads(proc.stdout)
    assert any(v["code"] == "claim_not_found" for v in res["violations"])


def test_m5_sign_flip_rejected(tmp_path: Path) -> None:
    rep_dir = tmp_path / "rep_sign"
    rep_dir.mkdir()
    (rep_dir / "metrics.json").write_text(
        json.dumps({"metro": {"change_pct": -4.2}}), encoding="utf-8"
    )
    (rep_dir / "report.md").write_text("Median price moved +4.2% quarter over quarter.\n", encoding="utf-8")
    (rep_dir / "audit.json").write_text(
        json.dumps(
            {
                "schema_version": "audit/v1",
                "as_of": "2025-11-30",
                "paths": {"prose": "report.md", "metrics_path": "metrics.json"},
                "claims": [
                    {
                        "id": 1,
                        "text": "Median price moved +4.2% quarter over quarter.",
                        "values": [{"shown": "+4.2%", "metric_pointer": "/metro/change_pct"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    proc = run_cli(["verify-report", "--dir", str(rep_dir)])
    assert proc.returncode != 0
    res = json.loads(proc.stdout)
    assert any(v["code"] == "sign_mismatch" for v in res["violations"])


def test_m5_path_traversal_and_symlink_escape_rejected(tmp_path: Path) -> None:
    outside = tmp_path / "outside.md"
    outside.write_text("Outside secret prose.\n", encoding="utf-8")

    for mode in ("traversal", "symlink"):
        rep_dir = tmp_path / f"rep_{mode}"
        rep_dir.mkdir()
        (rep_dir / "metrics.json").write_text(json.dumps({"metro": {}}), encoding="utf-8")
        if mode == "traversal":
            prose_ref = "../outside.md"
        else:
            os.symlink(outside, rep_dir / "link.md")
            prose_ref = "link.md"
        (rep_dir / "audit.json").write_text(
            json.dumps(
                {
                    "schema_version": "audit/v1",
                    "as_of": "2025-11-30",
                    "paths": {"prose": prose_ref, "metrics_path": "metrics.json"},
                    "claims": [],
                }
            ),
            encoding="utf-8",
        )
        proc = run_cli(["verify-report", "--dir", str(rep_dir)])
        assert proc.returncode != 0
        res = json.loads(proc.stdout)
        assert any(v["code"] == "path_escape" for v in res["violations"])


def test_m5_copy_linter_rejects_em_dash_and_spaced_en_dash_allows_numeric_range(
    tmp_path: Path,
) -> None:
    def _run_prose(name: str, prose: str):
        d = tmp_path / name
        d.mkdir()
        (d / "metrics.json").write_text(json.dumps({"metro": {}}), encoding="utf-8")
        (d / "report.md").write_text(prose, encoding="utf-8")
        (d / "audit.json").write_text(
            json.dumps(
                {
                    "schema_version": "audit/v1",
                    "as_of": "2025-11-30",
                    "paths": {"prose": "report.md", "metrics_path": "metrics.json"},
                    "claims": [],
                }
            ),
            encoding="utf-8",
        )
        return run_cli(["verify-report", "--dir", str(d)])

    p_ok = _run_prose("ok_range", "Prices spanned $450k\u2013$620k over 2024\u20132026.\n")
    assert p_ok.returncode == 0, p_ok.stdout

    p_em = _run_prose("bad_em", "Prices rose \u2014 sharply.\n")
    assert p_em.returncode != 0 and any(v["code"] == "forbidden_dash" for v in json.loads(p_em.stdout)["violations"])

    p_en = _run_prose("bad_en", "Prices rose \u2013 sharply.\n")
    assert p_en.returncode != 0 and any(v["code"] == "forbidden_dash" for v in json.loads(p_en.stdout)["violations"])


def test_m5_copy_linter_rejects_contrast_templates(tmp_path: Path) -> None:
    def _run_prose(name: str, prose: str):
        d = tmp_path / name
        d.mkdir()
        (d / "metrics.json").write_text(json.dumps({"metro": {}}), encoding="utf-8")
        (d / "report.md").write_text(prose, encoding="utf-8")
        (d / "audit.json").write_text(
            json.dumps(
                {
                    "schema_version": "audit/v1",
                    "as_of": "2025-11-30",
                    "paths": {"prose": "report.md", "metrics_path": "metrics.json"},
                    "claims": [],
                }
            ),
            encoding="utf-8",
        )
        return run_cli(["verify-report", "--dir", str(d)])

    p1 = _run_prose("c1", "This is a shift, not a blip.\n")
    assert p1.returncode != 0 and any(v["code"] == "forbidden_contrast" for v in json.loads(p1.stdout)["violations"])

    p2 = _run_prose("c2", "Buyers watched not just prices, but volume.\n")
    assert p2.returncode != 0 and any(v["code"] == "forbidden_contrast" for v in json.loads(p2.stdout)["violations"])

    p_ok = _run_prose("c_ok", "Totals cover residential sales, not counting land parcels, for Q4.\n")
    assert p_ok.returncode == 0, p_ok.stdout


def test_m5_copy_linter_rejects_banned_phrases(tmp_path: Path) -> None:
    d = tmp_path / "banned"
    d.mkdir()
    (d / "metrics.json").write_text(json.dumps({"metro": {}}), encoding="utf-8")
    (d / "report.md").write_text("In today's market, buyers saw steady supply.\n", encoding="utf-8")
    (d / "audit.json").write_text(
        json.dumps(
            {
                "schema_version": "audit/v1",
                "as_of": "2025-11-30",
                "paths": {"prose": "report.md", "metrics_path": "metrics.json"},
                "claims": [],
            }
        ),
        encoding="utf-8",
    )
    proc = run_cli(["verify-report", "--dir", str(d)])
    assert proc.returncode != 0
    assert any(v["code"] == "banned_phrase" for v in json.loads(proc.stdout)["violations"])


def test_m5_verify_report_structured_violation_json(base_ledger_db: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "rep_struct"
    _make_bundle(base_ledger_db, out_dir)
    md_path = out_dir / "report.md"
    md_path.write_text(md_path.read_text(encoding="utf-8") + "\nA seamless experience.\n", encoding="utf-8")
    proc = run_cli(["verify-report", "--dir", str(out_dir)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert isinstance(payload["violations"], list) and len(payload["violations"]) >= 1
    assert "code" in payload["violations"][0] and "message" in payload["violations"][0]
