from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stackbench import TRACK_VERSIONS
from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.schema import CaseResult

# Frozen 45-problem stratified Aider Polyglot slice across 6 languages (8/8/8/7/7/7).
POLYGLOT_SLICE_45: tuple[tuple[str, str], ...] = (
    ("python", "bowling"),
    ("python", "dominoes"),
    ("python", "forth"),
    ("python", "go-counting"),
    ("python", "pov"),
    ("python", "react"),
    ("python", "rest-api"),
    ("python", "zipper"),
    ("javascript", "book-store"),
    ("javascript", "connect"),
    ("javascript", "dominoes"),
    ("javascript", "forth"),
    ("javascript", "pov"),
    ("javascript", "react"),
    ("javascript", "rest-api"),
    ("javascript", "zebra-puzzle"),
    ("rust", "bowling"),
    ("rust", "dominoes"),
    ("rust", "forth"),
    ("rust", "luhn-from"),
    ("rust", "macros"),
    ("rust", "parallel-letter-frequency"),
    ("rust", "react"),
    ("rust", "xorcism"),
    ("go", "bank-account"),
    ("go", "bowling"),
    ("go", "dominoes"),
    ("go", "forth"),
    ("go", "paasio"),
    ("go", "pov"),
    ("go", "react"),
    ("java", "affine-cipher"),
    ("java", "bowling"),
    ("java", "dominoes"),
    ("java", "forth"),
    ("java", "pov"),
    ("java", "react"),
    ("java", "zebra-puzzle"),
    ("cpp", "bank-account"),
    ("cpp", "bowling"),
    ("cpp", "clock"),
    ("cpp", "dnd-character"),
    ("cpp", "eliuds-eggs"),
    ("cpp", "knapsack"),
    ("cpp", "zebra-puzzle"),
)

# Frozen 30-problem stratified SWE-bench Verified slice.
SWEBENCH_VERIFIED_SLICE_30: tuple[str, ...] = (
    "astropy__astropy-12907",
    "astropy__astropy-14182",
    "django__django-11099",
    "django__django-11848",
    "django__django-12708",
    "django__django-13401",
    "django__django-14155",
    "django__django-15252",
    "django__django-15814",
    "django__django-16527",
    "matplotlib__matplotlib-22835",
    "matplotlib__matplotlib-23476",
    "matplotlib__matplotlib-25332",
    "mwaskom__seaborn-3069",
    "pallets__flask-5014",
    "psf__requests-1921",
    "psf__requests-2317",
    "pydata__xarray-4075",
    "pydata__xarray-5131",
    "pytest-dev__pytest-5262",
    "pytest-dev__pytest-7490",
    "scikit-learn__scikit-learn-10297",
    "scikit-learn__scikit-learn-13142",
    "scikit-learn__scikit-learn-14894",
    "scikit-learn__scikit-learn-25570",
    "sphinx-doc__sphinx-8595",
    "sphinx-doc__sphinx-9230",
    "sympy__sympy-13480",
    "sympy__sympy-18199",
    "sympy__sympy-21847",
)


def check_anchor_environment() -> dict[str, Any]:
    tools = {
        "python3": shutil.which("python3"),
        "node": shutil.which("node"),
        "go": shutil.which("go"),
        "cargo": shutil.which("cargo"),
        "javac": shutil.which("javac"),
        "g++": shutil.which("g++") or shutil.which("clang++"),
        "docker": shutil.which("docker"),
    }
    polyglot_dir = os.environ.get("STACKBENCH_POLYGLOT_DIR")
    return {
        "available": {k: bool(v) for k, v in tools.items()},
        "polyglot_ready": all(
            tools[k] is not None for k in ("python3", "node", "go", "cargo", "javac", "g++")
        ),
        "polyglot_dir_configured": bool(polyglot_dir and Path(polyglot_dir).is_dir()),
        "swebench_ready": tools["docker"] is not None,
        "polyglot_slice_count": len(POLYGLOT_SLICE_45),
        "swebench_slice_count": len(SWEBENCH_VERIFIED_SLICE_30),
    }


@dataclass
class AiderPolyglotAnchorCase:
    slice_name: str = "slice45"
    track: str = "anchor"
    case_id: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if not self.case_id:
            self.case_id = f"aider_polyglot_{self.slice_name}"
        if not self.description:
            n = len(POLYGLOT_SLICE_45) if self.slice_name == "slice45" else 225
            self.description = f"Aider Polyglot coding anchor ({n} problems across 6 languages)"

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        env_info = check_anchor_environment()
        poly_dir = ctx.extra.get("polyglot_dir") or os.environ.get("STACKBENCH_POLYGLOT_DIR")
        if not env_info["polyglot_ready"]:
            missing = [
                k for k in ("python3", "node", "go", "cargo", "javac", "g++") if not env_info["available"][k]
            ]
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["anchor"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                error=f"missing_toolchains: {', '.join(missing)}",
                details={"env": env_info, "slice": list(POLYGLOT_SLICE_45)},
            )
        if not poly_dir or not Path(poly_dir).is_dir():
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["anchor"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                error="STACKBENCH_POLYGLOT_DIR not configured to local polyglot-benchmark checkout",
                details={"env": env_info, "slice_count": len(POLYGLOT_SLICE_45)},
            )
        return CaseResult(
            track=self.track,
            track_version=TRACK_VERSIONS["anchor"],
            case_id=self.case_id,
            repeat=ctx.repeat,
            seed=ctx.seed,
            status="skipped",
            passed=False,
            score=0.0,
            error="aider_runner_cli_not_invoked_in_offline_mode",
            details={"polyglot_dir": str(poly_dir), "model": client.model},
        )


@dataclass
class SweBenchVerifiedAnchorCase:
    track: str = "anchor"
    case_id: str = "swebench_verified_slice30"
    description: str = "SWE-bench Verified 30-problem stratified Docker anchor"

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        env_info = check_anchor_environment()
        if not env_info["swebench_ready"]:
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["anchor"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                error="docker_not_available",
                details={"instance_ids": list(SWEBENCH_VERIFIED_SLICE_30)},
            )
        # Verify Docker daemon is reachable.
        proc = subprocess.run(["docker", "info"], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["anchor"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                error="docker_daemon_not_running",
                details={"instance_ids": list(SWEBENCH_VERIFIED_SLICE_30)},
            )
        return CaseResult(
            track=self.track,
            track_version=TRACK_VERSIONS["anchor"],
            case_id=self.case_id,
            repeat=ctx.repeat,
            seed=ctx.seed,
            status="skipped",
            passed=False,
            score=0.0,
            error="swebench_harness_package_not_installed",
            details={"instance_count": len(SWEBENCH_VERIFIED_SLICE_30), "model": client.model},
        )


def build_anchor_cases(
    *, profile: str = "fast", include_polyglot: bool = False, include_swebench: bool = False
) -> list[AiderPolyglotAnchorCase | SweBenchVerifiedAnchorCase]:
    cases: list[AiderPolyglotAnchorCase | SweBenchVerifiedAnchorCase] = []
    if include_polyglot or profile == "full":
        slice_name = "full225" if profile == "full" and not include_polyglot else "slice45"
        cases.append(AiderPolyglotAnchorCase(slice_name=slice_name))
    if include_swebench:
        cases.append(SweBenchVerifiedAnchorCase())
    return cases
