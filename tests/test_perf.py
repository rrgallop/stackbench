from __future__ import annotations

import json
import threading
import time
from typing import Any

import httpx

from stackbench.client import OpenAICompatClient
from stackbench.packs import RunContext
from stackbench.tracks.perf import (
    DecodeConcurrencyCase,
    PrefillCurveCase,
    build_perf_cases,
    generate_nonrepeating_prefix,
)


def _sse_response(content: str, prompt_tokens: int, completion_tokens: int) -> httpx.Response:
    chunks = [
        {"choices": [{"delta": {"content": content[:5]}, "finish_reason": None}]},
        {"choices": [{"delta": {"content": content[5:]}, "finish_reason": "stop"}]},
        {
            "choices": [],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
        },
    ]
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, content=body.encode("utf-8"), headers={"content-type": "text/event-stream"})


def test_nonrepeating_prefix_is_deterministic_and_unique_lines() -> None:
    p1 = generate_nonrepeating_prefix(512, seed=42, nonce="abc")
    p2 = generate_nonrepeating_prefix(512, seed=42, nonce="abc")
    assert p1 == p2
    lines = p1.strip().splitlines()
    assert len(lines) == len(set(lines))
    assert len(p1) >= 512 * 4


def test_prefill_curve_case_cold_and_warm(tmp_path) -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        seen.append(payload)
        time.sleep(0.01 if len(seen) == 1 else 0.002)
        if len(seen) == 3:
            return _sse_response("Summary " * 64, prompt_tokens=1040, completion_tokens=256)
        return _sse_response("OK", prompt_tokens=1024, completion_tokens=2)

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(handler),
    )
    tdir = tmp_path / "transcripts"
    case = PrefillCurveCase(target_tokens=1024)
    res = case.run(client, RunContext(repeat=0, seed=None, extra={"transcripts_dir": str(tdir)}))

    assert res.status == "pass"
    assert res.steps == 3
    assert res.details["actual_prompt_tokens"] == 1024
    assert res.details["cold_ttft_s"] > 0
    assert res.details["warm_ttft_s"] > 0
    assert res.details["cache_speedup"] is not None
    assert res.details["depth_decode_tokens"] == 256
    assert res.details["depth_decode_tok_s"] > 0
    assert res.details["depth_decode_ttft_s"] > 0
    assert len(seen) == 3
    assert seen[0]["temperature"] == 0.0 and seen[0]["max_tokens"] == 16
    assert seen[1]["temperature"] == 0.0 and seen[1]["max_tokens"] == 16
    assert seen[2]["temperature"] == 0.0 and seen[2]["max_tokens"] == 256
    # Same long prefix across all 3 turns, different final instructions.
    cold_txt = seen[0]["messages"][1]["content"]
    warm_txt = seen[1]["messages"][1]["content"]
    dec_txt = seen[2]["messages"][1]["content"]
    assert cold_txt.splitlines()[:-1] == warm_txt.splitlines()[:-1] == dec_txt.splitlines()[:-1]
    assert cold_txt.splitlines()[-1] != warm_txt.splitlines()[-1]
    assert dec_txt.splitlines()[-1] != warm_txt.splitlines()[-1]

    tx_rows = [json.loads(line) for line in (tdir / "perf__prefill_1k_r0.jsonl").read_text().splitlines() if line.strip()]
    phases = [r.get("phase") for r in tx_rows if r.get("event") == "step"]
    assert phases == ["cold", "warm", "decode"]


def test_prefill_curve_case_calibrates_for_dense_tokenizer(tmp_path) -> None:
    from stackbench.tracks.longctx.generator import estimate_bpe_tokens

    seen: list[dict[str, Any]] = []
    expansion = 1.30

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        seen.append(payload)
        user_txt = payload["messages"][1]["content"]
        est = estimate_bpe_tokens(user_txt)
        actual = int(round(est * expansion))
        if len(seen) == 1:
            return _sse_response("O", prompt_tokens=actual, completion_tokens=1)
        if len(seen) == 4:
            return _sse_response("Summary " * 32, prompt_tokens=actual, completion_tokens=256)
        return _sse_response("OK", prompt_tokens=actual, completion_tokens=2)

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(handler),
    )
    case = PrefillCurveCase(target_tokens=8192)
    res = case.run(
        client,
        RunContext(
            repeat=0,
            seed=None,
            extra={"transcripts_dir": str(tmp_path / "transcripts"), "context_window": 10000},
        ),
    )

    assert res.status == "pass"
    assert len(seen) == 4
    assert seen[0]["max_tokens"] == 1
    assert 7000 <= res.details["actual_prompt_tokens"] <= 8600


def test_decode_concurrency_case() -> None:
    lock = threading.Lock()
    seen_payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        with lock:
            seen_payloads.append(payload)
        time.sleep(0.005)
        return _sse_response("A" * 400, prompt_tokens=64, completion_tokens=100)

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(handler),
    )
    case = DecodeConcurrencyCase(prompt_kind="code", concurrency=4, max_tokens=400)
    res = case.run(client, RunContext(repeat=0, seed=None))

    assert res.status == "pass"
    assert len(seen_payloads) == 4
    assert all(p["temperature"] == 0.0 and p["max_tokens"] == 400 for p in seen_payloads)
    assert res.details["concurrency"] == 4
    assert res.details["aggregate_tok_s"] > 0
    assert res.telemetry["completion_tokens"] == 400


def test_build_perf_cases_profiles() -> None:
    fast = build_perf_cases(profile="fast")
    full = build_perf_cases(profile="full")
    assert len(fast) == 3 + 2 * 2
    assert len(full) == 6 + 2 * 4
