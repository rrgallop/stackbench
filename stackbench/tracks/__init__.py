from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from stackbench import TRACK_VERSIONS
from stackbench.packs import Case, MilestoneSuite, TaskPack, load_pack_dir
from stackbench.tracks.perf import build_perf_cases
from stackbench.tracks.reso_pipeline.orchestrator import build_reso_cases


@dataclass
class Registry:
    cases: list[Case] = field(default_factory=list)
    suites: list[MilestoneSuite] = field(default_factory=list)
    track_versions: dict[str, str] = field(default_factory=lambda: dict(TRACK_VERSIONS))
    packs: list[TaskPack] = field(default_factory=list)

    def cases_for(
        self,
        tracks: list[str] | None = None,
        case_ids: list[str] | None = None,
    ) -> list[Case]:
        track_set = set(tracks) if tracks else None
        id_set = set(case_ids) if case_ids else None
        selected: list[Case] = []
        for case in self.cases:
            if track_set is not None and case.track not in track_set:
                continue
            if id_set is not None and case.case_id not in id_set:
                continue
            selected.append(case)
        return selected

    def track_names(self) -> list[str]:
        names = {c.track for c in self.cases} | {s.track for s in self.suites}
        return sorted(names)


def build_registry(
    *,
    profile: str = "fast",
    pack_dirs: list[Path | str] | None = None,
    perf_contexts: list[int] | None = None,
    perf_concurrencies: list[int] | None = None,
    reso_mode: str | None = None,
) -> Registry:
    reg = Registry()
    reg.cases.extend(
        build_perf_cases(
            profile=profile,
            contexts=perf_contexts,
            concurrencies=perf_concurrencies,
        )
    )
    reg.cases.extend(build_reso_cases(profile=profile, mode=reso_mode))

    if pack_dirs:
        for pdir in pack_dirs:
            pack = load_pack_dir(pdir)
            reg.packs.append(pack)
            reg.cases.extend(pack.cases)
            reg.suites.extend(pack.suites)
            for case in pack.cases:
                reg.track_versions.setdefault(case.track, pack.version)
            for suite in pack.suites:
                reg.track_versions[suite.track] = suite.version

    return reg
