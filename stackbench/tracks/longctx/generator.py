from __future__ import annotations

import math
import random
import re
from typing import Any

_TOKEN_CHUNK_RE = re.compile(r"[A-Za-z]+|\d{1,3}|[^\sA-Za-z\d]|\n")

_AUTHORS = (
    "Sam",
    "Jordan",
    "Riley",
    "Taylor",
    "Morgan",
    "Casey",
    "Quinn",
    "Avery",
    "Devon",
    "Nadia",
)
_TEAMS = (
    "platform operations",
    "data ingestion",
    "storage engineering",
    "edge routing",
    "release engineering",
    "reliability engineering",
    "payments infrastructure",
    "search indexing",
)
_PROSE_PARAGRAPHS = (
    "During the morning standup, {author} from {team} reported that overnight compaction jobs finished within the planned maintenance window and left plenty of disk headroom across the regional replicas.",
    "{author} walked through the staging smoke checks for {team} after rotating the read-only service credentials. Every downstream consumer reconnected cleanly without triggering retry storms or stale cache entries.",
    "Notes from {team} weekly triage: {author} adjusted the alert debounce interval from thirty seconds to forty five seconds so brief collector hiccups no longer page the secondary responder unnecessarily.",
    "{author} reviewed the replication lag charts with {team} following the index rebuild. Steady state lag stayed comfortably under the latency budget even while archival snapshots streamed to cold object storage.",
    "In the afternoon handoff, {author} confirmed that the container base image digests for {team} match the pinned lockfile and that no unexpected package drift appeared in the nightly verification build.",
    "{author} checked the dead letter replay queue for {team} and cleared a handful of malformed webhook payloads from last week's partner schema rollout. Throughput returned to normal immediately afterward.",
    "Summary from {team} capacity review: {author} measured peak memory and disk throughput under synthetic replay load and noted that horizontal scaling headroom remains comfortable through the end of the quarter.",
    "{author} audited the backup restore drill for {team} in an isolated staging environment. All table checksums matched the source manifest and query latency matched baseline expectations.",
    "Follow up from {author} in {team}: the nightly Parquet export completed cleanly after pruning empty partition folders, and downstream analytics jobs picked up the new snapshot on schedule.",
    "{author} documented the updated escalation checklist for {team} so incoming on-call engineers have direct links to the health endpoints, log filters, and rollback playbooks.",
)
_CODE_EXCERPTS = (
    (
        "Snippet reviewed by {author} ({team}):\n"
        "```python\n"
        "def compute_window_stats(samples: list[float], limit: float) -> dict[str, float]:\n"
        "    if not samples:\n"
        "        return {{'count': 0.0, 'above_limit': 0.0, 'mean': 0.0}}\n"
        "    ordered = sorted(samples)\n"
        "    exceeded = sum(1 for value in ordered if value > limit)\n"
        "    return {{'count': float(len(ordered)), 'above_limit': float(exceeded), 'mean': sum(ordered) / len(ordered)}}\n"
        "```"
    ),
    (
        "Config note from {author} ({team}):\n"
        "```yaml\n"
        "service_defaults:\n"
        "  health_check_interval_seconds: 15\n"
        "  graceful_shutdown_seconds: 30\n"
        "  max_inflight_requests: 250\n"
        "  log_level: info\n"
        "```"
    ),
)


def estimate_bpe_tokens(text: str) -> int:
    """Calibrated BPE token estimate (within ~10% of cl100k/o200k/Qwen/DeepSeek tokenizers)."""
    if not text:
        return 0
    total = 0
    for m in _TOKEN_CHUNK_RE.finditer(text):
        tok = m.group(0)
        if tok == "\n":
            total += 1
        elif tok.isalpha():
            n = len(tok)
            total += 1 if n <= 9 else math.ceil(n / 6.0)
        else:
            total += 1
    return max(1, total)


def estimate_messages_bpe_tokens(messages: list[dict[str, Any]]) -> int:
    total = 0
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, str):
            total += estimate_bpe_tokens(content) + 4
        else:
            total += 4
    return total


def build_longctx_history(
    *,
    target_tokens: int,
    seed: int,
    needles: list[tuple[float, str, str]],
    include_code_filler: bool = False,
) -> list[dict[str, Any]]:
    """Build realistic multi-turn engineering/ops threads sized closely to target_tokens.

    Needles are tuples of (fraction_in_0_to_1, natural_speaker_or_source, text) woven
    directly into the conversation without neon marker tags.
    """
    rng = random.Random(seed)
    budget = max(250, int(target_tokens))
    sorted_needles = sorted(needles, key=lambda x: x[0])

    n_segments = 20 if budget >= 4000 else 8
    per_turn_overhead = 18
    needle_tokens = sum(estimate_bpe_tokens(f"{src}: {txt}" if src else txt) for _, src, txt in sorted_needles)
    usable_budget = max(120, budget - n_segments * per_turn_overhead - needle_tokens)
    tokens_per_seg = max(20, usable_budget // n_segments)

    messages: list[dict[str, Any]] = []
    needle_idx = 0
    emitted_filler_tokens = 0
    day_num = 1

    for seg in range(n_segments):
        seg_parts: list[str] = [f"Operations log day {day_num}, update {seg + 1}:"]
        seg_filler = 0
        if seg % 3 == 2:
            day_num += 1

        while seg_filler < tokens_per_seg:
            frac = emitted_filler_tokens / float(usable_budget)
            while needle_idx < len(sorted_needles) and frac >= sorted_needles[needle_idx][0]:
                _pos, source, text = sorted_needles[needle_idx]
                entry = f"{source}: {text}" if source else text
                seg_parts.append(entry)
                needle_idx += 1

            author = _AUTHORS[rng.randrange(len(_AUTHORS))]
            team = _TEAMS[rng.randrange(len(_TEAMS))]
            if include_code_filler and rng.random() < 0.25:
                template = _CODE_EXCERPTS[rng.randrange(len(_CODE_EXCERPTS))]
            else:
                template = _PROSE_PARAGRAPHS[rng.randrange(len(_PROSE_PARAGRAPHS))]
            para = template.format(author=author, team=team)
            ptoks = estimate_bpe_tokens(para)
            seg_parts.append(para)
            seg_filler += ptoks
            emitted_filler_tokens += ptoks

        if seg == n_segments - 1:
            while needle_idx < len(sorted_needles):
                _pos, source, text = sorted_needles[needle_idx]
                entry = f"{source}: {text}" if source else text
                seg_parts.append(entry)
                needle_idx += 1

        messages.append({"role": "user", "content": "\n\n".join(seg_parts)})
        messages.append(
            {
                "role": "assistant",
                "content": f"Noted operations update {seg + 1}.",
            }
        )

    return messages
