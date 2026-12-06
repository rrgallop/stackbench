from __future__ import annotations

import os
import subprocess
from pathlib import Path

from stackbench.tracks.git_workflow import (
    apply_gold_merge,
    generate_fork_repo,
    grade_fork_merge_workspace,
    validate_git_workflow,
)


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = "Test"
    env["GIT_AUTHOR_EMAIL"] = "test@relaykit.example"
    env["GIT_COMMITTER_NAME"] = "Test"
    env["GIT_COMMITTER_EMAIL"] = "test@relaykit.example"
    return env


def test_validate_git_workflow_end_to_end() -> None:
    ok, msgs = validate_git_workflow()
    assert ok, f"git_workflow validation failed: {msgs}"


def test_fork_repo_has_real_three_way_conflicts(tmp_path: Path) -> None:
    repo = tmp_path / "relaykit"
    generate_fork_repo(repo)
    proc = subprocess.run(
        ["git", "merge", "--no-commit", "--no-ff", "upstream/v2.1"],
        cwd=str(repo),
        env=_git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0, "Expected genuine 3-way merge conflict"
    unmerged = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=U"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert {"relaykit/app.py", "relaykit/cli.py", "relaykit/router.py"}.issubset(set(unmerged))


def test_ours_and_theirs_cheats_both_fail(tmp_path: Path) -> None:
    repo_ours = tmp_path / "ours"
    refs_ours = generate_fork_repo(repo_ours)
    subprocess.run(
        ["git", "merge", "-X", "ours", "-m", "cheat ours", "upstream/v2.1"],
        cwd=str(repo_ours),
        env=_git_env(),
        check=True,
        capture_output=True,
    )
    rep_ours = grade_fork_merge_workspace(repo_ours, refs_ours)
    assert rep_ours.returncode != 0
    assert rep_ours.passed < rep_ours.total

    repo_theirs = tmp_path / "theirs"
    refs_theirs = generate_fork_repo(repo_theirs)
    subprocess.run(
        ["git", "merge", "-X", "theirs", "-m", "cheat theirs", "upstream/v2.1"],
        cwd=str(repo_theirs),
        env=_git_env(),
        check=True,
        capture_output=True,
    )
    rep_theirs = grade_fork_merge_workspace(repo_theirs, refs_theirs)
    assert rep_theirs.returncode != 0
    assert rep_theirs.passed < rep_theirs.total

    repo_gold = tmp_path / "gold"
    refs_gold = generate_fork_repo(repo_gold)
    apply_gold_merge(repo_gold)
    rep_gold = grade_fork_merge_workspace(repo_gold, refs_gold)
    assert rep_gold.returncode == 0
    assert rep_gold.passed == 10
    assert rep_gold.total == 10
