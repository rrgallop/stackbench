from __future__ import annotations

import random
from typing import Any

_FILLER_SERVICES = (
    "ingest-worker",
    "ledger-sync",
    "cache-proxy",
    "query-router",
    "blob-compactor",
    "alert-relay",
    "schema-guard",
    "metrics-sink",
)
_FILLER_AUTHORS = ("sam", "jordan", "riley", "taylor", "morgan", "casey", "quinn")
_FILLER_NOTES = (
    "Checked queue latency across shards and confirmed p99 stayed below threshold.",
    "Reviewed nightly compaction manifest; zero checksum mismatches reported.",
    "Rotated staging read-only credentials and verified smoke suite passed.",
    "Updated dashboard alert debounce window from 30s to 45s to cut alert chatter.",
    "Confirmed replication lag remained under 120ms during peak batch backfill.",
    "Verified snapshot retention sweep left weekly archival anchors untouched.",
    "Audited container image digests against lockfile before next maintenance window.",
    "Measured disk IOPS headroom during index rebuild; no throttling observed.",
)


def build_longctx_history(
    *,
    target_tokens: int,
    seed: int,
    needles: list[tuple[float, str, str]],
) -> list[dict[str, Any]]:
    """Build multi-turn ops/engineering thread sized to ~target_tokens with needles placed at relative fractions."""
    rng = random.Random(seed)
    target_chars = max(800, target_tokens * 4)
    sorted_needles = sorted(needles, key=lambda x: x[0])

    # Estimate line count (~140 chars per filler log line) and split into 20 multi-turn segments.
    n_segments = 20
    chars_per_seg = max(80, target_chars // n_segments)
    messages: list[dict[str, Any]] = []
    needle_idx = 0
    emitted_chars = 0
    seq = 1

    for seg in range(n_segments):
        seg_lines: list[str] = [f"=== Ops Thread Segment {seg + 1:02d}/{n_segments:02d} ==="]
        seg_chars = len(seg_lines[0])
        while seg_chars < chars_per_seg:
            frac = emitted_chars / float(target_chars)
            while needle_idx < len(sorted_needles) and frac >= sorted_needles[needle_idx][0]:
                _pos, role_tag, text = sorted_needles[needle_idx]
                seg_lines.append(f"[{role_tag}] {text}")
                seg_chars += len(text) + len(role_tag) + 4
                emitted_chars += len(text) + len(role_tag) + 4
                needle_idx += 1

            svc = _FILLER_SERVICES[rng.randrange(len(_FILLER_SERVICES))]
            author = _FILLER_AUTHORS[rng.randrange(len(_FILLER_AUTHORS))]
            note = _FILLER_NOTES[rng.randrange(len(_FILLER_NOTES))]
            line = (
                f"log#{seq:06d} svc={svc} author={author} "
                f"req_id={rng.getrandbits(32):08x} lat_ms={rng.randint(8, 320)} note={note}"
            )
            seg_lines.append(line)
            seg_chars += len(line) + 1
            emitted_chars += len(line) + 1
            seq += 1

        messages.append({"role": "user", "content": "\n".join(seg_lines)})
        messages.append(
            {
                "role": "assistant",
                "content": f"Acknowledged ops segment {seg + 1:02d} ({len(seg_lines) - 1} entries recorded).",
            }
        )

    # Emit any trailing needles that sit near the end.
    if needle_idx < len(sorted_needles):
        tail_lines = [f"[{role_tag}] {text}" for _p, role_tag, text in sorted_needles[needle_idx:]]
        messages.append({"role": "user", "content": "\n".join(tail_lines)})
        messages.append({"role": "assistant", "content": "Acknowledged final thread notes."})

    return messages
