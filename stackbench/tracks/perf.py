from __future__ import annotations

import random
import statistics
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from stackbench import TRACK_VERSIONS
from stackbench.client import InfraError, OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.schema import CaseResult
from stackbench.tracks.longctx.generator import estimate_bpe_tokens
from stackbench.transcripts import append_transcript_record, resolve_transcript_path

FAST_CONTEXTS = [8_192, 32_768, 65_536]
FULL_CONTEXTS = [8_192, 16_384, 32_768, 65_536, 131_072, 262_144]

FAST_CONCURRENCIES = [1, 4]
FULL_CONCURRENCIES = [1, 2, 4, 8]

_COMPONENTS = (
    "ingress",
    "scheduler",
    "kv-router",
    "planner",
    "storage",
    "indexer",
    "verifier",
    "ledger",
    "telemetry",
    "gateway",
)
_REGIONS = ("us-west", "us-east", "eu-central", "ap-south", "ca-central")
_EVENTS = (
    "checkpoint_flushed",
    "queue_rebalanced",
    "shard_compacted",
    "batch_committed",
    "lease_renewed",
    "snapshot_verified",
    "cache_evicted",
    "metrics_sampled",
)

DECODE_PROMPTS: dict[str, str] = {
    "prose": (
        "Explain how paged attention and continuous batching work together in an LLM serving engine. "
        "Cover physical KV block allocation, preemption or recomputation under memory pressure, "
        "chunked prefill trade-offs between TTFT and inter-token latency, and prefix caching."
    ),
    "code": (
        "Write a self-contained Python 3.11 module implementing a thread-safe LRU cache with "
        "per-entry TTL expiration, background or lazy pruning, hit/miss statistics, and a small "
        "set of assertions exercising eviction order, expiration, and concurrent updates."
    ),
}


def generate_nonrepeating_prefix(
    target_tokens: int,
    seed: int,
    nonce: str,
    *,
    start_seq: int = 1,
) -> str:
    """Build deterministic non-repeating prose log text calibrated to ~target_tokens."""
    rng = random.Random(seed)
    budget = max(64, int(target_tokens) - 32)
    chunks: list[str] = [f"Session nonce {nonce} targeting {target_tokens} tokens.\n"]
    total_tokens = estimate_bpe_tokens(chunks[0])
    seq = max(1, int(start_seq))
    while total_tokens < budget:
        comp = _COMPONENTS[rng.randrange(len(_COMPONENTS))]
        reg = _REGIONS[rng.randrange(len(_REGIONS))]
        ev = _EVENTS[rng.randrange(len(_EVENTS))]
        lat_ms = rng.randint(12, 950)
        q_depth = rng.randint(1, 512)
        line = (
            f"Record {seq} from {reg} service {comp} reported {ev.replace('_', ' ')} "
            f"with median latency {lat_ms} ms and queue depth {q_depth} during routine verification.\n"
        )
        chunks.append(line)
        total_tokens += estimate_bpe_tokens(line)
        seq += 1
    return "".join(chunks)


def _format_k(tokens: int) -> str:
    if tokens >= 1024 and tokens % 1024 == 0:
        return f"{tokens // 1024}k"
    return str(tokens)


@dataclass
class PrefillCurveCase:
    target_tokens: int
    track: str = "perf"
    case_id: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        label = _format_k(self.target_tokens)
        if not self.case_id:
            self.case_id = f"prefill_{label}"
        if not self.description:
            self.description = (
                f"Cold and warm-prefix prefill TTFT/tok/s probe at ~{label} tokens"
            )

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        context_window = int(ctx.extra.get("context_window") or 0)
        if context_window <= 0:
            context_window = client.get_model_context_window()
        if context_window > 0 and self.target_tokens > int(0.92 * context_window):
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["perf"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="skipped",
                passed=False,
                score=0.0,
                steps=0,
                error="exceeds_context_window",
                details={
                    "kind": "prefill",
                    "target_tokens": self.target_tokens,
                    "context_window": context_window,
                },
            )

        nonce = uuid.uuid4().hex[:12]
        extra_body = ctx.extra.get("perf_extra_body")
        t_abs, t_rel = resolve_transcript_path(ctx, self.track, self.case_id)

        scaled_target = self.target_tokens
        if self.target_tokens >= 4096:
            cal_prefix = generate_nonrepeating_prefix(
                2048,
                seed=900_000 + self.target_tokens + ctx.repeat,
                nonce=f"cal-{nonce}",
                start_seq=max(1, (self.target_tokens // 30) // 2),
            )
            cal_messages = [
                {"role": "system", "content": "Follow the final instruction briefly."},
                {
                    "role": "user",
                    "content": f"{cal_prefix}\nFinal instruction: reply with the single word OK.",
                },
            ]
            try:
                cal_resp = client.chat(
                    cal_messages,
                    temperature=0.0,
                    max_tokens=1,
                    seed=ctx.seed,
                    extra_body=extra_body,
                )
            except InfraError as exc:
                err_msg = f"{exc.error_type}: {exc}"
                append_transcript_record(
                    t_abs,
                    {
                        "event": "grade",
                        "track": self.track,
                        "case_id": self.case_id,
                        "repeat": ctx.repeat,
                        "passed": False,
                        "stop_reason": "infra_error",
                        "failure_reasons": ["infra_error"],
                        "error": err_msg,
                    },
                )
                return CaseResult(
                    track=self.track,
                    track_version=TRACK_VERSIONS["perf"],
                    case_id=self.case_id,
                    repeat=ctx.repeat,
                    seed=ctx.seed,
                    status="infra_error",
                    passed=False,
                    score=0.0,
                    steps=0,
                    transcript_path=t_rel,
                    error=err_msg,
                )
            cal_actual = cal_resp.telemetry.prompt_tokens
            cal_est = estimate_bpe_tokens(cal_prefix)
            if (
                cal_actual is not None
                and cal_actual > 0
                and cal_est > 0
                and not cal_resp.telemetry.usage_estimated
            ):
                ratio = max(0.5, min(3.0, cal_actual / cal_est))
                desired_tokens = self.target_tokens
                if context_window > 0:
                    desired_tokens = min(desired_tokens, max(64, context_window - 2048))
                scaled_target = max(64, int(desired_tokens / ratio))

        prefix = generate_nonrepeating_prefix(
            scaled_target,
            seed=10_000 + self.target_tokens + ctx.repeat,
            nonce=nonce,
        )

        cold_messages = [
            {"role": "system", "content": "Follow the final instruction briefly."},
            {
                "role": "user",
                "content": f"{prefix}\nFinal instruction: reply with the single word OK.",
            },
        ]
        warm_messages = [
            {"role": "system", "content": "Follow the final instruction briefly."},
            {
                "role": "user",
                "content": f"{prefix}\nFinal instruction: reply with the single word READY.",
            },
        ]
        decode_instruction = (
            "Final instruction: write a detailed technical summary of the preceding log records, "
            "covering key components, regions, latency patterns, queue depths, and event types."
        )
        decode_messages = [
            {"role": "system", "content": "Follow the final instruction briefly."},
            {
                "role": "user",
                "content": f"{prefix}\n{decode_instruction}",
            },
        ]

        append_transcript_record(
            t_abs,
            {
                "event": "start",
                "track": self.track,
                "case_id": self.case_id,
                "repeat": ctx.repeat,
                "kind": "prefill",
                "target_tokens": self.target_tokens,
                "system_prompt": "Follow the final instruction briefly.",
                "user_turns": [
                    f"[prefill prefix ~{self.target_tokens} tok, chars={len(prefix)}] Final instruction: reply with the single word OK.",
                    f"[prefill prefix ~{self.target_tokens} tok, chars={len(prefix)}] Final instruction: reply with the single word READY.",
                    f"[prefill prefix ~{self.target_tokens} tok, chars={len(prefix)}] {decode_instruction}",
                ],
            },
        )
        try:
            cold_resp = client.chat(
                cold_messages,
                temperature=0.0,
                max_tokens=16,
                seed=ctx.seed,
                extra_body=extra_body,
            )
            warm_resp = client.chat(
                warm_messages,
                temperature=0.0,
                max_tokens=16,
                seed=ctx.seed,
                extra_body=extra_body,
            )
            decode_resp = client.chat(
                decode_messages,
                temperature=0.0,
                max_tokens=256,
                seed=ctx.seed,
                extra_body=extra_body,
            )
        except InfraError as exc:
            err_msg = f"{exc.error_type}: {exc}"
            append_transcript_record(
                t_abs,
                {
                    "event": "grade",
                    "track": self.track,
                    "case_id": self.case_id,
                    "repeat": ctx.repeat,
                    "passed": False,
                    "stop_reason": "infra_error",
                    "failure_reasons": ["infra_error"],
                    "error": err_msg,
                },
            )
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["perf"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="infra_error",
                passed=False,
                score=0.0,
                steps=0,
                transcript_path=t_rel,
                error=err_msg,
            )

        cold_ttft = cold_resp.telemetry.ttft_s
        warm_ttft = warm_resp.telemetry.ttft_s
        cache_speedup = (
            (cold_ttft / warm_ttft)
            if (cold_ttft is not None and warm_ttft is not None and warm_ttft > 1e-6)
            else None
        )

        for idx, (phase, resp) in enumerate(
            (("cold", cold_resp), ("warm", warm_resp), ("decode", decode_resp)),
            start=1,
        ):
            append_transcript_record(
                t_abs,
                {
                    "event": "step",
                    "track": self.track,
                    "case_id": self.case_id,
                    "repeat": ctx.repeat,
                    "step": idx,
                    "phase": phase,
                    "assistant_text": resp.content,
                    "reasoning": resp.reasoning,
                    "finish_reason": resp.telemetry.finish_reason,
                    "telemetry": resp.telemetry.to_dict(),
                },
            )
        details = {
            "kind": "prefill",
            "target_tokens": self.target_tokens,
            "actual_prompt_tokens": cold_resp.telemetry.prompt_tokens,
            "cold_ttft_s": cold_ttft,
            "cold_prefill_tok_s": cold_resp.telemetry.prefill_tok_s,
            "warm_ttft_s": warm_ttft,
            "warm_prefill_tok_s": warm_resp.telemetry.prefill_tok_s,
            "cache_speedup": cache_speedup,
            "depth_decode_tok_s": decode_resp.telemetry.decode_tok_s,
            "depth_decode_tokens": decode_resp.telemetry.completion_tokens,
            "depth_decode_ttft_s": decode_resp.telemetry.ttft_s,
            "usage_estimated": cold_resp.telemetry.usage_estimated,
        }
        append_transcript_record(
            t_abs,
            {
                "event": "grade",
                "track": self.track,
                "case_id": self.case_id,
                "repeat": ctx.repeat,
                "passed": True,
                "stop_reason": "completed",
                "failure_reasons": [],
                "details": details,
            },
        )

        tel = cold_resp.telemetry.to_dict()
        if decode_resp.telemetry.decode_tok_s is not None:
            tel["decode_tok_s"] = decode_resp.telemetry.decode_tok_s
        return CaseResult(
            track=self.track,
            track_version=TRACK_VERSIONS["perf"],
            case_id=self.case_id,
            repeat=ctx.repeat,
            seed=ctx.seed,
            status="pass",
            passed=True,
            score=1.0,
            checks_passed=1,
            checks_total=1,
            steps=3,
            transcript_path=t_rel,
            telemetry=tel,
            details=details,
        )


@dataclass
class DecodeConcurrencyCase:
    prompt_kind: str
    concurrency: int
    max_tokens: int = 400
    track: str = "perf"
    case_id: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if not self.case_id:
            self.case_id = f"decode_{self.prompt_kind}_c{self.concurrency}"
        if not self.description:
            self.description = (
                f"Decode throughput sweep ({self.prompt_kind}, concurrency={self.concurrency}, max_tokens={self.max_tokens})"
            )

    def run(self, client: OpenAICompatClient, ctx: RunContext) -> CaseResult:
        prompt = DECODE_PROMPTS[self.prompt_kind]
        extra_body = ctx.extra.get("perf_extra_body")
        t_abs, t_rel = resolve_transcript_path(ctx, self.track, self.case_id)
        append_transcript_record(
            t_abs,
            {
                "event": "start",
                "track": self.track,
                "case_id": self.case_id,
                "repeat": ctx.repeat,
                "kind": "decode",
                "prompt_kind": self.prompt_kind,
                "concurrency": self.concurrency,
                "max_tokens": self.max_tokens,
                "user_turns": [prompt],
            },
        )
        barrier = threading.Barrier(self.concurrency)
        errors: list[str] = []

        def _worker(idx: int) -> dict[str, Any] | None:
            messages = [
                {
                    "role": "user",
                    "content": f"[stream={idx} run={ctx.repeat}] {prompt}",
                }
            ]
            barrier.wait(timeout=30.0)
            try:
                resp = client.chat(
                    messages,
                    temperature=0.0,
                    max_tokens=self.max_tokens,
                    seed=ctx.seed,
                    extra_body=extra_body,
                )
            except InfraError as exc:
                errors.append(f"{exc.error_type}: {exc}")
                return None
            return {
                "stream": idx,
                "assistant_text": resp.content,
                "reasoning": resp.reasoning,
                "finish_reason": resp.telemetry.finish_reason,
                "telemetry": resp.telemetry.to_dict(),
            }

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futs = [pool.submit(_worker, i) for i in range(self.concurrency)]
            stream_recs = [f.result() for f in futs]
        wall_s = time.perf_counter() - t0

        valid_recs = [r for r in stream_recs if r is not None]
        for rec in valid_recs:
            append_transcript_record(
                t_abs,
                {
                    "event": "step",
                    "track": self.track,
                    "case_id": self.case_id,
                    "repeat": ctx.repeat,
                    "step": rec["stream"] + 1,
                    **rec,
                },
            )
        valid = [r["telemetry"] for r in valid_recs]
        if not valid or errors:
            err_msg = "; ".join(errors) or "no completed streams"
            append_transcript_record(
                t_abs,
                {
                    "event": "grade",
                    "track": self.track,
                    "case_id": self.case_id,
                    "repeat": ctx.repeat,
                    "passed": False,
                    "stop_reason": "infra_error",
                    "failure_reasons": ["infra_error"],
                    "error": err_msg,
                },
            )
            return CaseResult(
                track=self.track,
                track_version=TRACK_VERSIONS["perf"],
                case_id=self.case_id,
                repeat=ctx.repeat,
                seed=ctx.seed,
                status="infra_error",
                passed=False,
                score=0.0,
                steps=len(valid),
                transcript_path=t_rel,
                error=err_msg,
            )

        decode_rates = [
            float(t["decode_tok_s"]) for t in valid if isinstance(t.get("decode_tok_s"), (int, float))
        ]
        ttfts = [float(t["ttft_s"]) for t in valid if isinstance(t.get("ttft_s"), (int, float))]
        total_completion = sum(int(t.get("completion_tokens", 0)) for t in valid)
        total_prompt = sum(int(t.get("prompt_tokens", 0)) for t in valid)
        total_reasoning = sum(int(t.get("reasoning_tokens", 0)) for t in valid)
        aggregate_tok_s = (total_completion / wall_s) if wall_s > 1e-6 else None

        median_decode = statistics.median(decode_rates) if decode_rates else None
        median_ttft = statistics.median(ttfts) if ttfts else None

        details = {
            "kind": "decode",
            "prompt_kind": self.prompt_kind,
            "concurrency": self.concurrency,
            "max_tokens": self.max_tokens,
            "wall_s": wall_s,
            "per_stream_median_tok_s": median_decode,
            "per_stream_mean_tok_s": statistics.mean(decode_rates) if decode_rates else None,
            "aggregate_tok_s": aggregate_tok_s,
            "median_ttft_s": median_ttft,
        }
        append_transcript_record(
            t_abs,
            {
                "event": "grade",
                "track": self.track,
                "case_id": self.case_id,
                "repeat": ctx.repeat,
                "passed": True,
                "stop_reason": "completed",
                "failure_reasons": [],
                "details": details,
            },
        )

        return CaseResult(
            track=self.track,
            track_version=TRACK_VERSIONS["perf"],
            case_id=self.case_id,
            repeat=ctx.repeat,
            seed=ctx.seed,
            status="pass",
            passed=True,
            score=1.0,
            checks_passed=1,
            checks_total=1,
            steps=self.concurrency,
            transcript_path=t_rel,
            telemetry={
                "ttft_s": median_ttft,
                "total_s": wall_s,
                "decode_tok_s": median_decode,
                "prompt_tokens": total_prompt,
                "completion_tokens": total_completion,
                "reasoning_tokens": total_reasoning,
                "visible_tokens": max(0, total_completion - total_reasoning),
                "malformed_tool_args": 0,
                "markup_leaks": [],
            },
            details=details,
        )


def build_perf_cases(
    *,
    profile: str = "fast",
    contexts: list[int] | None = None,
    concurrencies: list[int] | None = None,
    max_tokens: int = 400,
) -> list[PrefillCurveCase | DecodeConcurrencyCase]:
    ctx_list = contexts if contexts is not None else (
        FULL_CONTEXTS if profile == "full" else FAST_CONTEXTS
    )
    conc_list = concurrencies if concurrencies is not None else (
        FULL_CONCURRENCIES if profile == "full" else FAST_CONCURRENCIES
    )

    cases: list[PrefillCurveCase | DecodeConcurrencyCase] = []
    for n_tok in ctx_list:
        cases.append(PrefillCurveCase(target_tokens=n_tok))
    for prompt_kind in ("prose", "code"):
        for conc in conc_list:
            cases.append(
                DecodeConcurrencyCase(
                    prompt_kind=prompt_kind,
                    concurrency=conc,
                    max_tokens=max_tokens,
                )
            )
    return cases
