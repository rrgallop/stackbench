from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import httpx

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.anchor import (
    POLYGLOT_FAST_20,
    POLYGLOT_HARD_60,
    SWEBENCH_VERIFIED_SLICE_50,
    AiderPolyglotAnchorCase,
    apply_search_replace_blocks,
    build_anchor_cases,
    check_anchor_environment,
    parse_search_replace_blocks,
)


def test_anchor_slices_and_preflight() -> None:
    assert len(POLYGLOT_FAST_20) == 20
    assert len(set(POLYGLOT_FAST_20)) == 20
    fast_lang_counts = Counter(lang for lang, _slug in POLYGLOT_FAST_20)
    assert dict(fast_lang_counts) == {"python": 5, "javascript": 5, "go": 5, "cpp": 5}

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

    fast_cases = build_anchor_cases(profile="fast")
    assert [c.case_id for c in fast_cases] == ["aider_polyglot_fast20"]
    assert [c.case_id for c in build_anchor_cases(profile="fast", include_polyglot=True)] == ["aider_polyglot_hard60"]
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


def test_polyglot_concurrent_workers_and_transcript(tmp_path: Path) -> None:
    for slug in ("bowling", "dominoes"):
        ex_dir = tmp_path / "python" / "exercises" / "practice" / slug
        (ex_dir / ".docs").mkdir(parents=True)
        (ex_dir / ".docs" / "instructions.md").write_text(f"Solve {slug}.", encoding="utf-8")
        (ex_dir / f"{slug}.py").write_text("def solve():\n    return 0\n", encoding="utf-8")
        (ex_dir / f"{slug}_test.py").write_text(
            f"from {slug} import solve\ndef test_ok(): assert solve() == 1\n",
            encoding="utf-8",
        )

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        user_txt = body["messages"][-1]["content"]
        slug = "bowling" if "bowling" in user_txt else "dominoes"
        reply = f"{slug}.py\n<<<<<<< SEARCH\n    return 0\n=======\n    return 1\n>>>>>>> REPLACE\n"
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'content': reply}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="mock-coder",
        transport=httpx.MockTransport(_handler),
    )
    tdir = tmp_path / "transcripts"
    case = AiderPolyglotAnchorCase(slice_name="fast20", languages=["python"])
    res = case.run(
        client,
        RunContext(
            repeat=0,
            seed=None,
            temperature=0.0,
            profile="fast",
            extra={
                "polyglot_dir": str(tmp_path),
                "languages": ["python"],
                "workers": 2,
                "sandbox": "seatbelt",
                "transcripts_dir": str(tdir),
            },
        ),
    )
    assert res.passed is True
    assert res.checks_passed == 2 and res.checks_total == 2
    assert isinstance(res.telemetry.get("total_s"), (int, float)) and res.telemetry["total_s"] > 0
    assert res.transcript_path == "transcripts/anchor__aider_polyglot_fast20_r0.jsonl"
    tx_lines = [
        json.loads(line)
        for line in (tdir / "anchor__aider_polyglot_fast20_r0.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert len([r for r in tx_lines if r.get("event") == "step"]) == 2
    assert tx_lines[-1]["event"] == "grade" and tx_lines[-1]["passed"] is True


def test_anchor_check_rejects_broken_javac_stub(monkeypatch) -> None:
    import subprocess

    from stackbench.tracks.anchor import adapters

    monkeypatch.setattr(adapters.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "javac" else None)

    def _fake_run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr="Unable to locate a Java Runtime.")

    monkeypatch.setattr(adapters.subprocess, "run", _fake_run)
    env = check_anchor_environment()
    assert env["available"]["javac"] is False
    assert "java" not in env["available_languages"]
