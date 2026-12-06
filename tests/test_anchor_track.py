from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import httpx

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.anchor import (
    POLYGLOT_HARD_60,
    SWEBENCH_VERIFIED_SLICE_50,
    AiderPolyglotAnchorCase,
    apply_search_replace_blocks,
    build_anchor_cases,
    check_anchor_environment,
    parse_search_replace_blocks,
)


def test_anchor_slices_and_preflight() -> None:
    assert len(POLYGLOT_HARD_60) == 60
    assert len(set(POLYGLOT_HARD_60)) == 60
    lang_counts = Counter(lang for lang, _slug in POLYGLOT_HARD_60)
    assert dict(lang_counts) == {"python": 10, "javascript": 10, "rust": 10, "go": 10, "java": 10, "cpp": 10}

    assert len(SWEBENCH_VERIFIED_SLICE_50) == 50
    assert len(set(SWEBENCH_VERIFIED_SLICE_50)) == 50

    env = check_anchor_environment()
    assert env["polyglot_slice_count"] == 60
    assert env["swebench_slice_count"] == 50
    assert isinstance(env["free_disk_gb"], float)
    assert isinstance(env["docker_daemon_ok"], bool)
    assert isinstance(env["swebench_package_installed"], bool)

    assert build_anchor_cases(profile="fast") == []
    assert len(build_anchor_cases(profile="fast", include_polyglot=True)) == 1
    assert len(build_anchor_cases(profile="fast", include_polyglot=True, include_swebench=True)) == 2


def test_search_replace_parser_and_applier(tmp_path: Path) -> None:
    src = tmp_path / "calc.py"
    src.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")

    raw = (
        "calc.py\n"
        "<<<<<<< SEARCH\n"
        "    return a - b\n"
        "=======\n"
        "    return a + b\n"
        ">>>>>>> REPLACE\n"
    )
    blocks = parse_search_replace_blocks(raw)
    assert len(blocks) == 1
    att, errs, msgs = apply_search_replace_blocks(tmp_path, blocks)
    assert att == 1 and errs == 0 and msgs == []
    assert "return a + b" in src.read_text(encoding="utf-8")

    # Missing search and path escape both fail cleanly.
    bad_raw = (
        "../outside.py\n<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE\n\n"
        "calc.py\n<<<<<<< SEARCH\nnot_present\n=======\nz\n>>>>>>> REPLACE\n"
    )
    bad_blocks = parse_search_replace_blocks(bad_raw)
    att2, errs2, msgs2 = apply_search_replace_blocks(tmp_path, bad_blocks)
    assert att2 == 2 and errs2 == 2
    assert any("containment_error" in m for m in msgs2)
    assert any("search_not_found" in m for m in msgs2)


def test_polyglot_native_two_turn_loop_end_to_end(tmp_path: Path) -> None:
    ex_dir = tmp_path / "python" / "exercises" / "practice" / "bowling"
    (ex_dir / ".docs").mkdir(parents=True)
    (ex_dir / ".docs" / "instructions.md").write_text("Return sum of rolls.", encoding="utf-8")
    (ex_dir / "bowling.py").write_text("def score(rolls):\n    return 0\n", encoding="utf-8")
    (ex_dir / "bowling_test.py").write_text(
        "from bowling import score\n\ndef test_sum():\n    assert score([3, 4, 5]) == 12\n",
        encoding="utf-8",
    )

    replies = [
        # Turn 1: wrong implementation so pytest fails and triggers Turn 2 retry.
        "bowling.py\n<<<<<<< SEARCH\n    return 0\n=======\n    return sum(rolls) - 1\n>>>>>>> REPLACE\n",
        # Turn 2: corrected implementation passes pytest.
        "bowling.py\n<<<<<<< SEARCH\n    return sum(rolls) - 1\n=======\n    return sum(rolls)\n>>>>>>> REPLACE\n",
    ]
    call_idx = {"i": 0}
    seen_turn2_error = {"ok": False}

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if call_idx["i"] == 1:
            last_msg = body["messages"][-1]["content"]
            if "Tests failed on attempt 1" in last_msg and "assert 11 == 12" in last_msg:
                seen_turn2_error["ok"] = True
        text = replies[call_idx["i"]]
        call_idx["i"] += 1
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'content': text}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="mock-coder",
        transport=httpx.MockTransport(_handler),
    )
    case = AiderPolyglotAnchorCase(slice_name="hard60", languages=["python"])
    res = case.run(
        client,
        RunContext(
            repeat=0,
            seed=None,
            temperature=0.0,
            profile="fast",
            extra={"polyglot_dir": str(tmp_path), "languages": ["python"]},
        ),
    )
    assert seen_turn2_error["ok"] is True
    assert res.status == "pass"
    assert res.passed is True
    assert res.checks_passed == 1 and res.checks_total == 1
    assert res.edit_apply_attempts == 2 and res.edit_apply_errors == 0
    assert res.details["passed_turn1"] == 0 and res.details["passed_turn2"] == 1
    assert res.details["languages_executed"] == ["python"]
