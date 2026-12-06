from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from stackbench.agents.code_loop import CodingSandbox, run_code_loop
from stackbench.client import OpenAICompatClient
from stackbench.sandbox import docker_daemon_reachable
from stackbench.stats import compare_runs
from stackbench.tracks.git_workflow.case import grade_fork_merge_workspace
from stackbench.tracks.git_workflow.generator import apply_gold_merge, generate_fork_repo
from stackbench.tracks.reso_pipeline.generator import generate_dataset
from stackbench.tracks.reso_pipeline.orchestrator import REFERENCE_DIR, grade_workspace


def test_code_loop_marks_length_truncation_and_empty_stop_non_clean(tmp_path: Path) -> None:
    def _make_client(finish_reason: str, content: str) -> OpenAICompatClient:
        def _handler(_req: httpx.Request) -> httpx.Response:
            sse = (
                f"data: {json.dumps({'choices': [{'delta': {'content': content}, 'finish_reason': finish_reason}]})}\n\n"
                "data: [DONE]\n\n"
            )
            return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})

        return OpenAICompatClient(base_url="http://localhost:8000/v1", model="m", transport=httpx.MockTransport(_handler))

    sb = CodingSandbox(tmp_path, sandbox_mode="seatbelt")
    try:
        res_len = run_code_loop(
            client=_make_client("length", "Let me gather remaining "),
            sandbox=sb,
            system_prompt="sys",
            user_prompt="usr",
        )
        assert res_len.stop_reason == "truncated_length"

        res_empty = run_code_loop(
            client=_make_client("stop", "   "),
            sandbox=sb,
            system_prompt="sys",
            user_prompt="usr",
        )
        assert res_empty.stop_reason == "empty_response_no_tools"

        res_ok = run_code_loop(
            client=_make_client("stop", "Done."),
            sandbox=sb,
            system_prompt="sys",
            user_prompt="usr",
        )
        assert res_ok.stop_reason == "completed"
    finally:
        sb.close()


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS Seatbelt sandbox test")
def test_macos_sandbox_exec_blocks_repo_home_and_allows_workspace_pytest(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "calc.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")
    (ws / "test_calc.py").write_text("from calc import add\ndef test_add(): assert add(2, 3) == 5\n", encoding="utf-8")

    repo_init = Path(__file__).resolve().parent.parent / "stackbench" / "__init__.py"
    sb = CodingSandbox(ws, python_executable=sys.executable, sandbox_mode="seatbelt")
    try:
        ok_res = sb.run_command("python -m pytest -q && git init -q && git status -s")
        assert ok_res["exit_code"] == 0, ok_res

        esc_repo = sb.run_command(f"cat '{repo_init}'")
        assert esc_repo["exit_code"] != 0
        assert "SUITE_VERSION" not in esc_repo["stdout"]

        esc_import = sb.run_command("python -c 'import stackbench'")
        assert esc_import["exit_code"] != 0

        esc_home = sb.run_command(f"ls '{Path.home()}'")
        assert esc_home["exit_code"] != 0
    finally:
        sb.close()


@pytest.mark.skipif(not docker_daemon_reachable(), reason="Docker daemon not reachable")
def test_docker_sandbox_isolates_workspace_blocks_host_and_cleans_up(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "calc.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")
    (ws / "test_calc.py").write_text("from calc import add\ndef test_add(): assert add(2, 3) == 5\n", encoding="utf-8")

    repo_init = Path(__file__).resolve().parent.parent / "stackbench" / "__init__.py"
    sb = CodingSandbox(ws, sandbox_mode="docker")
    assert sb.sandbox_mode == "docker"
    cid: str | None = None
    try:
        ok_res = sb.run_command(
            "python -m pytest -q && git init -q && echo '*.pyc' > .gitignore && git status -s && "
            "python -c \"import fastapi, httpx; from zoneinfo import ZoneInfo; assert ZoneInfo('America/Los_Angeles')\""
        )
        assert ok_res["exit_code"] == 0, ok_res
        assert (ws / ".git").is_dir()
        assert (ws / ".gitignore").is_file()
        assert not (ws / "git").exists()
        cid = sb._container_id
        assert cid is not None

        esc_repo = sb.run_command(f"cat '{repo_init}'")
        assert esc_repo["exit_code"] != 0
        assert "SUITE_VERSION" not in esc_repo["stdout"]

        esc_import = sb.run_command("python -c 'import stackbench'")
        assert esc_import["exit_code"] != 0

        esc_home = sb.run_command(f"ls '{Path.home()}'")
        assert esc_home["exit_code"] != 0

        esc_net = sb.run_command(
            "python -c \"import urllib.request; urllib.request.urlopen('http://1.1.1.1', timeout=2)\""
        )
        assert esc_net["exit_code"] != 0
    finally:
        sb.close()

    assert cid is not None
    inspect_proc = subprocess.run(["docker", "inspect", cid], capture_output=True, text=True, check=False)
    assert inspect_proc.returncode != 0


@pytest.mark.skipif(not docker_daemon_reachable(), reason="Docker daemon not reachable")
def test_docker_containerized_grading_git_workflow_and_reso_pipeline(tmp_path: Path) -> None:
    repo = tmp_path / "relaykit"
    refs = generate_fork_repo(repo)
    apply_gold_merge(repo)
    git_rep = grade_fork_merge_workspace(repo, refs, sandbox_mode="docker")
    assert git_rep.returncode == 0 and git_rep.passed == 10 and git_rep.total == 10, (
        f"git_workflow Docker grade failed: {git_rep.stdout}\n{git_rep.stderr}"
    )

    data_dir = tmp_path / "reso_data"
    generate_dataset(data_dir, seed=42, n_properties=80)

    m6_all_rep = grade_workspace(
        REFERENCE_DIR / "m6",
        [1, 2, 3, 4, 5, 6],
        data_dir,
        is_m6_auth=True,
        sandbox_mode="docker",
    )
    assert m6_all_rep.returncode == 0 and m6_all_rep.passed == 60 and m6_all_rep.total == 60, (
        f"reso M1-M6 cumulative Docker grade failed ({m6_all_rep.passed}/{m6_all_rep.total}):\n"
        f"{m6_all_rep.stdout}\n{m6_all_rep.stderr}"
    )


def test_compare_runs_warns_on_profile_mismatch() -> None:
    comp = compare_runs(
        {"run_id": "a", "model": "m", "suite_version": "0.3.0", "profile": "fast", "track_versions": {}},
        [],
        {"run_id": "b", "model": "m", "suite_version": "0.3.0", "profile": "full", "track_versions": {}},
        [],
    )
    assert any("profile mismatch" in w for w in comp["version_warnings"])
