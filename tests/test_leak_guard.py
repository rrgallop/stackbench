from __future__ import annotations

from pathlib import Path

from stackbench.schema import find_leak_violations

_SKIP_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "results",
    "dist",
    "build",
}
_TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".csv",
    ".sh",
}


def test_repo_has_zero_metadata_or_secret_leaks() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    findings: list[str] = []
    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in _TEXT_SUFFIXES and path.name not in {"Makefile", "LICENSE"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        violations = find_leak_violations(text)
        if violations:
            rel = path.relative_to(repo_root)
            findings.append(f"{rel}: {', '.join(violations)}")

    assert findings == [], f"Leak-guard violations detected: {findings}"
