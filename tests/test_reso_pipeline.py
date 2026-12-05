from __future__ import annotations

from stackbench.tracks.reso_pipeline.orchestrator import validate_reso_pipeline


def test_reso_pipeline_determinism_and_milestone_boundaries() -> None:
    ok, messages = validate_reso_pipeline(n_properties=250)
    assert ok, "\n".join(messages)
