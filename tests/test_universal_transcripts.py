from __future__ import annotations

import json
from pathlib import Path

import httpx

from stackbench.client import OpenAICompatClient
from stackbench.runner import run_benchmark
from stackbench.schema import RunMetadata
from stackbench.stats import load_run_dir
from stackbench.tracks import Registry
from stackbench.tracks.agent.cases import AGENT_CASE_SPECS, AgentTrackCase
from stackbench.tracks.anchor.adapters import AiderPolyglotAnchorCase
from stackbench.tracks.git_workflow.case import ForkMergeConflictCase
from stackbench.tracks.longctx.cases import LongCtxProbeCase
from stackbench.tracks.perf import DecodeConcurrencyCase, PrefillCurveCase
from stackbench.tracks.reso_pipeline.orchestrator import ResoIsolatedMilestoneCase
from stackbench.tracks.structured.cases import STRUCTURED_CASE_SPECS, StructuredTrackCase
from stackbench.tracks.vision.cases import VisionCase
from stackbench.tracks.web_workflow.cases import WebWorkflowCase


def test_all_tracks_write_inspectable_transcripts(tmp_path: Path) -> None:
    poly_dir = tmp_path / "polyglot"
    ex_dir = poly_dir / "python" / "exercises" / "practice" / "bowling"
    (ex_dir / ".docs").mkdir(parents=True)
    (ex_dir / ".docs" / "instructions.md").write_text("Return sum.", encoding="utf-8")
    (ex_dir / "bowling.py").write_text("def score(rolls):\n    return 0\n", encoding="utf-8")
    (ex_dir / "bowling_test.py").write_text(
        "from bowling import score\ndef test_s(): assert score([1, 2]) == 3\n",
        encoding="utf-8",
    )

    def _handler(_request: httpx.Request) -> httpx.Response:
        sse = (
            f"data: {json.dumps({'choices': [{'delta': {'reasoning_content': 'step reasoning', 'content': 'OK'}, 'finish_reason': 'stop'}]})}\n\n"
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="mock-all-tracks",
        transport=httpx.MockTransport(_handler),
    )

    cases = [
        PrefillCurveCase(target_tokens=512),
        DecodeConcurrencyCase(prompt_kind="code", concurrency=1, max_tokens=16),
        AgentTrackCase(spec=AGENT_CASE_SPECS[0]),
        LongCtxProbeCase(probe="casual_state_overrides", target_tokens=1024),
        StructuredTrackCase(spec=STRUCTURED_CASE_SPECS[0]),
        VisionCase(case_id="campaign_reshoot_detector", family="properties", description="reshoot"),
        VisionCase(case_id="cua_modal_dismiss_and_filter", family="web", description="modal"),
        WebWorkflowCase(case_id="paragon_mls_export", description="paragon", max_steps=1),
        ForkMergeConflictCase(max_steps=1),
        ResoIsolatedMilestoneCase(milestone=1, max_steps=1, n_properties=40),
        AiderPolyglotAnchorCase(slice_name="fast20", languages=["python"]),
    ]
    reg = Registry(cases=cases)
    out_dir = tmp_path / "run_out"
    meta = RunMetadata(run_id="tx-test", model="mock-all-tracks", profile="fast")

    report = run_benchmark(
        client=client,
        registry=reg,
        out_dir=out_dir,
        metadata=meta,
        profile="fast",
        repeats=1,
        workers=1,
        extra={"polyglot_dir": str(poly_dir), "sandbox": "seatbelt", "reso_n_properties": 40},
    )
    assert report["jobs_executed"] == len(cases)
    assert report["infra_errors"] == 0

    _meta, records = load_run_dir(out_dir)
    assert len(records) == len(cases)
    tracks_seen = set()
    for rec in records:
        assert rec["status"] != "skipped", rec
        tracks_seen.add(rec["track"])
        rel = rec.get("transcript_path")
        expected_rel = f"transcripts/{rec['track']}__{rec['case_id']}_r{rec['repeat']}.jsonl"
        assert rel == expected_rel, f"Unexpected transcript_path: {rel!r} != {expected_rel!r}"
        abs_p = out_dir / rel
        assert abs_p.is_file(), f"Missing transcript file: {abs_p}"
        raw_text = abs_p.read_text(encoding="utf-8")
        lines = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
        assert len(lines) >= 2, f"Transcript too short for {rel}"
        assert any(row.get("event") == "grade" and "failure_reasons" in row for row in lines), f"Missing grade record in {rel}"
        assert "data:image/" not in raw_text, f"Raw base64 image leaked into vision transcript {rel}"
        if rec["track"] == "vision":
            assert any(row.get("image_paths") for row in lines), f"Missing image_paths in vision transcript {rel}"

    assert tracks_seen == {
        "perf",
        "agent",
        "longctx",
        "structured",
        "vision",
        "web_workflow",
        "git_workflow",
        "reso_pipeline",
        "anchor",
    }
