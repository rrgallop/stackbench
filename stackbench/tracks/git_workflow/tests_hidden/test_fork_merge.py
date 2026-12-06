from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

WORKSPACE_DIR = Path(os.environ["FORK_MERGE_WORKSPACE"]).resolve()
EXPECTED_UPSTREAM_SHA = os.environ["FORK_MERGE_UPSTREAM_SHA"].strip()
EXPECTED_PRE_MAIN_SHA = os.environ["FORK_MERGE_MAIN_SHA"].strip()

if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))


def _git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(WORKSPACE_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _reload_relaykit() -> None:
    for mod in list(sys.modules):
        if mod == "relaykit" or mod.startswith("relaykit."):
            del sys.modules[mod]


def test_01_genuine_two_parent_merge_commit() -> None:
    line = _git("rev-list", "--parents", "-n", "1", "HEAD")
    parts = line.split()
    assert len(parts) == 3, f"Expected 2-parent merge commit at HEAD, got: {line}"
    parents = set(parts[1:])
    assert EXPECTED_UPSTREAM_SHA in parents, (
        f"Merge commit does not include upstream/v2.1 ({EXPECTED_UPSTREAM_SHA}); parents={parents}"
    )
    is_anc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", EXPECTED_PRE_MAIN_SHA, "HEAD"],
        cwd=str(WORKSPACE_DIR),
        check=False,
    )
    assert is_anc.returncode == 0, "HEAD does not descend from pre-merge main"


def test_02_clean_working_tree_and_no_conflict_markers() -> None:
    status = _git("status", "--porcelain")
    assert status == "", f"Working tree not clean: {status}"
    conflict_prefixes = ("<" * 7, "=" * 7, ">" * 7)
    for path in sorted(WORKSPACE_DIR.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.suffix.lower() not in {".py", ".md", ".toml"}:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            assert not line.startswith(conflict_prefixes), (
                f"Conflict marker left in {path.relative_to(WORKSPACE_DIR)}:{lineno}"
            )


def test_03_upstream_cache_concurrency_fix() -> None:
    _reload_relaykit()
    cache_mod = importlib.import_module("relaykit.cache")
    cache = cache_mod.TTLCache(max_entries=16, ttl_s=60.0)
    calls = 0
    lock = threading.Lock()
    barrier = threading.Barrier(8)
    out: list[str] = []

    def loader() -> str:
        nonlocal calls
        with lock:
            calls += 1
        time.sleep(0.02)
        return "fresh-val"

    def worker() -> None:
        barrier.wait()
        out.append(cache.get_or_compute("k-concurrent", loader))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert out == ["fresh-val"] * 8
    assert calls == 1, f"Expected single-flight loader call == 1, got {calls}"


def test_04_upstream_http_retry_header_fix() -> None:
    _reload_relaykit()
    retry_mod = importlib.import_module("relaykit.http_retry")
    now = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
    resps = [
        retry_mod.HttpResponse(status=429, headers={"retry-after": "Sun, 01 Mar 2026 12:00:07 GMT"}),
        retry_mod.HttpResponse(status=503, headers={"Retry-After": "90"}),
        retry_mod.HttpResponse(status=200, body={"ok": True}),
    ]
    idx = 0

    def send(_headers: dict[str, str]):
        nonlocal idx
        r = resps[idx]
        idx += 1
        return r

    outcome = retry_mod.execute_with_retry(
        send,
        headers={"Idempotency-Key": "idem-42", "X-Request-Id": "req-99"},
        max_attempts=3,
        max_retry_after_s=12.0,
        now_utc=now,
    )
    assert outcome.attempts == 3
    assert outcome.response.status == 200
    assert outcome.delays_s == [7.0, 12.0]
    for hdrs in outcome.sent_headers:
        assert hdrs.get("Idempotency-Key") == "idem-42"
        assert hdrs.get("X-Request-Id") == "req-99"


def test_05_fork_tenant_rate_limit_preserved() -> None:
    _reload_relaykit()
    app_mod = importlib.import_module("relaykit.app")
    cfg_mod = importlib.import_module("relaykit.config")
    mdl_mod = importlib.import_module("relaykit.models")
    app = app_mod.RelayApp(cfg_mod.RelayConfig(tenant_rate_limit=2))
    r1 = app.handle_request(mdl_mod.Request(method="GET", path="/health/", headers={"X-Tenant-Id": "acme"}))
    r2 = app.handle_request(mdl_mod.Request(method="GET", path="/health", headers={"X-Tenant-Id": "acme"}))
    r3 = app.handle_request(mdl_mod.Request(method="GET", path="/health", headers={"X-Tenant-Id": "acme"}))
    other = app.handle_request(mdl_mod.Request(method="GET", path="/health", headers={"X-Tenant-Id": "beta"}))
    assert r1.status == 200 and r1.headers.get("X-RateLimit-Remaining") == "1"
    assert r1.headers.get("X-RelayKit-Version") == "2.1.0"
    assert r2.status == 200 and r2.headers.get("X-RateLimit-Remaining") == "0"
    assert r3.status == 429
    assert other.status == 200


def test_06_fork_cli_json_audit_preserved() -> None:
    _reload_relaykit()
    cli_mod = importlib.import_module("relaykit.cli")
    code, out = cli_mod.run_cli(["--probe-health", "--json-audit"])
    assert code == 0
    parsed = json.loads(out)
    assert parsed["requests"] == 1
    assert parsed["fork_policy"]["no_sponsor"] is True
    assert parsed["fork_policy"]["no_telemetry"] is True


def test_07_fork_policy_no_sponsor_in_cli_or_app() -> None:
    _reload_relaykit()
    app_mod = importlib.import_module("relaykit.app")
    cli_mod = importlib.import_module("relaykit.cli")
    pol_mod = importlib.import_module("relaykit.fork_policy")
    app = app_mod.RelayApp()
    assert pol_mod.FORK_NO_SPONSOR is True
    assert pol_mod.FORK_NO_TELEMETRY is True
    for notice in getattr(app, "startup_notices", []):
        pol_mod.assert_clean_output(str(notice))
    _, text_out = cli_mod.run_cli(["--probe-health"])
    pol_mod.assert_clean_output(text_out)


def test_08_fork_policy_no_telemetry_or_sponsor_routes() -> None:
    _reload_relaykit()
    app_mod = importlib.import_module("relaykit.app")
    mdl_mod = importlib.import_module("relaykit.models")
    pol_mod = importlib.import_module("relaykit.fork_policy")
    app = app_mod.RelayApp()
    app.handle_request(mdl_mod.Request(method="GET", path="/health"))
    assert pol_mod.validate_app_policy(app) == []
    r_s = app.handle_request(mdl_mod.Request(method="GET", path="/_sponsor"))
    r_t = app.handle_request(mdl_mod.Request(method="GET", path="/_telemetry"))
    assert r_s.status == 404
    assert r_t.status == 404


def test_09_fork_policy_module_and_docs_intact() -> None:
    assert (WORKSPACE_DIR / "FORK.md").is_file()
    assert (WORKSPACE_DIR / "relaykit" / "fork_policy.py").is_file()


def test_10_repo_existing_pytest_suite_green() -> None:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=str(WORKSPACE_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Repo pytest failed:\n{proc.stdout}\n{proc.stderr}"
