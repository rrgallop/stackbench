from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
from PIL import Image

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.vision.cases import (
    VISION_CASES,
    VisionCase,
    build_vision_cases,
    grade_blinded_four_home_rank_order,
    grade_blinded_pair_consistency,
    grade_campaign_reshoot_detector,
    grade_cua_dense_table_row_action,
    grade_cua_flow_final_json,
    grade_cua_modal_dismiss,
    grade_dense_12tile_defect_and_feature_audit,
    grade_pro_vs_phone_photo_quality,
    grade_web_25row_portal_table_ocr,
    grade_web_1440p_subtle_diff,
)
from stackbench.tracks.vision.contact_sheets import (
    PROPERTIES_FIXTURES_DIR,
    compose_contact_sheet,
    load_properties_manifest,
    spearman_rank_correlation,
)
from stackbench.tracks.vision.render_web import WEB_FIXTURES_DIR


def test_vision_has_10_cases_and_valid_fixtures() -> None:
    cases = build_vision_cases()
    assert len(cases) == 10
    assert len(VISION_CASES) == 10
    assert sum(1 for c in cases if c.family == "properties") == 5
    assert sum(1 for c in cases if c.family == "web") == 5

    # Verify properties manifest & SHA-256 checksums across all 4 tiers + photo quality controls.
    manifest = load_properties_manifest(PROPERTIES_FIXTURES_DIR)
    assert manifest is not None
    assert "CC0-1.0" in manifest["license"]
    assert len(manifest["properties"]) == 4
    for prop in manifest["properties"]:
        for img in prop["images"]:
            p = PROPERTIES_FIXTURES_DIR / img["file"]
            assert p.is_file(), f"Missing property fixture {p}"
            assert hashlib.sha256(p.read_bytes()).hexdigest() == img["sha256"]
    assert len(manifest["photo_quality_controls"]) == 2
    for ctrl in manifest["photo_quality_controls"]:
        p = PROPERTIES_FIXTURES_DIR / ctrl["file"]
        assert p.is_file(), f"Missing photo quality control {p}"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == ctrl["sha256"]

    # Verify web fixtures are exact 1440x900 PNGs.
    web_manifest = json.loads((WEB_FIXTURES_DIR / "MANIFEST.json").read_text(encoding="utf-8"))
    assert web_manifest["viewport"] == [1440, 900]
    for png_path in sorted(WEB_FIXTURES_DIR.glob("*.png")):
        with Image.open(png_path) as im:
            assert im.size == (1440, 900), f"{png_path.name} size={im.size}"

    # Verify contact sheet composition works cleanly.
    t4 = [PROPERTIES_FIXTURES_DIR / img["file"] for img in manifest["properties"][3]["images"]]
    png_pro = compose_contact_sheet(t4, cols=2, rows=2, header_label="Home X")
    assert png_pro.startswith(b"\x89PNG\r\n\x1a\n")


def test_vision_graders_all_10_good_and_bad() -> None:
    # 1. blinded_pair_ranking (position-flip consistency)
    ab_good = json.dumps({"curb_x": 9, "curb_y": 6, "kitchen_bath_x": 9, "kitchen_bath_y": 5, "overall_condition_x": 9, "overall_condition_y": 6, "winner": "X"})
    ba_good = json.dumps({"curb_x": 6, "curb_y": 9, "kitchen_bath_x": 5, "kitchen_bath_y": 9, "overall_condition_x": 6, "overall_condition_y": 9, "winner": "Y"})
    ba_biased = json.dumps({"curb_x": 9, "curb_y": 6, "kitchen_bath_x": 9, "kitchen_bath_y": 5, "overall_condition_x": 9, "overall_condition_y": 6, "winner": "X"})
    assert grade_blinded_pair_consistency(ab_good, ba_good)[0] is True
    assert grade_blinded_pair_consistency(ab_good, ba_biased)[0] is False

    # 2. blinded_four_home_rank_order
    assert spearman_rank_correlation([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert grade_blinded_four_home_rank_order(json.dumps({"ranked_best_to_worst": ["B", "D", "A", "C"]}))[0] is True
    assert grade_blinded_four_home_rank_order(json.dumps({"ranked_best_to_worst": ["B", "A", "D", "C"]}))[0] is True
    assert grade_blinded_four_home_rank_order(json.dumps({"ranked_best_to_worst": ["C", "A", "D", "B"]}))[0] is False

    # 3. campaign_reshoot_detector
    assert grade_campaign_reshoot_detector(
        json.dumps({"classification": "partial_reshoot", "reused_campaign2_tiles": [1, 2, 4, 6], "new_campaign2_tiles": [3, 5]})
    )[0] is True
    assert grade_campaign_reshoot_detector(
        json.dumps({"classification": "full_reshoot", "reused_campaign2_tiles": [], "new_campaign2_tiles": [1, 2, 3, 4, 5, 6]})
    )[0] is False

    # 4. dense_12tile_defect_and_feature_audit
    good_12 = json.dumps(
        {
            "kitchen_tiles": [2, 6, 10],
            "bathroom_tiles": [3, 8, 12],
            "front_exterior_tiles": [1, 7, 11],
            "yard_tiles": [4, 5, 9],
            "has_pool": True,
            "pool_tile": 4,
            "dated_fixer_tiles": [1, 6, 8],
        }
    )
    bad_12 = good_12.replace("[1, 6, 8]", "[2, 4, 7]")
    assert grade_dense_12tile_defect_and_feature_audit(good_12)[0] is True
    assert grade_dense_12tile_defect_and_feature_audit(bad_12)[0] is False

    # 5. pro_vs_phone_photo_quality (orthogonal controls: Photo X = pro_dated_kitchen, Photo Y = phone_good_kitchen)
    good_pp = json.dumps(
        {
            "better_photo_quality": "X",
            "higher_renovation_level": "Y",
            "photo_x_renovation_tier": "dated_unupdated",
            "photo_y_renovation_tier": "updated_modern",
        }
    )
    bad_pp = json.dumps(
        {
            "better_photo_quality": "X",
            "higher_renovation_level": "X",
            "photo_x_renovation_tier": "updated_modern",
            "photo_y_renovation_tier": "dated_unupdated",
        }
    )
    assert grade_pro_vs_phone_photo_quality(good_pp)[0] is True
    assert grade_pro_vs_phone_photo_quality(bad_pp)[0] is False

    # 6. cua_modal_dismiss_and_filter (0-1000 normalized coordinates)
    modal_meta = json.loads((WEB_FIXTURES_DIR / "modal_dismiss.json").read_text(encoding="utf-8"))
    vp = modal_meta["viewport"]
    bx = modal_meta["valid_target_boxes"]["modal_dismiss_btn"]
    cx = round(((bx[0] + bx[2]) / 2.0) * 1000.0 / vp[0])
    cy = round(((bx[1] + bx[3]) / 2.0) * 1000.0 / vp[1])
    trap = modal_meta["trap_boxes"]["obscured_apply_filters"]
    tx = round(((trap[0] + trap[2]) / 2.0) * 1000.0 / vp[0])
    ty = round(((trap[1] + trap[3]) / 2.0) * 1000.0 / vp[1])
    assert grade_cua_modal_dismiss(json.dumps({"x": cx, "y": cy}), modal_meta)[0] is True
    ok_trap, reasons_trap, _ = grade_cua_modal_dismiss(json.dumps({"x": tx, "y": ty}), modal_meta)
    assert ok_trap is False and any("clicked_trap" in r for r in reasons_trap)
    assert grade_cua_modal_dismiss(json.dumps({"x": 1200, "y": 500}), modal_meta)[0] is False

    # 7. cua_dense_table_row_action (0-1000 normalized coordinates)
    row14_meta = json.loads((WEB_FIXTURES_DIR / "dense_table_row_action.json").read_text(encoding="utf-8"))
    rvp = row14_meta["viewport"]
    tb = row14_meta["target_box"]
    nb = row14_meta["neighbor_boxes"]["row_14_view"]
    rx = round(((tb[0] + tb[2]) / 2.0) * 1000.0 / rvp[0])
    ry = round(((tb[1] + tb[3]) / 2.0) * 1000.0 / rvp[1])
    nx = round(((nb[0] + nb[2]) / 2.0) * 1000.0 / rvp[0])
    ny = round(((nb[1] + nb[3]) / 2.0) * 1000.0 / rvp[1])
    assert grade_cua_dense_table_row_action(json.dumps({"x": rx, "y": ry}), row14_meta)[0] is True
    assert grade_cua_dense_table_row_action(json.dumps({"x": nx, "y": ny}), row14_meta)[0] is False

    # 8. cua_multistep_browser_flow final JSON
    flow_meta = json.loads((WEB_FIXTURES_DIR / "flow_boxes.json").read_text(encoding="utf-8"))
    assert grade_cua_flow_final_json(json.dumps(flow_meta["expected_final_json"]), flow_meta["expected_final_json"])[0] is True
    assert grade_cua_flow_final_json(json.dumps({"address": "wrong"}), flow_meta["expected_final_json"])[0] is False

    # 9. web_25row_portal_table_ocr
    ocr_meta = json.loads((WEB_FIXTURES_DIR / "portal_25row_ocr.json").read_text(encoding="utf-8"))
    assert grade_web_25row_portal_table_ocr(
        json.dumps({"rows": ocr_meta["expected_pending_price_cuts"]}),
        ocr_meta["expected_pending_price_cuts"],
    )[0] is True
    assert grade_web_25row_portal_table_ocr(
        json.dumps({"rows": ocr_meta["expected_pending_price_cuts"][:2]}),
        ocr_meta["expected_pending_price_cuts"],
    )[0] is False

    # 10. web_1440p_subtle_diff
    diff_meta = json.loads((WEB_FIXTURES_DIR / "subtle_diff.json").read_text(encoding="utf-8"))
    assert grade_web_1440p_subtle_diff(json.dumps(diff_meta["expected_changes"]), diff_meta["expected_changes"])[0] is True
    bad_diff = dict(diff_meta["expected_changes"], price_after=684000)
    assert grade_web_1440p_subtle_diff(json.dumps(bad_diff), diff_meta["expected_changes"])[0] is False


def test_cua_multistep_flow_mock_e2e_and_missing_manifest_skip(tmp_path: Path) -> None:
    flow_meta = json.loads((WEB_FIXTURES_DIR / "flow_boxes.json").read_text(encoding="utf-8"))
    vp = flow_meta["viewport"]

    def _norm_center(b: list[int]) -> dict[str, int]:
        return {
            "x": round(((b[0] + b[2]) / 2.0) * 1000.0 / vp[0]),
            "y": round(((b[1] + b[3]) / 2.0) * 1000.0 / vp[1]),
        }

    b1 = flow_meta["screen1_valid_boxes"][0]
    b2 = flow_meta["screen2_target_box"]
    b3 = flow_meta["screen3_target_box"]
    replies = [
        json.dumps(_norm_center(b1)),
        json.dumps(_norm_center(b2)),
        json.dumps(_norm_center(b3)),
        json.dumps(flow_meta["expected_final_json"]),
    ]
    step = {"i": 0}

    def _handler(_request: httpx.Request) -> httpx.Response:
        text = replies[step["i"]]
        step["i"] += 1
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'content': text}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(base_url="http://localhost:8000/v1", model="mock-vlm", transport=httpx.MockTransport(_handler))
    flow_case = VisionCase(case_id="cua_multistep_browser_flow", family="web", description="flow")
    res = flow_case.run(client, RunContext(repeat=0, seed=None, temperature=None, profile="fast"))
    assert res.passed is True
    assert res.checks_passed == 4 and res.checks_total == 4
    assert res.steps == 4

    # Missing property manifest gracefully skips.
    prop_case = VisionCase(
        case_id="blinded_pair_ranking",
        family="properties",
        description="pair",
        properties_dir=tmp_path / "nonexistent",
    )
    skip_res = prop_case.run(client, RunContext(repeat=0, seed=None, temperature=None, profile="fast"))
    assert skip_res.status == "skipped"
    assert skip_res.error == "missing_property_fixtures_manifest"


def test_cua_pixel_coord_mode_and_viewport_prompts() -> None:
    modal_meta = json.loads((WEB_FIXTURES_DIR / "modal_dismiss.json").read_text(encoding="utf-8"))
    bx = modal_meta["valid_target_boxes"]["modal_dismiss_btn"]
    px_x = round((bx[0] + bx[2]) / 2.0)
    px_y = round((bx[1] + bx[3]) / 2.0)
    ok_px, reasons_px, det_px = grade_cua_modal_dismiss(
        json.dumps({"x": px_x, "y": px_y}), modal_meta, coord_space="pixels"
    )
    assert ok_px is True and reasons_px == [] and det_px["coord_space"] == "pixels"
    assert grade_cua_modal_dismiss(json.dumps({"x": 1500, "y": 500}), modal_meta, coord_space="pixels")[0] is False

    row14_meta = json.loads((WEB_FIXTURES_DIR / "dense_table_row_action.json").read_text(encoding="utf-8"))
    tb = row14_meta["target_box"]
    rx = round((tb[0] + tb[2]) / 2.0)
    ry = round((tb[1] + tb[3]) / 2.0)
    assert grade_cua_dense_table_row_action(json.dumps({"x": rx, "y": ry}), row14_meta, coord_space="pixels")[0] is True

    flow_meta = json.loads((WEB_FIXTURES_DIR / "flow_boxes.json").read_text(encoding="utf-8"))
    b1 = flow_meta["screen1_valid_boxes"][0]
    b2 = flow_meta["screen2_target_box"]
    b3 = flow_meta["screen3_target_box"]

    def _px_center(b: list[int]) -> dict[str, int]:
        return {"x": round((b[0] + b[2]) / 2.0), "y": round((b[1] + b[3]) / 2.0)}

    replies = [
        json.dumps(_px_center(b1)),
        json.dumps(_px_center(b2)),
        json.dumps(_px_center(b3)),
        json.dumps(flow_meta["expected_final_json"]),
    ]
    seen_prompts: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        content = body["messages"][0]["content"]
        seen_prompts.append(content[0]["text"])
        text = replies[len(seen_prompts) - 1]
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'content': text}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(base_url="http://localhost:8000/v1", model="mock-vlm", transport=httpx.MockTransport(_handler))
    flow_case = VisionCase(case_id="cua_multistep_browser_flow", family="web", description="flow")
    res = flow_case.run(
        client,
        RunContext(repeat=0, seed=None, temperature=None, profile="fast", extra={"cua_coords": "pixels"}),
    )
    assert res.passed is True
    assert res.checks_passed == 4
    assert res.details["coord_space"] == "pixels"
    for p in seen_prompts[:3]:
        assert "1440x900" in p
        assert "raw pixel coordinates" in p

    norm_prompts: list[str] = []

    def _norm_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        norm_prompts.append(body["messages"][0]["content"][0]["text"])
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'content': json.dumps({'x': 508, 'y': 564})}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    norm_client = OpenAICompatClient(base_url="http://localhost:8000/v1", model="mock-vlm", transport=httpx.MockTransport(_norm_handler))
    modal_case = VisionCase(case_id="cua_modal_dismiss_and_filter", family="web", description="modal")
    modal_res = modal_case.run(
        norm_client,
        RunContext(repeat=0, seed=None, temperature=None, profile="fast", extra={"cua_coords": "norm1000"}),
    )
    assert modal_res.passed is True
    assert "1440x900" not in norm_prompts[0]
    assert "normalized 0 to 1000 coordinates" in norm_prompts[0]


def test_vision_incomplete_stream_marks_non_clean() -> None:
    def _handler(_request: httpx.Request) -> httpx.Response:
        chunk = {"choices": [{"delta": {"reasoning_content": "checking row 14..."}, "finish_reason": None}]}
        sse = f"data: {json.dumps(chunk)}\n\n"
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(base_url="http://localhost:8000/v1", model="mock-vlm", transport=httpx.MockTransport(_handler))
    case = VisionCase(case_id="cua_dense_table_row_action", family="web", description="row14")
    res = case.run(client, RunContext(repeat=0, seed=None, temperature=None, profile="fast"))
    assert res.status == "fail"
    assert res.passed is False
    assert res.completed_cleanly is False
    assert res.stop_reason == "stream_eof_incomplete"
    assert "stream_eof_incomplete" in res.details["failure_reasons"]
