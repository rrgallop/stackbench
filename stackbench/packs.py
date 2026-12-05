from __future__ import annotations

import hashlib
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from stackbench.client import OpenAICompatClient
from stackbench.schema import CaseResult


@dataclass
class RunContext:
    repeat: int
    seed: int | None
    temperature: float | None = None
    profile: str = "custom"
    extra: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Case(Protocol):
    track: str
    case_id: str
    description: str

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult: ...


@runtime_checkable
class MilestoneSuite(Protocol):
    track: str
    version: str
    description: str

    def list_cases(self) -> list[str]: ...

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> list[CaseResult]: ...

    def validate(self) -> tuple[bool, list[str]]: ...


@dataclass
class FunctionCase:
    track: str
    case_id: str
    description: str
    track_version: str
    run_fn: Any
    grade_fn: Any | None = None

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        raw = self.run_fn(client, ctx)
        if isinstance(raw, CaseResult):
            return raw
        if self.grade_fn is None:
            raise TypeError(
                f"Case {self.track}/{self.case_id} returned {type(raw).__name__} without a grade_fn"
            )
        graded = self.grade_fn(raw, ctx)
        if not isinstance(graded, CaseResult):
            raise TypeError(
                f"Case {self.track}/{self.case_id} grade_fn must return CaseResult"
            )
        return graded


@dataclass
class TaskPack:
    name: str
    version: str
    description: str = ""
    cases: list[Case] = field(default_factory=list)
    suites: list[MilestoneSuite] = field(default_factory=list)
    validators: list[Any] = field(default_factory=list)


def load_pack_dir(pack_dir: Path | str) -> TaskPack:
    root = Path(pack_dir).resolve()
    pack_file = root / "pack.py"
    if not pack_file.is_file():
        raise FileNotFoundError(f"Pack entry point not found: {pack_file}")

    digest = hashlib.sha256(str(pack_file).encode("utf-8")).hexdigest()[:12]
    module_name = f"stackbench_ext_pack_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, pack_file)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to create import spec for {pack_file}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise

    loader = getattr(module, "load_pack", None)
    if not callable(loader):
        raise AttributeError(f"{pack_file} must export a callable load_pack() -> TaskPack")

    pack = loader()
    if not isinstance(pack, TaskPack):
        raise TypeError(f"{pack_file}: load_pack() must return a TaskPack, got {type(pack).__name__}")
    if not pack.name or not pack.version:
        raise ValueError(f"{pack_file}: TaskPack must define non-empty name and version")

    for case in pack.cases:
        if not isinstance(case, Case):
            raise TypeError(f"Pack {pack.name} contains invalid Case object: {case!r}")
    for suite in pack.suites:
        if not isinstance(suite, MilestoneSuite):
            raise TypeError(f"Pack {pack.name} contains invalid MilestoneSuite object: {suite!r}")

    return pack
