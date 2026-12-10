from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.web_workflow.browser_loop import PLAYWRIGHT_AVAILABLE
from stackbench.tracks.web_workflow.cases import WebWorkflowCase
from stackbench.tracks.web_workflow.dataset import (
    compute_storefront_totals,
    expected_paragon_export_rows,
    generate_paragon_listings,
    generate_storefront_catalog,
)


def _scripted_client(actions: list[tuple[str, str, dict[str, Any]]]) -> OpenAICompatClient:
    idx = 0

    def _handler(_request: httpx.Request) -> httpx.Response:
        nonlocal idx
        if idx < len(actions):
            reasoning, tool_name, tool_args = actions[idx]
            idx += 1
        else:
            reasoning, tool_name, tool_args = ("Done.", "done", {"summary": "finished"})

        delta = {
            "reasoning_content": reasoning,
            "tool_calls": [
                {
                    "index": 0,
                    "id": f"call_{idx}",
                    "type": "function",
                    "function": {"name": tool_name, "arguments": json.dumps(tool_args)},
                }
            ],
        }
        sse = (
            f"data: {json.dumps({'choices': [{'delta': delta, 'finish_reason': 'tool_calls'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    return OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="oracle-web-model",
        transport=httpx.MockTransport(_handler),
    )


def test_paragon_and_storefront_datasets_deterministic() -> None:
    rows = generate_paragon_listings(seed=42)
    assert len(rows) >= 160
    expected = expected_paragon_export_rows(seed=42)
    assert len(expected) == 18
    assert [r.dom for r in expected] == sorted(r.dom for r in expected)
    for r in expected:
        assert r.prop_class == "Residential"
        assert r.status in {"Active", "Pending", "Closed"}
        assert r.subtype == "Single Family Residence"
        assert r.city in {"Oakdale", "Riverton"}
        assert 600_000 <= r.search_price <= 950_000
        assert r.beds >= 3
        assert "Age Restricted (55+)" not in r.features

    catalog = generate_storefront_catalog()
    target = [p for p in catalog if p.product_id == "apexlink-hub12-pro"]
    assert len(target) == 1
    assert any(v.sku == "APEX-HUB12-GRAY-100W" and v.price_cents == 9999 for v in target[0].variants)

    totals = compute_storefront_totals(subtotal_cents=2 * 9999, shipping_cents=1299, promo_code="OFFICE15")
    assert totals["discount_cents"] == 3000
    assert totals["total_cents"] == 19699


@pytest.mark.skipif(not PLAYWRIGHT_AVAILABLE, reason="Playwright not installed")
def test_paragon_mls_export_oracle_passes_all_checks(tmp_path: Path) -> None:
    actions = [
        ("Open Search dropdown in top Paragon nav.", "click", {"x": 166, "y": 29}),
        ("Choose Residential search.", "click", {"x": 218, "y": 102}),
        ("Add Pending status.", "click", {"x": 398, "y": 274}),
        ("Add Closed status.", "click", {"x": 449, "y": 274}),
        ("Select Single Family Residence subtype.", "click", {"x": 182, "y": 311}),
        ("Focus City input.", "click", {"x": 262, "y": 346}),
        ("Enter Oakdale and Riverton.", "type_text", {"text": "Oakdale, Riverton", "clear_first": True}),
        ("Focus Min Price.", "click", {"x": 223, "y": 381}),
        ("Type min price 600000.", "type_text", {"text": "600000", "clear_first": True}),
        ("Focus Max Price.", "click", {"x": 344, "y": 381}),
        ("Type max price 950000.", "type_text", {"text": "950000", "clear_first": True}),
        ("Focus Min Bedrooms.", "click", {"x": 614, "y": 381}),
        ("Type min bedrooms 3.", "type_text", {"text": "3", "clear_first": True}),
        ("Exclude Age Restricted (55+) in Must Not Have.", "click", {"x": 423, "y": 592}),
        ("Click Search to open Spreadsheet results.", "click", {"x": 31, "y": 117}),
        ("Sort spreadsheet by DOM ascending.", "click", {"x": 801, "y": 189}),
        ("Open Export dropdown.", "click", {"x": 153, "y": 117}),
        ("Open Export to CSV modal.", "click", {"x": 204, "y": 156}),
        ("Choose Custom Market Analysis CSV template.", "select_option", {"x": 500, "y": 497, "label": "Custom Market Analysis CSV"}),
        ("Click Export to download CSV.", "click", {"x": 635, "y": 638}),
        ("CSV downloaded; finish task.", "done", {"summary": "Exported 18 listings sorted by DOM ascending."}),
    ]
    client = _scripted_client(actions)
    case = WebWorkflowCase(case_id="paragon_mls_export", description="paragon oracle")
    ctx = RunContext(
        repeat=0,
        seed=None,
        temperature=0.0,
        profile="fast",
        extra={"run_dir": str(tmp_path), "transcripts_dir": str(tmp_path / "transcripts")},
    )
    res = case.run(client, ctx)
    assert res.passed is True, res.details
    assert res.status == "pass"
    assert res.checks_passed == 8
    assert res.checks_total == 8
    assert res.details["misclicks"] == 0
    assert res.transcript_path == "transcripts/web_workflow__paragon_mls_export_r0.jsonl"

    t_file = tmp_path / res.transcript_path
    raw = t_file.read_text(encoding="utf-8")
    assert "data:image/" not in raw
    lines = [json.loads(line) for line in raw.splitlines() if line.strip()]
    assert lines[0]["event"] == "start"
    assert lines[-1]["event"] == "grade"
    assert lines[-1]["passed"] is True
    assert any("Open Search dropdown" in (r.get("reasoning") or "") for r in lines)
    frames_dir = tmp_path / "frames" / "web_workflow__paragon_mls_export_r0"
    assert (frames_dir / "step_000.png").is_file()
    assert (frames_dir / "step_001.png").is_file()


@pytest.mark.skipif(not PLAYWRIGHT_AVAILABLE, reason="Playwright not installed")
def test_storefront_checkout_oracle_passes_all_checks(tmp_path: Path) -> None:
    actions = [
        ("Focus RiverMart search bar.", "click", {"x": 514, "y": 33}),
        ("Type USB-C Docking Station and search.", "type_text", {"text": "USB-C Docking Station", "press_enter": True}),
        ("Filter RiverPrime Eligible.", "click", {"x": 18, "y": 208}),
        ("Filter 4 Stars & Up.", "click", {"x": 19, "y": 298}),
        ("Open ApexLink 12-in-1 USB-C Hub Pro.", "click", {"x": 458, "y": 413}),
        ("Select Space Gray color.", "click", {"x": 383, "y": 351}),
        ("Select 100W Power Delivery edition.", "click", {"x": 416, "y": 425}),
        ("Switch to One-Time Purchase.", "click", {"x": 882, "y": 286}),
        ("Select Quantity 2.", "select_option", {"x": 836, "y": 401, "label": "2"}),
        ("Click Add to Cart.", "click", {"x": 882, "y": 446}),
        ("Decline 2-Year Protection upsell modal.", "click", {"x": 522, "y": 586}),
        ("Click Proceed to Checkout.", "click", {"x": 819, "y": 199}),
        ("Select Office shipping address.", "click", {"x": 379, "y": 321}),
        ("Focus promo code input.", "click", {"x": 158, "y": 496}),
        ("Type OFFICE15.", "type_text", {"text": "OFFICE15"}),
        ("Apply promo code.", "click", {"x": 263, "y": 496}),
        ("Select Two-Day Express shipping.", "click", {"x": 379, "y": 791}),
        ("Click Place your order.", "click", {"x": 819, "y": 166}),
        ("Order confirmed; finish.", "done", {"summary": "Placed order for 2x ApexLink 12-in-1 Space Gray 100W."}),
    ]
    client = _scripted_client(actions)
    case = WebWorkflowCase(case_id="storefront_checkout", description="storefront oracle")
    ctx = RunContext(
        repeat=0,
        seed=None,
        temperature=0.0,
        profile="fast",
        extra={"run_dir": str(tmp_path), "transcripts_dir": str(tmp_path / "transcripts")},
    )
    res = case.run(client, ctx)
    assert res.passed is True, res.details
    assert res.checks_passed == 8
    assert res.checks_total == 8
    assert res.details["order"]["totals"]["total_cents"] == 19699


@pytest.mark.skipif(not PLAYWRIGHT_AVAILABLE, reason="Playwright not installed")
def test_web_workflow_misclick_budget_and_partial_failure(tmp_path: Path) -> None:
    # 1) Misclick budget catches repeated clicks on dead background space
    dead_clicks = [("Click blank space.", "click", {"x": 500, "y": 850}) for _ in range(5)]
    client = _scripted_client(dead_clicks)
    case = WebWorkflowCase(case_id="paragon_mls_export", description="misclick test", max_misclicks=2)
    ctx = RunContext(
        repeat=0,
        seed=None,
        temperature=0.0,
        profile="fast",
        extra={"run_dir": str(tmp_path / "mc"), "transcripts_dir": str(tmp_path / "mc/transcripts")},
    )
    res = case.run(client, ctx)
    assert res.passed is False
    assert res.stop_reason == "misclick_budget_exceeded"
    assert res.details["misclicks"] == 3
    assert res.details["checks"]["within_action_and_misclick_budget"] is False

    # 2) Storefront partial failure: leaves Subscribe & Save selected and accepts protection plan
    sloppy_actions = [
        ("Focus search.", "click", {"x": 514, "y": 33}),
        ("Search dock.", "type_text", {"text": "USB-C Docking Station", "press_enter": True}),
        ("Filter Prime.", "click", {"x": 18, "y": 208}),
        ("Filter 4+.", "click", {"x": 19, "y": 298}),
        ("Open product.", "click", {"x": 458, "y": 413}),
        ("Color Space Gray.", "click", {"x": 383, "y": 351}),
        ("Edition 100W.", "click", {"x": 416, "y": 425}),
        # Intentionally skips switching off Subscribe & Save!
        ("Qty 2.", "select_option", {"x": 836, "y": 401, "label": "2"}),
        ("Add to cart.", "click", {"x": 882, "y": 446}),
        # Intentionally clicks Add Protection (x=607, y=586) instead of No Thanks!
        ("Accept protection.", "click", {"x": 607, "y": 586}),
        ("Checkout.", "click", {"x": 819, "y": 199}),
        ("Office addr.", "click", {"x": 379, "y": 321}),
        ("Focus promo.", "click", {"x": 158, "y": 496}),
        ("Type OFFICE15.", "type_text", {"text": "OFFICE15"}),
        ("Apply promo.", "click", {"x": 263, "y": 496}),
        ("Two-Day.", "click", {"x": 379, "y": 791}),
        ("Place order.", "click", {"x": 819, "y": 166}),
        ("Done.", "done", {"summary": "Ordered."}),
    ]
    res2 = WebWorkflowCase(case_id="storefront_checkout", description="sloppy").run(
        _scripted_client(sloppy_actions),
        RunContext(
            repeat=0,
            seed=None,
            temperature=0.0,
            profile="fast",
            extra={"run_dir": str(tmp_path / "sloppy"), "transcripts_dir": str(tmp_path / "sloppy/transcripts")},
        ),
    )
    assert res2.passed is False
    assert res2.details["checks"]["order_placed"] is True
    assert res2.details["checks"]["exact_sku_and_quantity"] is True
    assert res2.details["checks"]["one_time_purchase_mode"] is False
    assert res2.details["checks"]["no_protection_plan"] is False
