from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from stackbench.client import OpenAICompatClient
from stackbench.packs import load_pack_dir
from stackbench.runner import run_benchmark
from stackbench.schema import RunMetadata
from stackbench.tracks import build_registry


def test_load_external_pack_and_run(tmp_path: Path) -> None:
    pack_dir = tmp_path / "ext_pack"
    pack_dir.mkdir()
    (pack_dir / "pack.py").write_text(
        """
from stackbench.packs import FunctionCase, TaskPack
from stackbench.schema import CaseResult

def _run(client, ctx):
    return {"answer": "42", "seed": ctx.seed}

def _grade(raw, ctx):
    ok = raw["answer"] == "42"
    return CaseResult(
        track="private_ext",
        track_version="2.0.0",
        case_id="hello_pack",
        repeat=ctx.repeat,
        seed=ctx.seed,
        status="pass" if ok else "fail",
        passed=ok,
        score=1.0 if ok else 0.0,
        checks_passed=1 if ok else 0,
        checks_total=1,
    )

def load_pack():
    return TaskPack(
        name="sample-ext",
        version="2.0.0",
        description="Sample external pack",
        cases=[
            FunctionCase(
                track="private_ext",
                case_id="hello_pack",
                description="Simple external case",
                track_version="2.0.0",
                run_fn=_run,
                grade_fn=_grade,
            )
        ],
    )
""",
        encoding="utf-8",
    )

    pack = load_pack_dir(pack_dir)
    assert pack.name == "sample-ext"
    assert pack.version == "2.0.0"

    reg = build_registry(pack_dirs=[pack_dir])
    assert "private_ext" in reg.track_names()
    assert reg.track_versions["private_ext"] == "2.0.0"

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(lambda _r: httpx.Response(200)),
    )
    out_dir = tmp_path / "run_out"
    report = run_benchmark(
        client=client,
        registry=reg,
        out_dir=out_dir,
        metadata=RunMetadata(run_id="r1", model="m"),
        tracks=["private_ext"],
        repeats=2,
        workers=1,
    )
    assert report["jobs_executed"] == 2
    assert report["infra_errors"] == 0


def test_load_pack_missing_entry_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_pack_dir(tmp_path)
