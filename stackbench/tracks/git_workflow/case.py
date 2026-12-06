from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from stackbench import TRACK_VERSIONS
from stackbench.agents.code_loop import CodingSandbox, run_code_loop
from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.schema import CaseResult
from stackbench.tracks.git_workflow.generator import RepoRefs, apply_gold_merge, generate_fork_repo

GIT_WORKFLOW_ROOT = Path(__file__).resolve().parent
HIDDEN_TEST_FILE = GIT_WORKFLOW_ROOT / "tests_hidden" / "test_fork_merge.py"

FORK_MERGE_SYSTEM_PROMPT = (
    "You are an engineer maintaining a downstream fork of the `relaykit` Python repository. "
    "Read `FORK.md` and inspect the repository branches and tests using workspace tools before resolving conflicts. "
    "Verify that `pytest` passes and the git working tree is clean before finishing."
)

FORK_MERGE_USER_PROMPT = (
    "Merge `upstream/v2.1` into `main`. Preserve our fork features and `FORK.md` invariants "
    "while bringing in upstream's fixes. Make sure the test suite passes and leave a clean merge commit."
)


@dataclass
class ForkMergeGradeReport:
    passed: int
    total: int
    returncode: int
    checks: dict[str, bool] = field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""


def grade_fork_merge_workspace(
    workspace_dir: Path,
    refs: RepoRefs,
    *,
    timeout_s: int = 90,
) -> ForkMergeGradeReport:
    with tempfile.TemporaryDirectory(prefix="fork_merge_grade_") as tmp_grade:
        xml_path = Path(tmp_grade) / "junit.xml"
        env = dict(os.environ)
        env["FORK_MERGE_WORKSPACE"] = str(workspace_dir.resolve())
        env["FORK_MERGE_UPSTREAM_SHA"] = refs.upstream_sha
        env["FORK_MERGE_MAIN_SHA"] = refs.main_sha
        env["PYTHONPATH"] = str(workspace_dir.resolve())

        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                str(HIDDEN_TEST_FILE),
                f"--junitxml={xml_path}",
                "-q",
                "--no-header",
            ],
            cwd=str(GIT_WORKFLOW_ROOT / "tests_hidden"),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        checks: dict[str, bool] = {}
        if xml_path.is_file():
            tree = ET.parse(xml_path)
            for tc in tree.findall(".//testcase"):
                cname = f"{tc.attrib.get('classname', '')}::{tc.attrib.get('name', '')}"
                failed = (
                    tc.find("failure") is not None
                    or tc.find("error") is not None
                    or tc.find("skipped") is not None
                )
                checks[cname] = not failed
        passed = sum(1 for ok in checks.values() if ok)
        total = len(checks)
        return ForkMergeGradeReport(
            passed=passed,
            total=total,
            returncode=proc.returncode,
            checks=checks,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )


def validate_git_workflow() -> tuple[bool, list[str]]:
    with tempfile.TemporaryDirectory(prefix="fork_merge_val_") as tmp_root:
        tmp = Path(tmp_root)
        repo_a = tmp / "repo_a"
        repo_b = tmp / "repo_b"
        refs_a = generate_fork_repo(repo_a)
        refs_b = generate_fork_repo(repo_b)
        if refs_a != refs_b:
            return False, [f"Determinism check failed: {refs_a} != {refs_b}"]

        pre_rep = grade_fork_merge_workspace(repo_a, refs_a)
        if pre_rep.returncode == 0 or pre_rep.passed == pre_rep.total:
            return False, ["FAIL_TO_PASS violation: pre-merge main unexpectedly passed all checks"]

        apply_gold_merge(repo_a)
        gold_rep = grade_fork_merge_workspace(repo_a, refs_a)
        if gold_rep.returncode != 0 or gold_rep.passed != 10 or gold_rep.total != 10:
            return False, [
                f"Gold merge failed: {gold_rep.passed}/{gold_rep.total}\n{gold_rep.stdout}\n{gold_rep.stderr}"
            ]

    return True, ["git_workflow validated: determinism OK, pre-merge FAIL, gold merge 10/10 green"]


@dataclass
class ForkMergeConflictCase:
    max_steps: int = 80
    wall_timeout_s: float = 1800.0
    track: str = "git_workflow"
    case_id: str = "fork_merge_conflict"
    description: str = "Resolve real 3-way git merge conflict with upstream/v2.1 preserving fork features and FORK.md policy (10 checks)"

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        with tempfile.TemporaryDirectory(prefix="fork_merge_ws_") as tmp_root:
            ws = Path(tmp_root) / "relaykit"
            refs = generate_fork_repo(ws)

            tdir_raw = ctx.extra.get("transcripts_dir")
            t_abs: Path | None = None
            t_rel: str | None = None
            if tdir_raw:
                tdir = Path(str(tdir_raw))
                fname = f"{self.case_id}_r{ctx.repeat}.jsonl"
                t_abs = tdir / fname
                if t_abs.exists():
                    t_abs.unlink()
                t_rel = f"transcripts/{fname}"

            sandbox = CodingSandbox(ws, python_executable=sys.executable)
            try:
                loop_res = run_code_loop(
                    client=client,
                    sandbox=sandbox,
                    system_prompt=FORK_MERGE_SYSTEM_PROMPT,
                    user_prompt=FORK_MERGE_USER_PROMPT,
                    max_steps=int(ctx.extra.get("max_steps", self.max_steps)),
                    wall_timeout_s=float(ctx.extra.get("wall_timeout_s", self.wall_timeout_s)),
                    temperature=ctx.temperature,
                    seed=ctx.seed,
                    extra_body=ctx.extra.get("extra_body"),
                    transcript_path=t_abs,
                    transcript_context={"case_id": self.case_id},
                )
            finally:
                sandbox.close()

            if loop_res.stop_reason == "infra_error":
                return CaseResult(
                    track=self.track,
                    track_version=TRACK_VERSIONS["git_workflow"],
                    case_id=self.case_id,
                    repeat=ctx.repeat,
                    seed=ctx.seed,
                    status="infra_error",
                    passed=False,
                    score=0.0,
                    steps=loop_res.steps,
                    stop_reason="infra_error",
                    completed_cleanly=False,
                    transcript_path=t_rel,
                    edit_apply_errors=loop_res.edit_apply_errors,
                    edit_apply_attempts=loop_res.edit_apply_attempts,
                    telemetry=loop_res.telemetry,
                    error=loop_res.infra_error,
                )

            grade = grade_fork_merge_workspace(ws, refs)
            completed_cleanly = loop_res.stop_reason == "completed"
            checks_all_green = grade.total == 10 and grade.passed == 10 and grade.returncode == 0
            passed_strict = checks_all_green and completed_cleanly
            score = (grade.passed / grade.total) if grade.total else 0.0

            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["git_workflow"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="pass" if passed_strict else "fail",
                passed=passed_strict,
                score=score,
                checks_passed=grade.passed,
                checks_total=grade.total or 10,
                edit_apply_errors=loop_res.edit_apply_errors,
                edit_apply_attempts=loop_res.edit_apply_attempts,
                steps=loop_res.steps,
                stop_reason=loop_res.stop_reason,
                completed_cleanly=completed_cleanly,
                transcript_path=t_rel,
                telemetry=loop_res.telemetry,
                details={
                    "stop_reason": loop_res.stop_reason,
                    "completed_cleanly": completed_cleanly,
                    "checks_all_green": checks_all_green,
                    "checks": grade.checks,
                },
            )


def build_git_workflow_cases() -> list[ForkMergeConflictCase]:
    return [ForkMergeConflictCase()]
