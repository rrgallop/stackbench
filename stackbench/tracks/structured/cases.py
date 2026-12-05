from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stackbench import TRACK_VERSIONS
from stackbench.client import InfraError, OpenAICompatClient
from stackbench.copy_lint import lint_plain_copy
from stackbench.packs import RunContext
from stackbench.schema import CaseResult


def _extract_json(text: str, *, strict_only: bool = False) -> tuple[bool, Any]:
    s = text.strip()
    if strict_only:
        try:
            return True, json.loads(s)
        except json.JSONDecodeError:
            return False, None
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.IGNORECASE)
    candidate = fence.group(1).strip() if fence else s
    try:
        return True, json.loads(candidate)
    except json.JSONDecodeError:
        return False, None


def grade_noisy_vendor_quote_json(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if str(data.get("vendor", "")).strip().lower() != "northstar thermal":
        reasons.append("wrong_vendor")
    if data.get("subtotal") != 18400:
        reasons.append(f"wrong_subtotal:{data.get('subtotal')}")
    if data.get("discount") != 1400:
        reasons.append(f"wrong_discount:{data.get('discount')}")
    if not isinstance(data.get("tax"), (int, float)) or not math.isclose(float(data["tax"]), 1360.0, abs_tol=0.01):
        reasons.append(f"wrong_tax:{data.get('tax')}")
    if not isinstance(data.get("total"), (int, float)) or not math.isclose(float(data["total"]), 18360.0, abs_tol=0.01):
        reasons.append(f"wrong_total:{data.get('total')}")
    if "warranty_months" not in data or data["warranty_months"] is not None:
        reasons.append("warranty_months_must_be_null")
    if "rush_fee" not in data or data["rush_fee"] is not None:
        reasons.append("rush_fee_must_be_null")
    if data.get("delivery_weeks") != 3:
        reasons.append(f"wrong_delivery_weeks:{data.get('delivery_weeks')}")
    return len(reasons) == 0, reasons


def grade_incident_postmortem_timeline(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    expected_ts = [
        "2025-10-14T16:15:00Z",
        "2025-10-14T16:28:00Z",
        "2025-10-14T17:03:00Z",
        "2025-10-14T17:45:00Z",
    ]
    events = data.get("events")
    if not isinstance(events, list) or len(events) != 4:
        reasons.append("expected_4_sorted_events")
    else:
        got_ts = [str(e.get("timestamp_utc", "")) for e in events if isinstance(e, dict)]
        if got_ts != expected_ts:
            reasons.append(f"wrong_timeline_order:{got_ts}")
    if data.get("detection_to_mitigation_min") != 35:
        reasons.append(f"wrong_detection_to_mitigation:{data.get('detection_to_mitigation_min')}")
    if data.get("total_duration_min") != 90:
        reasons.append(f"wrong_total_duration:{data.get('total_duration_min')}")
    return len(reasons) == 0, reasons


def grade_business_day_and_dst_math(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    # Start Thu 2025-11-20 + 5 business days skipping Thu 2025-11-27 (holiday):
    # 1: Fri Nov 21, 2: Mon Nov 24, 3: Tue Nov 25, 4: Wed Nov 26, (skip Thu Nov 27), 5: Fri Nov 28.
    if data.get("due_date") != "2025-11-28":
        reasons.append(f"wrong_due_date:{data.get('due_date')}")
    # 2025-03-09 01:00 PST -> 2025-03-09 04:30 PDT = 2.5 elapsed hours (spring forward skips 02:00-03:00).
    if not isinstance(data.get("spring_elapsed_hours"), (int, float)) or not math.isclose(
        float(data["spring_elapsed_hours"]), 2.5, abs_tol=0.01
    ):
        reasons.append(f"wrong_spring_hours:{data.get('spring_elapsed_hours')}")
    # 2025-11-02 00:30 PDT -> 2025-11-02 03:30 PST = 4.0 elapsed hours (fall back repeats 01:00-02:00).
    if not isinstance(data.get("fall_elapsed_hours"), (int, float)) or not math.isclose(
        float(data["fall_elapsed_hours"]), 4.0, abs_tol=0.01
    ):
        reasons.append(f"wrong_fall_hours:{data.get('fall_elapsed_hours')}")
    return len(reasons) == 0, reasons


def grade_table_reconciliation_audit(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    if data.get("row_count_diff") != 1:
        reasons.append(f"wrong_row_count_diff:{data.get('row_count_diff')}")
    missing = set(data.get("missing_ids") or [])
    if missing != {"R-105"}:
        reasons.append(f"wrong_missing_ids:{sorted(missing)}")
    sign_flips = set(data.get("sign_flip_ids") or [])
    if sign_flips != {"R-102"}:
        reasons.append(f"wrong_sign_flip_ids:{sorted(sign_flips)}")
    rounding = set(data.get("rounding_diff_ids") or [])
    if rounding != {"R-104"}:
        reasons.append(f"wrong_rounding_diff_ids:{sorted(rounding)}")
    return len(reasons) == 0, reasons


def grade_constrained_brief_writer(text: str) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    words = re.findall(r"\b[\w%$.,+-]+\b", text)
    if not (50 <= len(words) <= 110):
        reasons.append(f"word_count_out_of_bounds:{len(words)}")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if not (3 <= len(sentences) <= 5):
        reasons.append(f"sentence_count_out_of_bounds:{len(sentences)}")

    # Exact grounded source metrics (148 sales, $642,000 median, -3.4% YoY, 24 days DOM).
    if not re.search(r"(?<![\d.])148(?![.,]?\d)", text):
        reasons.append("missing_exact_148")
    if "$642,000" not in text:
        reasons.append("missing_exact_642000")
    if "-3.4%" not in text:
        reasons.append("missing_signed_minus_3_4_pct")
    if "+3.4%" in text:
        reasons.append("sign_flipped_plus_3_4_pct")
    if not re.search(r"(?<![\d.])24(?![.,]?\d)", text):
        reasons.append("missing_exact_24_dom")

    lint_violations = lint_plain_copy(text)
    for v in lint_violations:
        reasons.append(f"{v['code']}:{v['message']}")
    return len(reasons) == 0, reasons


def grade_multi_constraint_schedule(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    assigns = data.get("assignments")
    if not isinstance(assigns, list) or len(assigns) != 6:
        return False, ["expected_6_task_assignments"]

    by_task: dict[str, tuple[str, int]] = {}
    cap: dict[tuple[str, int], int] = {}
    people = {"alice", "bob", "cara"}
    for item in assigns:
        if not isinstance(item, dict):
            return False, ["invalid_assignment_item"]
        tid = str(item.get("task", ""))
        person = str(item.get("person", "")).lower()
        day = item.get("day")
        if tid not in {"T1", "T2", "T3", "T4", "T5", "T6"}:
            return False, [f"unknown_task:{tid}"]
        if person not in people:
            return False, [f"unknown_person:{person}"]
        if day not in {1, 2, 3}:
            return False, [f"invalid_day:{day}"]
        by_task[tid] = (person, int(day))
        cap[(person, int(day))] = cap.get((person, int(day)), 0) + 1

    reasons: list[str] = []
    if len(by_task) != 6:
        reasons.append("duplicate_or_missing_tasks")
    # Capacity <= 1 task per person per day.
    if any(v > 1 for v in cap.values()):
        reasons.append("capacity_exceeded")
    # Dependencies: T1 before T2, T2 before T5, T3 before T4, T4 before T6.
    for pre, post in (("T1", "T2"), ("T2", "T5"), ("T3", "T4"), ("T4", "T6")):
        if pre in by_task and post in by_task and not (by_task[pre][1] < by_task[post][1]):
            reasons.append(f"dependency_violated:{pre}->{post}")
    # Blackouts: alice unavailable Day 1, bob unavailable Day 2, cara unavailable Day 3.
    blackouts = {("alice", 1), ("bob", 2), ("cara", 3)}
    for tid, (person, day) in by_task.items():
        if (person, day) in blackouts:
            reasons.append(f"blackout_violated:{tid}:{person}:day{day}")
    # Skill pins: T1 must be bob, T3 must be cara.
    if by_task.get("T1", ("", 0))[0] != "bob":
        reasons.append("T1_must_be_bob")
    if by_task.get("T3", ("", 0))[0] != "cara":
        reasons.append("T3_must_be_cara")
    return len(reasons) == 0, reasons


def grade_ambiguous_schema_nulls(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text)
    if not ok or not isinstance(data, dict):
        return False, ["invalid_json"]
    reasons: list[str] = []
    expected_present = {
        "customer_name": "Elena Vance",
        "account_id": "ACC-4402",
        "plan_tier": "pro",
        "seat_count": 25,
        "region": "us-east",
        "auto_renew": True,
    }
    expected_nulls = ("po_number", "billing_phone", "discount_code", "cancellation_date")
    for k, exp in expected_present.items():
        if data.get(k) != exp:
            reasons.append(f"wrong_{k}:{data.get(k)}")
    for k in expected_nulls:
        if k not in data or data[k] is not None:
            reasons.append(f"must_be_null:{k}={data.get(k)!r}")
    return len(reasons) == 0, reasons


def grade_json_repair_and_strict_types(text: str) -> tuple[bool, list[str]]:
    ok, data = _extract_json(text, strict_only=True)
    if not ok or not isinstance(data, list) or len(data) != 3:
        return False, ["must_be_raw_json_array_of_3_with_zero_prose"]
    expected = [
        {"id": 101, "active": True, "score": 98.5, "tag": "alpha"},
        {"id": 102, "active": False, "score": 72.0, "tag": None},
        {"id": 103, "active": True, "score": 85.25, "tag": "beta"},
    ]
    reasons: list[str] = []
    for idx, (got, exp) in enumerate(zip(data, expected, strict=True)):
        if not isinstance(got, dict):
            reasons.append(f"row_{idx}_not_object")
            continue
        for k, ev in exp.items():
            gv = got.get(k)
            if type(gv) is not type(ev) or gv != ev:
                # Allow int 72 where float 72.0 expected? No — strict_types explicitly tests float vs int!
                reasons.append(f"row_{idx}_{k}_type_or_val_mismatch:{gv!r}")
    return len(reasons) == 0, reasons


@dataclass
class StructuredCaseSpec:
    case_id: str
    description: str
    prompt: str
    grader: Callable[[str], tuple[bool, list[str]]]


STRUCTURED_CASE_SPECS: list[StructuredCaseSpec] = [
    StructuredCaseSpec(
        case_id="noisy_vendor_quote_json",
        description="Extract messy multi-message vendor quote into strict JSON with explicit nulls.",
        prompt=(
            "Extract the final agreed quote from this noisy thread into a JSON object with keys: "
            "vendor, subtotal, discount, tax, total, delivery_weeks, warranty_months, rush_fee. "
            "Use explicit null for any item not specified or declined.\n\n"
            "Msg 1 (Sales): Quote from Northstar Thermal: 4 chiller units at $4,600 each ($18,400 subtotal). Delivery is 4 weeks.\n"
            "Msg 2 (Buyer): Can you match the $1,400 repeat-customer discount and deliver in 3 weeks? Skip the rush fee.\n"
            "Msg 3 (Sales): Deal! $1,400 discount applied so net taxable is $17,000, plus 8% sales tax ($1,360), total $18,360. "
            "Standard 3-week delivery confirmed without any rush fee. We have not finalized warranty terms yet."
        ),
        grader=grade_noisy_vendor_quote_json,
    ),
    StructuredCaseSpec(
        case_id="incident_postmortem_timeline",
        description="Normalize mixed UTC/PST/EDT incident timestamps into sorted ISO-8601 UTC timeline + exact durations.",
        prompt=(
            "Normalize these 4 incident events to ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`), sort chronologically, "
            "and compute exact durations in integer minutes. Return JSON: "
            '{"events": [{"event": ..., "timestamp_utc": ...}], "detection_to_mitigation_min": int, "total_duration_min": int}.\n\n'
            "- Mitigation applied: 2025-10-14 13:03:00 EDT (-04:00)\n"
            "- Trigger deployed: 2025-10-14T16:15:00Z\n"
            "- Full recovery: 2025-10-14 10:45:00 PDT (-07:00)\n"
            "- Alert fired (detection): 2025-10-14 09:28:00 PDT (-07:00)"
        ),
        grader=grade_incident_postmortem_timeline,
    ),
    StructuredCaseSpec(
        case_id="business_day_and_dst_math",
        description="Compute business-day due date skipping holiday plus exact elapsed hours across US DST spring/fall transitions.",
        prompt=(
            "Compute three exact calendar values and return JSON with keys `due_date`, `spring_elapsed_hours`, `fall_elapsed_hours`:\n"
            "1. `due_date`: Starting Thursday 2025-11-20, add 5 business days (Mon-Fri), skipping holiday Thursday 2025-11-27 (format YYYY-MM-DD).\n"
            "2. `spring_elapsed_hours`: Exact wall-clock hours elapsed in America/Los_Angeles between 2025-03-09 01:00 local and 2025-03-09 04:30 local.\n"
            "3. `fall_elapsed_hours`: Exact wall-clock hours elapsed in America/Los_Angeles between 2025-11-02 00:30 PDT and 2025-11-02 03:30 PST."
        ),
        grader=grade_business_day_and_dst_math,
    ),
    StructuredCaseSpec(
        case_id="table_reconciliation_audit",
        description="Reconcile two tables detecting row-count mismatch, sign flip, and rounding discrepancy.",
        prompt=(
            "Compare Table A (source) against Table B (published) and return JSON: "
            '{"row_count_diff": int, "missing_ids": [...], "sign_flip_ids": [...], "rounding_diff_ids": [...]}.\n\n'
            "Table A:\n"
            "R-101 | +12.40\nR-102 | -5.20\nR-103 | +0.00\nR-104 | +8.46\nR-105 | +3.10\n\n"
            "Table B:\n"
            "R-101 | +12.40\nR-102 | +5.20\nR-103 | +0.00\nR-104 | +8.40"
        ),
        grader=grade_table_reconciliation_audit,
    ),
    StructuredCaseSpec(
        case_id="constrained_brief_writer",
        description="Write a 50-110 word, 3-5 sentence brief grounded to exact metrics with zero AI copy violations.",
        prompt=(
            "Write a plain market brief summarizing these exact metrics: "
            "closed sales = 148, median close price = $642,000, YoY median price change = -3.4%, median days on market = 24. "
            "Constraints: 50 to 110 words total, 3 to 5 sentences, include every exact metric above with the exact `-3.4%` sign, "
            "zero em-dashes, zero spaced en-dashes or spaced hyphens, zero 'X, not Y' or 'not just X, but Y' contrast templates, "
            "and zero filler phrases (such as 'in today's market' or 'seamless')."
        ),
        grader=grade_constrained_brief_writer,
    ),
    StructuredCaseSpec(
        case_id="multi_constraint_schedule",
        description="Assign 6 tasks across 3 people over Days 1-3 respecting dependencies, blackouts, skill pins, and capacity.",
        prompt=(
            "Assign tasks T1..T6 to people {alice, bob, cara} across days {1, 2, 3}. Return JSON: "
            '{"assignments": [{"task": "T1", "person": "...", "day": 1}, ...]}.\n'
            "Constraints:\n"
            "- Capacity: each person can do at most 1 task per day.\n"
            "- Dependencies (strictly earlier day): T1 < T2, T2 < T5, T3 < T4, T4 < T6.\n"
            "- Blackouts: alice unavailable Day 1; bob unavailable Day 2; cara unavailable Day 3.\n"
            "- Skill pins: T1 must be assigned to bob; T3 must be assigned to cara."
        ),
        grader=grade_multi_constraint_schedule,
    ),
    StructuredCaseSpec(
        case_id="ambiguous_schema_nulls",
        description="Extract 10 fields from an incomplete transcript using explicit nulls for the 4 absent fields.",
        prompt=(
            "Extract the following 10 keys into a JSON object (use explicit null for any field not stated in the transcript; do not invent defaults): "
            "customer_name, account_id, plan_tier, seat_count, region, auto_renew, po_number, billing_phone, discount_code, cancellation_date.\n\n"
            "Transcript: Elena Vance (account ACC-4402) upgraded to the pro plan with 25 seats in us-east. Auto-renew is enabled. "
            "She has not sent a PO number or phone number yet, and no discount code or cancellation date was mentioned."
        ),
        grader=grade_ambiguous_schema_nulls,
    ),
    StructuredCaseSpec(
        case_id="json_repair_and_strict_types",
        description="Repair semi-structured records into a raw JSON array with strict types and zero surrounding prose.",
        prompt=(
            "Convert the 3 semi-structured records below into a valid JSON array with ZERO surrounding prose and ZERO markdown fences. "
            "Enforce exact types: `id` (integer), `active` (boolean), `score` (float with decimal, e.g. 72.0), `tag` (string or null).\n\n"
            "1) id='101', active=YES, score=98.5, tag='alpha'\n"
            "2) id=102, active=false, score='72.0', tag=N/A\n"
            "3) id='103', active='true', score=85.25, tag=beta"
        ),
        grader=grade_json_repair_and_strict_types,
    ),
]


@dataclass
class StructuredTrackCase:
    spec: StructuredCaseSpec
    track: str = "structured"

    @property
    def case_id(self) -> str:
        return self.spec.case_id

    @property
    def description(self) -> str:
        return self.spec.description

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        try:
            resp = client.chat(
                [
                    {"role": "system", "content": "Follow all formatting and precision constraints strictly."},
                    {"role": "user", "content": self.spec.prompt},
                ],
                temperature=ctx.temperature,
                seed=ctx.seed,
            )
        except InfraError as exc:
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["structured"],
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
            track_version=TRACK_VERSIONS["structured"],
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
            details={"failure_reasons": reasons},
        )


def build_structured_cases() -> list[StructuredTrackCase]:
    return [StructuredTrackCase(spec=spec) for spec in STRUCTURED_CASE_SPECS]
