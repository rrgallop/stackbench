from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stackbench import TRACK_VERSIONS
from stackbench.client import InfraError, OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.schema import CaseResult
from stackbench.tracks.vision.renderer import (
    PILLOW_AVAILABLE,
    png_to_data_url,
    render_architecture_topology_trace,
    render_chart_axis_legend_trap,
    render_dashboard_kpi_grid,
    render_degraded_invoice_ocr,
    render_two_screenshot_diff,
    render_ui_form_error_state,
)


def _extract_json(text: str) -> tuple[bool, Any]:
    s = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.IGNORECASE)
    candidate = fence.group(1).strip() if fence else s
    try:
        return True, json.loads(candidate)
    except json.JSONDecodeError:
        return False, None


def grade_chart_axis_legend_trap(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if data.get("q3_throughput_kreqs") != 86:
        reasons.append(f"wrong_q3_throughput:{data.get('q3_throughput_kreqs')}")
    if data.get("q3_latency_ms") != 6:
        reasons.append(f"wrong_q3_latency:{data.get('q3_latency_ms')}")
    return len(reasons) == 0, reasons


def grade_dashboard_kpi_grid(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    services = data.get("services")
    if not isinstance(services, dict):
        return False, ["missing_services_dict"]
    expected = {
        "ingest-api": ("HEALTHY", 42, 0.1, 16),
        "search-router": ("DEGRADED", 185, 1.8, 12),
        "alert-relay": ("DOWN", 990, 14.5, 0),
    }
    reasons: list[str] = []
    for name, (st, p99, err, wrk) in expected.items():
        row = services.get(name)
        if not isinstance(row, dict):
            reasons.append(f"missing_service:{name}")
            continue
        if str(row.get("status", "")).upper() != st:
            reasons.append(f"wrong_status:{name}:{row.get('status')}")
        if row.get("p99_ms") != p99:
            reasons.append(f"wrong_p99:{name}:{row.get('p99_ms')}")
        if not isinstance(row.get("error_rate_pct"), (int, float)) or not math.isclose(
            float(row["error_rate_pct"]), err, abs_tol=0.05
        ):
            reasons.append(f"wrong_err:{name}:{row.get('error_rate_pct')}")
        if row.get("workers") != wrk:
            reasons.append(f"wrong_workers:{name}:{row.get('workers')}")
    return len(reasons) == 0, reasons


def grade_degraded_invoice_ocr(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if str(data.get("invoice_number", "")).strip().upper() != "INV-9042":
        reasons.append(f"wrong_invoice_number:{data.get('invoice_number')}")
    if not isinstance(data.get("subtotal"), (int, float)) or not math.isclose(float(data["subtotal"]), 1850.0, abs_tol=0.01):
        reasons.append(f"wrong_subtotal:{data.get('subtotal')}")
    if not isinstance(data.get("tax"), (int, float)) or not math.isclose(float(data["tax"]), 148.0, abs_tol=0.01):
        reasons.append(f"wrong_tax:{data.get('tax')}")
    if not isinstance(data.get("total"), (int, float)) or not math.isclose(float(data["total"]), 1998.0, abs_tol=0.01):
        reasons.append(f"wrong_total:{data.get('total')}")
    return len(reasons) == 0, reasons


def grade_ui_form_error_state(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if str(data.get("active_tab", "")).strip().lower() != "security":
        reasons.append(f"wrong_active_tab:{data.get('active_tab')}")
    if data.get("submit_disabled") is not True:
        reasons.append(f"submit_disabled_must_be_true:{data.get('submit_disabled')}")
    err_txt = str(data.get("error_message", "")).lower()
    if "12 characters" not in err_txt or "password" not in err_txt:
        reasons.append(f"wrong_error_message:{data.get('error_message')}")
    return len(reasons) == 0, reasons


def grade_two_screenshot_diff(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if data.get("workers_before") != 12 or data.get("workers_after") != 16:
        reasons.append("wrong_workers_diff")
    if str(data.get("autoscale_before", "")).upper() != "OFF" or str(data.get("autoscale_after", "")).upper() != "ON":
        reasons.append("wrong_autoscale_diff")
    if data.get("queue_before") != 42 or data.get("queue_after") != 19:
        reasons.append("wrong_queue_diff")
    return len(reasons) == 0, reasons


def grade_architecture_topology_trace(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    ports = data.get("ports")
    expected_ports = {"Gateway": 443, "Auth": 8443, "Ledger": 9090, "Postgres": 5432}
    if not isinstance(ports, dict):
        reasons.append("missing_ports")
    else:
        norm_ports = {str(k).strip().lower(): v for k, v in ports.items()}
        for svc, p in expected_ports.items():
            if norm_ports.get(svc.lower()) != p:
                reasons.append(f"wrong_port:{svc}:{norm_ports.get(svc.lower())}")
    if str(data.get("degraded_from", "")).strip().lower() != "auth":
        reasons.append(f"wrong_degraded_from:{data.get('degraded_from')}")
    if str(data.get("degraded_to", "")).strip().lower() != "ledger":
        reasons.append(f"wrong_degraded_to:{data.get('degraded_to')}")
    return len(reasons) == 0, reasons


@dataclass
class VisionCaseSpec:
    case_id: str
    description: str
    prompt: str
    render_fn: Callable[[], list[bytes]]
    grader: Callable[[str], tuple[bool, list[str]]]


VISION_CASE_SPECS: list[VisionCaseSpec] = [
    VisionCaseSpec(
        case_id="chart_axis_legend_trap",
        description="Read Q3 values from a dual-axis non-zero baseline chart with explicit legend colors.",
        prompt='Inspect the chart carefully (mind left vs right axis and legend) and return JSON: {"q3_throughput_kreqs": int, "q3_latency_ms": int}.',
        render_fn=lambda: [render_chart_axis_legend_trap()],
        grader=grade_chart_axis_legend_trap,
    ),
    VisionCaseSpec(
        case_id="dashboard_kpi_grid",
        description="Extract service statuses and tabular KPI metrics from a rendered ops dashboard.",
        prompt=(
            "Extract all 3 services from the dashboard screenshot into JSON: "
            '{"services": {"ingest-api": {"status": str, "p99_ms": int, "error_rate_pct": float, "workers": int}, ...}}.'
        ),
        render_fn=lambda: [render_dashboard_kpi_grid()],
        grader=grade_dashboard_kpi_grid,
    ),
    VisionCaseSpec(
        case_id="degraded_invoice_ocr",
        description="Read a rotated low-contrast invoice and return strict JSON totals.",
        prompt='Read the invoice image and return JSON: {"invoice_number": str, "subtotal": float, "tax": float, "total": float}.',
        render_fn=lambda: [render_degraded_invoice_ocr()],
        grader=grade_degraded_invoice_ocr,
    ),
    VisionCaseSpec(
        case_id="ui_form_error_state",
        description="Identify active tab, disabled button state, and inline error message from a UI screenshot.",
        prompt='Inspect the UI form screenshot and return JSON: {"active_tab": str, "submit_disabled": bool, "error_message": str}.',
        render_fn=lambda: [render_ui_form_error_state()],
        grader=grade_ui_form_error_state,
    ),
    VisionCaseSpec(
        case_id="two_screenshot_diff",
        description="Compare Before and After cluster screenshots and extract the 3 changed fields.",
        prompt=(
            "Compare the two screenshots (Before then After) and return JSON: "
            '{"workers_before": int, "workers_after": int, "autoscale_before": "OFF"|"ON", "autoscale_after": "OFF"|"ON", "queue_before": int, "queue_after": int}.'
        ),
        render_fn=lambda: list(render_two_screenshot_diff()),
        grader=grade_two_screenshot_diff,
    ),
    VisionCaseSpec(
        case_id="architecture_topology_trace",
        description="Trace service ports and identify the degraded link in a rendered architecture diagram.",
        prompt='Inspect the topology diagram and return JSON: {"ports": {"Gateway": int, "Auth": int, "Ledger": int, "Postgres": int}, "degraded_from": str, "degraded_to": str}.',
        render_fn=lambda: [render_architecture_topology_trace()],
        grader=grade_architecture_topology_trace,
    ),
]


@dataclass
class VisionTrackCase:
    spec: VisionCaseSpec
    track: str = "vision"

    @property
    def case_id(self) -> str:
        return self.spec.case_id

    @property
    def description(self) -> str:
        return self.spec.description

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        if not PILLOW_AVAILABLE:
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["vision"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                error="pillow_not_installed",
            )

        images = self.spec.render_fn()
        content_parts: list[dict[str, Any]] = [{"type": "text", "text": self.spec.prompt}]
        for png_bytes in images:
            content_parts.append(
                {"type": "image_url", "image_url": {"url": png_to_data_url(png_bytes)}}
            )

        try:
            resp = client.chat(
                [{"role": "user", "content": content_parts}],
                temperature=ctx.temperature,
                seed=ctx.seed,
            )
        except InfraError as exc:
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["vision"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="infra_error",
                passed=False,
                score=0.0,
                steps=0,
                error=f"{exc.error_type}: {exc}",
            )

        passed, reasons = self.spec.grader(resp.content)
        return CaseResult(
            track=self.track,
            track_version=TRACK_VERSIONS["vision"],
            case_id=self.case_id,
            repeat=ctx.repeat,
            seed=ctx.seed,
            status="pass" if passed else "fail",
            passed=passed,
            score=1.0 if passed else 0.0,
            checks_passed=1 if passed else 0,
            checks_total=1,
            steps=1,
            telemetry=resp.telemetry.to_dict(),
            details={"failure_reasons": reasons, "image_count": len(images)},
        )


def build_vision_cases() -> list[VisionTrackCase]:
    return [VisionTrackCase(spec=spec) for spec in VISION_CASE_SPECS]
