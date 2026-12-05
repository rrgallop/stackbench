# stackbench

Reproducible evaluation and throughput benchmarking suite for comparing local inference stacks (weights, quantizations, KV-cache formats, serving engines, speculative decoding, reasoning effort, and hardware topologies) alongside cloud reference models.

All quality graders are deterministic code or hidden `pytest` acceptance suites without LLM-as-judge scoring. Every run records accuracy alongside streaming TTFT, decode throughput, token efficiency, and sanitized stack metadata.

## Installation

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e ".[dev]"
```

## Quick Start

List available tracks and cases:

```bash
stackbench list
```

Validate harness integrity without making any LLM calls:

```bash
stackbench validate
```

Run a throughput sweep against an OpenAI-compatible server (`http://localhost:8000/v1` by default, or `BENCH_BASE_URL`):

```bash
stackbench run --track perf --model local-model \
  --hardware-profile "4x GB10 TP=4 (480 GB)" \
  --engine vllm --quant fp8
```

Resume an interrupted run:

```bash
stackbench run --resume results/<run_id>
```

Compare two runs with Wilson 95% confidence intervals and two-sided Fisher exact p-values:

```bash
stackbench compare results/<run_a> results/<run_b>
```

Export sanitized Markdown, CSV, and chart JSON summaries:

```bash
stackbench publish results/<run_a> results/<run_b> --out-dir published/
```

## External Task Packs

Load optional local task packs without modifying the repository:

```bash
stackbench list --pack-dir /path/to/my-pack
stackbench run --pack-dir /path/to/my-pack --track my_track
```

A pack directory contains `pack.py` exporting `load_pack() -> TaskPack`.

## Development

```bash
pytest
ruff check stackbench tests
```
