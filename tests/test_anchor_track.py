from __future__ import annotations

from stackbench.tracks.anchor import (
    POLYGLOT_SLICE_45,
    SWEBENCH_VERIFIED_SLICE_30,
    build_anchor_cases,
    check_anchor_environment,
)


def test_anchor_slices_and_preflight() -> None:
    assert len(POLYGLOT_SLICE_45) == 45
    assert len(set(POLYGLOT_SLICE_45)) == 45
    langs = {lang for lang, _slug in POLYGLOT_SLICE_45}
    assert langs == {"python", "javascript", "rust", "go", "java", "cpp"}

    assert len(SWEBENCH_VERIFIED_SLICE_30) == 30
    assert len(set(SWEBENCH_VERIFIED_SLICE_30)) == 30

    env = check_anchor_environment()
    assert env["polyglot_slice_count"] == 45
    assert env["swebench_slice_count"] == 30

    assert build_anchor_cases(profile="fast") == []
    assert len(build_anchor_cases(profile="fast", include_polyglot=True)) == 1
    assert len(build_anchor_cases(profile="fast", include_polyglot=True, include_swebench=True)) == 2
