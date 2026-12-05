from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from stackbench.agents.code_loop import CodingSandbox, run_code_loop
from stackbench.client import OpenAICompatClient


def test_sandbox_containment_edit_errors_and_timeout(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    sb = CodingSandbox(ws)

    w = sb.write_file("hello.py", "x = 1\nx = 1\n")
    assert w["ok"] is True

    r = sb.read_file("hello.py", start_line=1, end_line=10)
    assert r["ok"] is True and "1: x = 1" in r["content"]

    s = sb.search_files("x = 1")
    assert s["ok"] is True and s["match_count"] == 2

    # Ambiguous edit logged.
    e_amb = sb.edit_file("hello.py", "x = 1", "x = 2")
    assert e_amb["ok"] is False and "ambiguous_match" in e_amb["error"]

    # Missing target logged.
    e_miss = sb.edit_file("hello.py", "y = 9", "y = 10")
    assert e_miss["ok"] is False and e_miss["error"] == "not_found"
    assert sb.edit_apply_errors == 2

    # Path traversal blocked.
    escape = sb.dispatch("read_file", {"path": "../outside.txt"})
    assert escape["ok"] is False and "SandboxContainmentError" in escape["error"]

    # Offline proxy env and timeout kill work.
    res = sb.run_command("python3 -c \"import os; print(os.environ['HTTP_PROXY'], os.environ['NO_PROXY'])\"")
    assert res["exit_code"] == 0
    assert "http://127.0.0.1:0" in res["stdout"]
    assert "127.0.0.1,localhost" in res["stdout"]

    to = sb.run_command("python3 -c \"import time; time.sleep(5)\"", timeout_s=1)
    assert to["timed_out"] is True


def test_code_loop_executes_tools_and_finishes(tmp_path: Path) -> None:
    ws = tmp_path / "ws_loop"
    ws.mkdir()
    sb = CodingSandbox(ws)

    turn = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn
        turn += 1
        if turn == 1:
            chunks: list[dict[str, Any]] = [
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_1",
                                        "function": {
                                            "name": "write_file",
                                            "arguments": json.dumps(
                                                {"path": "ans.txt", "content": "ok\n"}
                                            ),
                                        },
                                    }
                                ]
                            },
                            "finish_reason": "tool_calls",
                        }
                    ]
                }
            ]
        else:
            chunks = [{"choices": [{"delta": {"content": "Done."}, "finish_reason": "stop"}]}]
        body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(
            200, content=body.encode("utf-8"), headers={"content-type": "text/event-stream"}
        )

    client = OpenAICompatClient(
        base_url="http://localhost:8000/v1",
        model="m",
        transport=httpx.MockTransport(handler),
    )
    res = run_code_loop(
        client=client,
        sandbox=sb,
        system_prompt="sys",
        user_prompt="create ans.txt",
        max_steps=5,
    )
    assert res.stop_reason == "completed"
    assert res.steps == 2
    assert (ws / "ans.txt").read_text(encoding="utf-8") == "ok\n"
