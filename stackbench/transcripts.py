from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from stackbench.packs import RunContext
from stackbench.schema import sanitize_obj

if TYPE_CHECKING:
    from stackbench.agents.chat_loop import ChatTranscript


def resolve_transcript_path(
    ctx: RunContext,
    track: str,
    case_id: str,
) -> tuple[Path | None, str | None]:
    tdir_raw = ctx.extra.get("transcripts_dir")
    if not tdir_raw:
        return None, None
    tdir = Path(str(tdir_raw))
    fname = f"{track}__{case_id}_r{ctx.repeat}.jsonl"
    abs_path = tdir / fname
    if abs_path.exists():
        abs_path.unlink()
    return abs_path, f"transcripts/{fname}"


def append_transcript_record(transcript_path: Path | None, record: dict[str, Any]) -> None:
    if transcript_path is None:
        return
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    with transcript_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(sanitize_obj(record), sort_keys=True, default=str) + "\n")
        fh.flush()


def write_chat_transcript(
    transcript_path: Path | None,
    *,
    track: str,
    case_id: str,
    repeat: int,
    system_prompt: str,
    user_turns: list[str],
    transcript: ChatTranscript,
    passed: bool | None = None,
    failure_reasons: list[str] | None = None,
    extra_meta: dict[str, Any] | None = None,
) -> None:
    if transcript_path is None:
        return
    header: dict[str, Any] = {
        "event": "start",
        "track": track,
        "case_id": case_id,
        "repeat": repeat,
        "system_prompt": system_prompt,
        "user_turns": list(user_turns),
        "initial_message_count": transcript.initial_message_count,
    }
    if extra_meta:
        header.update(extra_meta)
    append_transcript_record(transcript_path, header)

    for step in transcript.step_logs:
        append_transcript_record(
            transcript_path,
            {"event": "step", "track": track, "case_id": case_id, "repeat": repeat, **step},
        )

    append_transcript_record(
        transcript_path,
        {
            "event": "grade",
            "track": track,
            "case_id": case_id,
            "repeat": repeat,
            "passed": passed,
            "stop_reason": transcript.stop_reason,
            "failure_reasons": list(failure_reasons or []),
            "error": transcript.infra_error,
            "telemetry": transcript.telemetry,
        },
    )
