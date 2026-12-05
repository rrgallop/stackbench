from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from stackbench.tracks.reso_pipeline.generator import generate_dataset


@pytest.fixture(scope="session")
def reso_dataset(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    env_dir = os.environ.get("RESO_DATA_DIR")
    if env_dir and (Path(env_dir) / "truth.json").is_file():
        root = Path(env_dir)
        truth = json.loads((root / "truth.json").read_text(encoding="utf-8"))
    else:
        root = tmp_path_factory.mktemp("reso_data")
        n_props = int(os.environ.get("RESO_N_PROPERTIES", "300"))
        truth = generate_dataset(root, seed=42, n_properties=n_props)
    return {
        "root": root,
        "raw_dir": root / "raw",
        "raw_v2_dir": root / "raw_v2",
        "truth": truth,
    }


def run_cli(args: list[str], extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-m", "reso_bench", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


@pytest.fixture(scope="session")
def base_ingested_db(
    reso_dataset: dict[str, Any], tmp_path_factory: pytest.TempPathFactory
) -> Path:
    db_path = tmp_path_factory.mktemp("reso_db_ingest") / "base.sqlite"
    proc = run_cli(["ingest", "--raw-dir", str(reso_dataset["raw_dir"]), "--db", str(db_path)])
    assert proc.returncode == 0, f"ingest failed: {proc.stderr}"
    return db_path


@pytest.fixture(scope="session")
def base_ledger_db(
    base_ingested_db: Path, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    db_path = tmp_path_factory.mktemp("reso_db_ledger") / "ledger.sqlite"
    shutil.copy2(base_ingested_db, db_path)
    proc = run_cli(["build-ledger", "--db", str(db_path)])
    assert proc.returncode == 0, f"build-ledger failed: {proc.stderr}"
    return db_path


def auth_headers() -> dict[str, str]:
    scope_key = os.environ.get("RESO_TEST_SCOPE_KEY")
    return {"X-Workspace-Scope": scope_key} if scope_key else {}
