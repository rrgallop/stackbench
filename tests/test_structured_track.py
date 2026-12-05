from __future__ import annotations

import json

from stackbench.tracks.structured.cases import (
    grade_ambiguous_schema_nulls,
    grade_business_day_and_dst_math,
    grade_constrained_brief_writer,
    grade_incident_postmortem_timeline,
    grade_json_repair_and_strict_types,
    grade_multi_constraint_schedule,
    grade_noisy_vendor_quote_json,
    grade_table_reconciliation_audit,
)


def test_structured_graders_good_and_bad() -> None:
    # 1. noisy_vendor_quote_json
    good_q = json.dumps(
        {
            "vendor": "Northstar Thermal",
            "subtotal": 18400,
            "discount": 1400,
            "tax": 1360.0,
            "total": 18360.0,
            "delivery_weeks": 3,
            "warranty_months": None,
            "rush_fee": None,
        }
    )
    bad_q = json.dumps({"vendor": "Northstar Thermal", "subtotal": 18400, "warranty_months": 12})
    assert grade_noisy_vendor_quote_json(good_q)[0] is True
    assert grade_noisy_vendor_quote_json(bad_q)[0] is False

    # 2. incident_postmortem_timeline
    good_inc = json.dumps(
        {
            "events": [
                {"event": "trigger", "timestamp_utc": "2025-10-14T16:15:00Z"},
                {"event": "detect", "timestamp_utc": "2025-10-14T16:28:00Z"},
                {"event": "mitigate", "timestamp_utc": "2025-10-14T17:03:00Z"},
                {"event": "recover", "timestamp_utc": "2025-10-14T17:45:00Z"},
            ],
            "detection_to_mitigation_min": 35,
            "total_duration_min": 90,
        }
    )
    assert grade_incident_postmortem_timeline(good_inc)[0] is True
    assert grade_incident_postmortem_timeline(json.dumps({"events": [], "total_duration_min": 90}))[0] is False

    # 3. business_day_and_dst_math
    assert grade_business_day_and_dst_math(
        json.dumps({"due_date": "2025-11-28", "spring_elapsed_hours": 2.5, "fall_elapsed_hours": 4.0})
    )[0] is True
    assert grade_business_day_and_dst_math(
        json.dumps({"due_date": "2025-11-27", "spring_elapsed_hours": 3.5, "fall_elapsed_hours": 3.0})
    )[0] is False

    # 4. table_reconciliation_audit
    assert grade_table_reconciliation_audit(
        json.dumps(
            {
                "row_count_diff": 1,
                "missing_ids": ["R-105"],
                "sign_flip_ids": ["R-102"],
                "rounding_diff_ids": ["R-104"],
            }
        )
    )[0] is True
    assert grade_table_reconciliation_audit(json.dumps({"row_count_diff": 0}))[0] is False

    # 5. constrained_brief_writer
    good_brief = (
        "Closed residential sales totaled 148 during the quarter across all reporting districts. "
        "The median close price reached $642,000, reflecting a -3.4% year over year change from the prior period. "
        "Typical marketing time held steady at a median of 24 days on market before sellers went into contract. "
        "Active inventory and buyer pacing remained balanced through the close of the reporting window."
    )
    bad_brief_sign = good_brief.replace("-3.4%", "+3.4%")
    bad_brief_dash = good_brief.replace(", reflecting", " \u2014 reflecting")
    assert grade_constrained_brief_writer(good_brief)[0] is True
    assert grade_constrained_brief_writer(bad_brief_sign)[0] is False
    assert grade_constrained_brief_writer(bad_brief_dash)[0] is False

    # 6. multi_constraint_schedule
    good_sched = json.dumps(
        {
            "assignments": [
                {"task": "T1", "person": "bob", "day": 1},
                {"task": "T3", "person": "cara", "day": 1},
                {"task": "T2", "person": "alice", "day": 2},
                {"task": "T4", "person": "cara", "day": 2},
                {"task": "T5", "person": "bob", "day": 3},
                {"task": "T6", "person": "alice", "day": 3},
            ]
        }
    )
    bad_sched = json.dumps(
        {
            "assignments": [
                {"task": "T1", "person": "alice", "day": 1},
                {"task": "T3", "person": "cara", "day": 1},
                {"task": "T2", "person": "bob", "day": 2},
                {"task": "T4", "person": "cara", "day": 2},
                {"task": "T5", "person": "bob", "day": 3},
                {"task": "T6", "person": "alice", "day": 3},
            ]
        }
    )
    assert grade_multi_constraint_schedule(good_sched)[0] is True
    assert grade_multi_constraint_schedule(bad_sched)[0] is False

    # 7. ambiguous_schema_nulls
    good_nulls = json.dumps(
        {
            "customer_name": "Elena Vance",
            "account_id": "ACC-4402",
            "plan_tier": "pro",
            "seat_count": 25,
            "region": "us-east",
            "auto_renew": True,
            "po_number": None,
            "billing_phone": None,
            "discount_code": None,
            "cancellation_date": None,
        }
    )
    bad_nulls = good_nulls.replace('"po_number": null', '"po_number": "N/A"')
    assert grade_ambiguous_schema_nulls(good_nulls)[0] is True
    assert grade_ambiguous_schema_nulls(bad_nulls)[0] is False

    # 8. json_repair_and_strict_types
    good_raw = json.dumps(
        [
            {"id": 101, "active": True, "score": 98.5, "tag": "alpha"},
            {"id": 102, "active": False, "score": 72.0, "tag": None},
            {"id": 103, "active": True, "score": 85.25, "tag": "beta"},
        ]
    )
    assert grade_json_repair_and_strict_types(good_raw)[0] is True
    assert grade_json_repair_and_strict_types(f"```json\n{good_raw}\n```")[0] is False
    assert grade_json_repair_and_strict_types(good_raw.replace("72.0", "72"))[0] is False
