from __future__ import annotations

import json

import pytest

from stackbench.tracks.vision.cases import (
    VISION_CASE_SPECS,
    grade_architecture_topology_trace,
    grade_chart_axis_legend_trap,
    grade_dashboard_kpi_grid,
    grade_degraded_invoice_ocr,
    grade_two_screenshot_diff,
    grade_ui_form_error_state,
)
from stackbench.tracks.vision.renderer import PILLOW_AVAILABLE


@pytest.mark.skipif(not PILLOW_AVAILABLE, reason="Pillow not installed")
def test_vision_png_renderers_produce_deterministic_valid_pngs() -> None:
    for spec in VISION_CASE_SPECS:
        imgs_a = spec.render_fn()
        imgs_b = spec.render_fn()
        assert len(imgs_a) >= 1
        assert imgs_a == imgs_b
        for raw in imgs_a:
            assert raw.startswith(b"\x89PNG\r\n\x1a\n")


def test_vision_graders_good_and_bad() -> None:
    assert grade_chart_axis_legend_trap(
        json.dumps({"q3_throughput_kreqs": 86, "q3_latency_ms": 6})
    )[0] is True
    assert grade_chart_axis_legend_trap(
        json.dumps({"q3_throughput_kreqs": 6, "q3_latency_ms": 86})
    )[0] is False

    good_dash = json.dumps(
        {
            "services": {
                "ingest-api": {"status": "HEALTHY", "p99_ms": 42, "error_rate_pct": 0.1, "workers": 16},
                "search-router": {"status": "DEGRADED", "p99_ms": 185, "error_rate_pct": 1.8, "workers": 12},
                "alert-relay": {"status": "DOWN", "p99_ms": 990, "error_rate_pct": 14.5, "workers": 0},
            }
        }
    )
    assert grade_dashboard_kpi_grid(good_dash)[0] is True
    assert grade_dashboard_kpi_grid(json.dumps({"services": {}}))[0] is False

    assert grade_degraded_invoice_ocr(
        json.dumps({"invoice_number": "INV-9042", "subtotal": 1850.0, "tax": 148.0, "total": 1998.0})
    )[0] is True
    assert grade_degraded_invoice_ocr(
        json.dumps({"invoice_number": "INV-9042", "subtotal": 1850.0, "tax": 148.0, "total": 2000.0})
    )[0] is False

    assert grade_ui_form_error_state(
        json.dumps(
            {
                "active_tab": "Security",
                "submit_disabled": True,
                "error_message": "Password must be at least 12 characters",
            }
        )
    )[0] is True
    assert grade_ui_form_error_state(
        json.dumps({"active_tab": "General", "submit_disabled": False, "error_message": ""})
    )[0] is False

    assert grade_two_screenshot_diff(
        json.dumps(
            {
                "workers_before": 12,
                "workers_after": 16,
                "autoscale_before": "OFF",
                "autoscale_after": "ON",
                "queue_before": 42,
                "queue_after": 19,
            }
        )
    )[0] is True
    assert grade_two_screenshot_diff(json.dumps({"workers_before": 12, "workers_after": 12}))[0] is False

    assert grade_architecture_topology_trace(
        json.dumps(
            {
                "ports": {"Gateway": 443, "Auth": 8443, "Ledger": 9090, "Postgres": 5432},
                "degraded_from": "Auth",
                "degraded_to": "Ledger",
            }
        )
    )[0] is True
    assert grade_architecture_topology_trace(
        json.dumps(
            {
                "ports": {"Gateway": 443, "Auth": 8443, "Ledger": 9090, "Postgres": 5432},
                "degraded_from": "Gateway",
                "degraded_to": "Auth",
            }
        )
    )[0] is False
