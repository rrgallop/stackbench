from __future__ import annotations

import json
from pathlib import Path

import httpx

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.reso_pipeline.orchestrator import (
    ResoIsolatedMilestoneCase,
    seed_workspace_samples,
    validate_reso_pipeline,
)


def test_reso_pipeline_determinism_and_milestone_boundaries() -> None:
    ok, messages = validate_reso_pipeline(n_properties=250)
    assert ok, "\n".join(messages)


def test_workspace_sample_seeding_excludes_truth_json(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    seed_workspace_samples(ws, include_v1=True, include_v2=True)
    assert (ws / "sample_raw").is_dir()
    assert (ws / "sample_raw_v2").is_dir()
    assert not (ws / "truth.json").exists()
    assert not (ws / "sample_raw" / "truth.json").exists()
    assert any(p.name.startswith("._") for p in (ws / "sample_raw").iterdir())


def test_non_clean_completion_fails_strict_pass_while_reporting_checks(tmp_path: Path) -> None:
    # A model stuck repeating read_file on M1 should fail strict pass with loop_detected and transcript saved.
    def handler(_request: httpx.Request) -> httpx.Response:
        chunks = [
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "tc1",
                                    "function": {
                                        "name": "read_file",
                                        "arguments": json.dumps({"path": "nope.py"}),
                                    },
                                }
                            ]
                        },
                        "finish_reason": "tool_calls",
                    }
                ]
            }
        ]
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(
            200, content=body.encode("utf-8"), headers={"content-type": "text/event-stream"}
        )

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(handler),
    )
    tdir = tmp_path / "transcripts"
    case = ResoIsolatedMilestoneCase(milestone=1, n_properties=50)
    res = case.run(
        client,
        RunContext(
            repeat=0,
            seed=None,
            extra={"transcripts_dir": str(tdir), "reso_n_properties": 50},
        ),
    )
    assert res.stop_reason == "loop_detected"
    assert res.completed_cleanly is False
    assert res.passed is False
    assert res.status == "fail"
    assert res.checks_total == 10
    assert res.transcript_path == "transcripts/reso_pipeline__isolated_m1_r0.jsonl"
    assert (tdir / "reso_pipeline__isolated_m1_r0.jsonl").is_file()
