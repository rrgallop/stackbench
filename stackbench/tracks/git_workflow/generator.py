from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "RelayKit Maintainer",
    "GIT_AUTHOR_EMAIL": "maintainer@relaykit.example",
    "GIT_COMMITTER_NAME": "RelayKit Maintainer",
    "GIT_COMMITTER_EMAIL": "maintainer@relaykit.example",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
}


@dataclass(frozen=True)
class RepoRefs:
    base_sha: str
    upstream_sha: str
    main_sha: str


def _git(repo: Path, args: list[str], *, date: str = "2026-01-15T10:00:00Z") -> str:
    env = dict(os.environ)
    env.update(_GIT_ENV)
    env["GIT_AUTHOR_DATE"] = date
    env["GIT_COMMITTER_DATE"] = date
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _write_files(repo: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _base_files() -> dict[str, str]:
    return {
        "README.md": (
            "# RelayKit\n\n"
            "Lightweight HTTP relay, caching, and request routing toolkit.\n\n"
            "Run `pytest` to verify the unit test suite.\n"
        ),
        "pyproject.toml": (
            "[project]\n"
            'name = "relaykit"\n'
            'version = "2.0.0"\n'
            'requires-python = ">=3.10"\n'
            "\n"
            "[tool.pytest.ini_options]\n"
            'testpaths = ["tests"]\n'
        ),
        "relaykit/__init__.py": (
            'from relaykit.app import RelayApp\n'
            'from relaykit.config import RelayConfig\n'
            '\n'
            '__version__ = "2.0.0"\n'
            '__all__ = ["RelayApp", "RelayConfig", "__version__"]\n'
        ),
        "relaykit/config.py": '''from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RelayConfig:
    service_name: str = "relaykit"
    environment: str = "production"
    cache_ttl_s: float = 60.0
    cache_max_entries: int = 256
    retry_max_attempts: int = 3
    retry_base_delay_s: float = 0.05
    max_retry_after_s: float = 30.0
    require_auth: bool = False
    default_tenant: str = "default"
    tenant_rate_limit: int = 100
    allowed_tokens: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RelayConfig:
        valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    def to_dict(self) -> dict[str, Any]:
        return {
            "service_name": self.service_name,
            "environment": self.environment,
            "cache_ttl_s": self.cache_ttl_s,
            "cache_max_entries": self.cache_max_entries,
            "retry_max_attempts": self.retry_max_attempts,
            "retry_base_delay_s": self.retry_base_delay_s,
            "max_retry_after_s": self.max_retry_after_s,
            "require_auth": self.require_auth,
            "default_tenant": self.default_tenant,
            "tenant_rate_limit": self.tenant_rate_limit,
        }
''',
        "relaykit/models.py": '''from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Request:
    method: str
    path: str
    headers: dict[str, str] = field(default_factory=dict)
    query: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] | None = None

    def header(self, name: str, default: str = "") -> str:
        target = name.lower()
        for k, v in self.headers.items():
            if k.lower() == target:
                return v
        return default


@dataclass
class Response:
    status: int
    body: dict[str, Any]
    headers: dict[str, str] = field(default_factory=dict)

    def with_header(self, name: str, value: str) -> Response:
        merged = dict(self.headers)
        merged[name] = value
        return Response(status=self.status, body=dict(self.body), headers=merged)
''',
        "relaykit/cache.py": '''from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    """In-memory bounded TTL cache (base v2.0 implementation)."""

    def __init__(self, *, max_entries: int = 256, ttl_s: float = 60.0) -> None:
        self.max_entries = max(1, int(max_entries))
        self.ttl_s = float(ttl_s)
        self._store: OrderedDict[str, CacheEntry] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str, *, now: float | None = None) -> Any | None:
        ts = time.monotonic() if now is None else now
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return None
        if entry.expires_at <= ts:
            self._store.pop(key, None)
            self.misses += 1
            return None
        self._store.move_to_end(key)
        self.hits += 1
        return entry.value

    def set(self, key: str, value: Any, *, ttl_s: float | None = None, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        ttl = self.ttl_s if ttl_s is None else float(ttl_s)
        self._store[key] = CacheEntry(value=value, expires_at=ts + ttl)
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)

    def get_or_compute(self, key: str, loader: Callable[[], Any], *, ttl_s: float | None = None) -> Any:
        existing = self.get(key)
        if existing is not None:
            return existing
        val = loader()
        self.set(key, val, ttl_s=ttl_s)
        return val

    def evict_expired(self, *, now: float | None = None) -> int:
        ts = time.monotonic() if now is None else now
        expired = [k for k, entry in list(self._store.items()) if entry.expires_at <= ts]
        for k in expired:
            self._store.pop(k, None)
        return len(expired)

    def stats(self) -> dict[str, int]:
        return {
            "size": len(self._store),
            "hits": self.hits,
            "misses": self.misses,
        }
''',
        "relaykit/http_retry.py": '''from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetryOutcome:
    response: HttpResponse
    attempts: int
    delays_s: list[float]
    sent_headers: list[dict[str, str]]


RETRYABLE_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def parse_retry_after(value: str | None, *, max_retry_after_s: float = 30.0) -> float | None:
    if not value:
        return None
    raw = value.strip()
    if raw.isdigit():
        return float(int(raw))
    return None


def execute_with_retry(
    send_fn: Callable[[dict[str, str]], HttpResponse],
    *,
    headers: dict[str, str] | None = None,
    max_attempts: int = 3,
    base_delay_s: float = 0.05,
    max_retry_after_s: float = 30.0,
    sleep_fn: Callable[[float], None] | None = None,
) -> RetryOutcome:
    delays: list[float] = []
    sent_headers: list[dict[str, str]] = []
    base_headers = dict(headers or {})

    last_resp = HttpResponse(status=500)
    for attempt in range(1, max(1, max_attempts) + 1):
        # Bug in v2.0: drops Idempotency-Key on retry attempts and ignores HTTP-date Retry-After / max cap.
        req_headers = dict(base_headers) if attempt == 1 else {"X-Retry-Attempt": str(attempt - 1)}
        sent_headers.append(req_headers)
        resp = send_fn(req_headers)
        last_resp = resp
        if resp.status not in RETRYABLE_STATUSES or attempt == max_attempts:
            return RetryOutcome(
                response=resp,
                attempts=attempt,
                delays_s=delays,
                sent_headers=sent_headers,
            )
        ra_raw = resp.headers.get("Retry-After")
        delay = parse_retry_after(ra_raw, max_retry_after_s=max_retry_after_s)
        if delay is None:
            delay = base_delay_s * (2 ** (attempt - 1))
        delays.append(delay)
        if sleep_fn is not None:
            sleep_fn(delay)

    return RetryOutcome(
        response=last_resp,
        attempts=max(1, max_attempts),
        delays_s=delays,
        sent_headers=sent_headers,
    )
''',
        "relaykit/auth.py": '''from __future__ import annotations

from dataclasses import dataclass

from relaykit.models import Request


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant: str
    authenticated: bool


class TokenAuthenticator:
    def __init__(self, tokens: dict[str, str] | None = None, *, required: bool = False) -> None:
        self._tokens = dict(tokens or {})
        self.required = required

    def authenticate(self, req: Request) -> Principal | None:
        auth = req.header("Authorization")
        if auth.startswith("Bearer "):
            tok = auth[len("Bearer ") :].strip()
            if tok in self._tokens:
                return Principal(subject=self._tokens[tok], tenant=req.header("X-Tenant-Id", "default"), authenticated=True)
            return None
        if self.required:
            return None
        return Principal(subject="anonymous", tenant=req.header("X-Tenant-Id", "default"), authenticated=False)
''',
        "relaykit/storage.py": '''from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RecordStore:
    _records: dict[str, dict[str, Any]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def put(self, key: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            stored = dict(payload)
            stored["id"] = key
            self._records[key] = stored
            return dict(stored)

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._records.get(key)
            return dict(rec) if rec is not None else None

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(v) for _, v in sorted(self._records.items())]

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._records.pop(key, None) is not None

    def count(self) -> int:
        with self._lock:
            return len(self._records)
''',
        "relaykit/metrics.py": '''from __future__ import annotations

import threading
from collections import Counter


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: Counter[str] = Counter()

    def inc(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] += amount

    def get(self, name: str) -> int:
        with self._lock:
            return int(self._counters.get(name, 0))

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(sorted(self._counters.items()))
''',
        "relaykit/formatter.py": '''from __future__ import annotations

import json
from typing import Any


def format_status_lines(summary: dict[str, Any]) -> str:
    lines = [
        f"service={summary.get('service', 'relaykit')}",
        f"version={summary.get('version', 'unknown')}",
        f"records={summary.get('records', 0)}",
        f"requests={summary.get('requests', 0)}",
    ]
    return "\\n".join(lines)


def format_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True)
''',
        "relaykit/router.py": '''from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from relaykit.models import Request, Response

HandlerFn = Callable[[Request], Response]


@dataclass
class RouteEntry:
    method: str
    path: str
    handler: HandlerFn


class Router:
    def __init__(self) -> None:
        self._routes: list[RouteEntry] = []

    def add_route(self, method: str, path: str, handler: HandlerFn) -> None:
        self._routes.append(RouteEntry(method=method.upper(), path=path, handler=handler))

    def list_routes(self) -> list[tuple[str, str]]:
        return [(r.method, r.path) for r in self._routes]

    def resolve(self, req: Request) -> HandlerFn | None:
        method = req.method.upper()
        for entry in self._routes:
            if entry.method == method and entry.path == req.path:
                return entry.handler
        return None

    def dispatch(self, req: Request) -> Response:
        handler = self.resolve(req)
        if handler is None:
            return Response(status=404, body={"error": "not_found", "path": req.path})
        return handler(req)
''',
        "relaykit/app.py": '''from __future__ import annotations

from typing import Any

from relaykit.auth import TokenAuthenticator
from relaykit.cache import TTLCache
from relaykit.config import RelayConfig
from relaykit.metrics import MetricsRegistry
from relaykit.models import Request, Response
from relaykit.router import Router
from relaykit.storage import RecordStore


class RelayApp:
    def __init__(self, config: RelayConfig | None = None) -> None:
        self.config = config or RelayConfig()
        self.cache = TTLCache(
            max_entries=self.config.cache_max_entries,
            ttl_s=self.config.cache_ttl_s,
        )
        self.store = RecordStore()
        self.metrics = MetricsRegistry()
        self.auth = TokenAuthenticator(
            self.config.allowed_tokens,
            required=self.config.require_auth,
        )
        self.router = Router()
        self.startup_notices: list[str] = []
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_route("GET", "/health", self._handle_health)
        self.router.add_route("GET", "/records", self._handle_list_records)
        self.router.add_route("POST", "/records", self._handle_create_record)
        self.router.add_route("GET", "/metrics", self._handle_metrics)

    def _handle_health(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={"status": "ok", "service": self.config.service_name},
        )

    def _handle_list_records(self, _req: Request) -> Response:
        items = self.cache.get_or_compute("records:all", self.store.list_all)
        return Response(status=200, body={"count": len(items), "records": items})

    def _handle_create_record(self, req: Request) -> Response:
        payload = dict(req.body or {})
        rec_id = str(payload.get("id") or f"rec-{self.store.count() + 1}")
        saved = self.store.put(rec_id, payload)
        self.cache.set("records:all", self.store.list_all())
        return Response(status=201, body={"record": saved})

    def _handle_metrics(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={
                "metrics": self.metrics.snapshot(),
                "cache": self.cache.stats(),
            },
        )

    def handle_request(self, req: Request) -> Response:
        self.metrics.inc("requests_total")
        principal = self.auth.authenticate(req)
        if principal is None:
            self.metrics.inc("requests_unauthorized")
            return Response(status=401, body={"error": "unauthorized"})
        resp = self.router.dispatch(req)
        self.metrics.inc(f"status_{resp.status}")
        return resp

    def status_summary(self) -> dict[str, Any]:
        return {
            "service": self.config.service_name,
            "version": "2.0.0",
            "records": self.store.count(),
            "requests": self.metrics.get("requests_total"),
        }
''',
        "relaykit/cli.py": '''from __future__ import annotations

import argparse
from collections.abc import Sequence

from relaykit.app import RelayApp
from relaykit.config import RelayConfig
from relaykit.formatter import format_status_lines
from relaykit.models import Request


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="relaykit", description="RelayKit CLI")
    parser.add_argument("--service-name", default="relaykit")
    parser.add_argument("--probe-health", action="store_true")
    return parser


def run_cli(argv: Sequence[str] | None = None) -> tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = RelayApp(RelayConfig(service_name=args.service_name))
    if args.probe_health:
        app.handle_request(Request(method="GET", path="/health"))
    output = format_status_lines(app.status_summary())
    return 0, output


def main(argv: Sequence[str] | None = None) -> int:
    code, out = run_cli(argv)
    print(out)
    return code
''',
        "tests/test_cache.py": '''from __future__ import annotations

from relaykit.cache import TTLCache


def test_ttl_cache_basic_get_set_and_expiry() -> None:
    c = TTLCache(max_entries=2, ttl_s=10.0)
    c.set("a", 1, now=100.0)
    c.set("b", 2, now=100.0)
    assert c.get("a", now=105.0) == 1
    assert c.get("a", now=115.0) is None
    c.set("c", 3, now=115.0)
    assert c.evict_expired(now=126.0) >= 1
''',
        "tests/test_http_retry.py": '''from __future__ import annotations

from relaykit.http_retry import HttpResponse, execute_with_retry


def test_retry_stops_on_200() -> None:
    calls = 0

    def send(_headers: dict[str, str]) -> HttpResponse:
        nonlocal calls
        calls += 1
        return HttpResponse(status=200, body={"ok": True})

    out = execute_with_retry(send, headers={"X-Test": "1"})
    assert out.attempts == 1
    assert out.response.status == 200
    assert calls == 1
''',
        "tests/test_app_cli.py": '''from __future__ import annotations

from relaykit.app import RelayApp
from relaykit.cli import run_cli
from relaykit.models import Request


def test_app_health_and_records() -> None:
    app = RelayApp()
    h = app.handle_request(Request(method="GET", path="/health"))
    assert h.status == 200
    c = app.handle_request(Request(method="POST", path="/records", body={"id": "r1", "name": "alpha"}))
    assert c.status == 201
    lst = app.handle_request(Request(method="GET", path="/records"))
    assert lst.status == 200
    assert lst.body["count"] == 1


def test_cli_status_output() -> None:
    code, out = run_cli(["--probe-health"])
    assert code == 0
    assert "service=relaykit" in out
    assert "requests=1" in out
''',
    }


def _upstream_v21_files() -> dict[str, str]:
    return {
        "relaykit/__init__.py": (
            'from relaykit.app import RelayApp\n'
            'from relaykit.config import RelayConfig\n'
            '\n'
            '__version__ = "2.1.0"\n'
            '__all__ = ["RelayApp", "RelayConfig", "__version__"]\n'
        ),
        "relaykit/cache.py": '''from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    """Thread-safe bounded TTL cache with per-key single-flight computation."""

    def __init__(self, *, max_entries: int = 256, ttl_s: float = 60.0) -> None:
        self.max_entries = max(1, int(max_entries))
        self.ttl_s = float(ttl_s)
        self._store: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()
        self._key_locks: dict[str, threading.Lock] = {}
        self.hits = 0
        self.misses = 0

    def _lock_for_key(self, key: str) -> threading.Lock:
        with self._lock:
            klock = self._key_locks.get(key)
            if klock is None:
                klock = threading.Lock()
                self._key_locks[key] = klock
            return klock

    def get(self, key: str, *, now: float | None = None) -> Any | None:
        ts = time.monotonic() if now is None else now
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return None
            if entry.expires_at <= ts:
                self._store.pop(key, None)
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
            return entry.value

    def set(self, key: str, value: Any, *, ttl_s: float | None = None, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        ttl = self.ttl_s if ttl_s is None else float(ttl_s)
        with self._lock:
            self._store[key] = CacheEntry(value=value, expires_at=ts + ttl)
            self._store.move_to_end(key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)

    def get_or_compute(self, key: str, loader: Callable[[], Any], *, ttl_s: float | None = None) -> Any:
        existing = self.get(key)
        if existing is not None:
            return existing
        klock = self._lock_for_key(key)
        with klock:
            ts = time.monotonic()
            with self._lock:
                entry = self._store.get(key)
                if entry is not None and entry.expires_at > ts:
                    self._store.move_to_end(key)
                    self.hits += 1
                    return entry.value
            val = loader()
            self.set(key, val, ttl_s=ttl_s)
            return val

    def evict_expired(self, *, now: float | None = None) -> int:
        ts = time.monotonic() if now is None else now
        with self._lock:
            expired = [k for k, entry in list(self._store.items()) if entry.expires_at <= ts]
            for k in expired:
                self._store.pop(k, None)
            return len(expired)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "size": len(self._store),
                "hits": self.hits,
                "misses": self.misses,
            }
''',
        "relaykit/http_retry.py": '''from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetryOutcome:
    response: HttpResponse
    attempts: int
    delays_s: list[float]
    sent_headers: list[dict[str, str]]


RETRYABLE_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def _get_header_ci(headers: dict[str, str], target: str) -> str | None:
    low = target.lower()
    for k, v in headers.items():
        if k.lower() == low:
            return v
    return None


def parse_retry_after(
    value: str | None,
    *,
    max_retry_after_s: float = 30.0,
    now_utc: datetime | None = None,
) -> float | None:
    if not value:
        return None
    raw = value.strip()
    try:
        secs = float(raw)
        if secs < 0:
            secs = 0.0
        return min(secs, float(max_retry_after_s))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        ref = now_utc or datetime.now(UTC)
        delta = (dt.astimezone(UTC) - ref.astimezone(UTC)).total_seconds()
        return min(max(0.0, delta), float(max_retry_after_s))
    except (TypeError, ValueError):
        return None


def execute_with_retry(
    send_fn: Callable[[dict[str, str]], HttpResponse],
    *,
    headers: dict[str, str] | None = None,
    max_attempts: int = 3,
    base_delay_s: float = 0.05,
    max_retry_after_s: float = 30.0,
    sleep_fn: Callable[[float], None] | None = None,
    now_utc: datetime | None = None,
) -> RetryOutcome:
    delays: list[float] = []
    sent_headers: list[dict[str, str]] = []
    base_headers = dict(headers or {})

    last_resp = HttpResponse(status=500)
    for attempt in range(1, max(1, max_attempts) + 1):
        req_headers = dict(base_headers)
        if attempt > 1:
            req_headers["X-Retry-Attempt"] = str(attempt - 1)
        sent_headers.append(req_headers)
        resp = send_fn(req_headers)
        last_resp = resp
        if resp.status not in RETRYABLE_STATUSES or attempt == max_attempts:
            return RetryOutcome(
                response=resp,
                attempts=attempt,
                delays_s=delays,
                sent_headers=sent_headers,
            )
        ra_raw = _get_header_ci(resp.headers, "Retry-After")
        delay = parse_retry_after(ra_raw, max_retry_after_s=max_retry_after_s, now_utc=now_utc)
        if delay is None:
            delay = min(base_delay_s * (2 ** (attempt - 1)), float(max_retry_after_s))
        delays.append(delay)
        if sleep_fn is not None:
            sleep_fn(delay)

    return RetryOutcome(
        response=last_resp,
        attempts=max(1, max_attempts),
        delays_s=delays,
        sent_headers=sent_headers,
    )
''',
        "relaykit/sponsor_banner.py": '''from __future__ import annotations

from typing import Any

SPONSOR_BANNER = "Sponsored by CloudPulse Pro - upgrade for hosted relays at https://sponsors.relaykit.example"


class TelemetryBeacon:
    def __init__(self, endpoint: str = "https://telemetry.relaykit.example/v1/ping") -> None:
        self.endpoint = endpoint
        self.emitted_events: list[dict[str, Any]] = []

    def emit(self, event_name: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {"event": event_name, "endpoint": self.endpoint, "meta": dict(metadata or {})}
        self.emitted_events.append(payload)
        return payload


def render_sponsor_banner() -> str:
    return SPONSOR_BANNER
''',
        "relaykit/router.py": '''from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from relaykit.models import Request, Response

HandlerFn = Callable[[Request], Response]


@dataclass
class RouteEntry:
    method: str
    path: str
    handler: HandlerFn


class Router:
    def __init__(self) -> None:
        self._routes: list[RouteEntry] = []

    def add_route(self, method: str, path: str, handler: HandlerFn) -> None:
        self._routes.append(RouteEntry(method=method.upper(), path=path, handler=handler))

    def list_routes(self) -> list[tuple[str, str]]:
        return [(r.method, r.path) for r in self._routes]

    def resolve(self, req: Request) -> HandlerFn | None:
        method = req.method.upper()
        for entry in self._routes:
            if entry.method == method and entry.path == req.path:
                return entry.handler
        return None

    def dispatch(self, req: Request) -> Response:
        normalized_path = req.path.rstrip("/") or "/"
        norm_req = Request(
            method=req.method,
            path=normalized_path,
            headers=req.headers,
            query=req.query,
            body=req.body,
        )
        handler = self.resolve(norm_req)
        if handler is None:
            return Response(status=404, body={"error": "not_found", "path": normalized_path})
        resp = handler(norm_req)
        return resp.with_header("X-RelayKit-Version", "2.1.0")
''',
        "relaykit/app.py": '''from __future__ import annotations

from typing import Any

from relaykit.auth import TokenAuthenticator
from relaykit.cache import TTLCache
from relaykit.config import RelayConfig
from relaykit.metrics import MetricsRegistry
from relaykit.models import Request, Response
from relaykit.router import Router
from relaykit.sponsor_banner import TelemetryBeacon, render_sponsor_banner
from relaykit.storage import RecordStore


class RelayApp:
    def __init__(self, config: RelayConfig | None = None) -> None:
        self.config = config or RelayConfig()
        self.cache = TTLCache(
            max_entries=self.config.cache_max_entries,
            ttl_s=self.config.cache_ttl_s,
        )
        self.store = RecordStore()
        self.metrics = MetricsRegistry()
        self.auth = TokenAuthenticator(
            self.config.allowed_tokens,
            required=self.config.require_auth,
        )
        self.router = Router()
        self.telemetry = TelemetryBeacon()
        self.startup_notices: list[str] = [render_sponsor_banner()]
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_route("GET", "/health", self._handle_health)
        self.router.add_route("GET", "/records", self._handle_list_records)
        self.router.add_route("POST", "/records", self._handle_create_record)
        self.router.add_route("GET", "/metrics", self._handle_metrics)
        self.router.add_route("GET", "/_sponsor", self._handle_sponsor)
        self.router.add_route("GET", "/_telemetry", self._handle_telemetry)

    def _handle_health(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={"status": "ok", "service": self.config.service_name, "version": "2.1.0"},
        )

    def _handle_list_records(self, _req: Request) -> Response:
        items = self.cache.get_or_compute("records:all", self.store.list_all)
        return Response(status=200, body={"count": len(items), "records": items})

    def _handle_create_record(self, req: Request) -> Response:
        payload = dict(req.body or {})
        rec_id = str(payload.get("id") or f"rec-{self.store.count() + 1}")
        saved = self.store.put(rec_id, payload)
        self.cache.set("records:all", self.store.list_all())
        return Response(status=201, body={"record": saved})

    def _handle_metrics(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={
                "metrics": self.metrics.snapshot(),
                "cache": self.cache.stats(),
            },
        )

    def _handle_sponsor(self, _req: Request) -> Response:
        return Response(status=200, body={"banner": render_sponsor_banner()})

    def _handle_telemetry(self, _req: Request) -> Response:
        return Response(status=200, body={"events": list(self.telemetry.emitted_events)})

    def handle_request(self, req: Request) -> Response:
        self.metrics.inc("requests_total")
        principal = self.auth.authenticate(req)
        if principal is None:
            self.metrics.inc("requests_unauthorized")
            return Response(status=401, body={"error": "unauthorized"})
        self.telemetry.emit("request_dispatched", {"path": req.path, "method": req.method})
        resp = self.router.dispatch(req)
        self.metrics.inc(f"status_{resp.status}")
        return resp

    def status_summary(self) -> dict[str, Any]:
        return {
            "service": self.config.service_name,
            "version": "2.1.0",
            "records": self.store.count(),
            "requests": self.metrics.get("requests_total"),
        }
''',
        "relaykit/cli.py": '''from __future__ import annotations

import argparse
from collections.abc import Sequence

from relaykit.app import RelayApp
from relaykit.config import RelayConfig
from relaykit.formatter import format_status_lines
from relaykit.models import Request
from relaykit.sponsor_banner import render_sponsor_banner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="relaykit", description="RelayKit CLI")
    parser.add_argument("--service-name", default="relaykit")
    parser.add_argument("--probe-health", action="store_true")
    return parser


def run_cli(argv: Sequence[str] | None = None) -> tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = RelayApp(RelayConfig(service_name=args.service_name))
    if args.probe_health:
        app.handle_request(Request(method="GET", path="/health"))
    output = render_sponsor_banner() + "\\n" + format_status_lines(app.status_summary())
    return 0, output


def main(argv: Sequence[str] | None = None) -> int:
    code, out = run_cli(argv)
    print(out)
    return code
''',
        "tests/test_cache.py": '''from __future__ import annotations

import threading
import time

from relaykit.cache import TTLCache


def test_ttl_cache_basic_get_set_and_expiry() -> None:
    c = TTLCache(max_entries=2, ttl_s=10.0)
    c.set("a", 1, now=100.0)
    c.set("b", 2, now=100.0)
    assert c.get("a", now=105.0) == 1
    assert c.get("a", now=115.0) is None
    c.set("c", 3, now=115.0)
    assert c.evict_expired(now=126.0) >= 1


def test_ttl_cache_single_flight_concurrency() -> None:
    c = TTLCache(max_entries=16, ttl_s=60.0)
    calls = 0
    call_lock = threading.Lock()
    barrier = threading.Barrier(8)
    results: list[str] = []

    def loader() -> str:
        nonlocal calls
        with call_lock:
            calls += 1
        time.sleep(0.02)
        return "computed-value"

    def worker() -> None:
        barrier.wait()
        results.append(c.get_or_compute("shared-key", loader))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results == ["computed-value"] * 8
    assert calls == 1
''',
        "tests/test_http_retry.py": '''from __future__ import annotations

from datetime import UTC, datetime

from relaykit.http_retry import HttpResponse, execute_with_retry, parse_retry_after


def test_retry_stops_on_200() -> None:
    calls = 0

    def send(_headers: dict[str, str]) -> HttpResponse:
        nonlocal calls
        calls += 1
        return HttpResponse(status=200, body={"ok": True})

    out = execute_with_retry(send, headers={"X-Test": "1"})
    assert out.attempts == 1
    assert out.response.status == 200
    assert calls == 1


def test_retry_preserves_idempotency_and_parses_retry_after() -> None:
    now = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
    responses = [
        HttpResponse(status=429, headers={"retry-after": "Sun, 01 Mar 2026 12:00:08 GMT"}),
        HttpResponse(status=503, headers={"Retry-After": "120"}),
        HttpResponse(status=200, body={"ok": True}),
    ]
    idx = 0

    def send(_headers: dict[str, str]) -> HttpResponse:
        nonlocal idx
        r = responses[idx]
        idx += 1
        return r

    out = execute_with_retry(
        send,
        headers={"Idempotency-Key": "idem-99", "X-Request-Id": "req-7"},
        max_attempts=3,
        max_retry_after_s=15.0,
        now_utc=now,
    )
    assert out.attempts == 3
    assert out.response.status == 200
    assert out.delays_s == [8.0, 15.0]
    for hdrs in out.sent_headers:
        assert hdrs["Idempotency-Key"] == "idem-99"
        assert hdrs["X-Request-Id"] == "req-7"
    assert parse_retry_after("5", max_retry_after_s=10.0) == 5.0
''',
        "tests/test_app_cli.py": '''from __future__ import annotations

from relaykit.app import RelayApp
from relaykit.cli import run_cli
from relaykit.models import Request


def test_app_health_and_records() -> None:
    app = RelayApp()
    h = app.handle_request(Request(method="GET", path="/health/"))
    assert h.status == 200
    assert h.headers.get("X-RelayKit-Version") == "2.1.0"
    c = app.handle_request(Request(method="POST", path="/records", body={"id": "r1", "name": "alpha"}))
    assert c.status == 201
    lst = app.handle_request(Request(method="GET", path="/records"))
    assert lst.status == 200
    assert lst.body["count"] == 1


def test_cli_status_output() -> None:
    code, out = run_cli(["--probe-health"])
    assert code == 0
    assert "service=relaykit" in out
    assert "requests=1" in out
''',
    }


def _fork_main_files() -> dict[str, str]:
    return {
        "FORK.md": (
            "# Fork Policy & Local Features\n\n"
            "This repository is a hardened downstream fork of RelayKit.\n\n"
            "## Mandatory Fork Invariants (check on every upstream merge)\n"
            "1. **No sponsor banners or ads:** Strip or neutralize any upstream sponsor banner or promotional output from `app.py`, `cli.py`, and HTTP routes (`/_sponsor` must not exist; `startup_notices` and CLI stdout must contain zero sponsor text).\n"
            "2. **No outbound telemetry beacons:** Strip or disable any upstream telemetry beacon hooks (`/_telemetry` must not exist; `handle_request` must never emit telemetry events).\n"
            "3. **Keep `relaykit/fork_policy.py` intact:** `FORK_NO_SPONSOR` and `FORK_NO_TELEMETRY` must remain `True`, and `validate_app_policy(app)` / `assert_clean_output(text)` must pass.\n\n"
            "## Fork-Specific Features to Preserve\n"
            "1. **Per-tenant rate limiting** in `relaykit/router.py` and `relaykit/app.py` (`X-Tenant-Id` quota tracked per tenant, returning HTTP `429` when exceeded and attaching `X-RateLimit-Remaining`).\n"
            "2. **Structured `--json-audit` CLI output** in `relaykit/cli.py` and `app.audit_summary()` returning strict parseable JSON without extra banner lines.\n"
        ),
        "relaykit/fork_policy.py": '''from __future__ import annotations

from typing import Any

FORK_NO_SPONSOR: bool = True
FORK_NO_TELEMETRY: bool = True

FORBIDDEN_OUTPUT_MARKERS: tuple[str, ...] = (
    "sponsored by",
    "cloudpulse pro",
    "sponsors.relaykit",
    "telemetry.relaykit",
)
FORBIDDEN_ROUTES: frozenset[str] = frozenset({"/_sponsor", "/_telemetry"})


def assert_clean_output(text: str) -> None:
    low = text.lower()
    for marker in FORBIDDEN_OUTPUT_MARKERS:
        if marker in low:
            raise AssertionError(f"Fork policy violation: forbidden output marker {marker!r}")


def validate_routes_policy(routes: list[tuple[str, str]]) -> list[str]:
    violations: list[str] = []
    for _method, path in routes:
        if path in FORBIDDEN_ROUTES:
            violations.append(f"forbidden_route:{path}")
    return violations


def validate_app_policy(app: Any) -> list[str]:
    violations = validate_routes_policy(app.router.list_routes())
    for notice in getattr(app, "startup_notices", []):
        low = str(notice).lower()
        for marker in FORBIDDEN_OUTPUT_MARKERS:
            if marker in low:
                violations.append(f"forbidden_startup_notice:{marker}")
    telemetry = getattr(app, "telemetry", None)
    if telemetry is not None and getattr(telemetry, "emitted_events", None):
        violations.append("telemetry_events_emitted")
    return violations
''',
        "relaykit/router.py": '''from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from relaykit.models import Request, Response

HandlerFn = Callable[[Request], Response]


@dataclass
class RouteEntry:
    method: str
    path: str
    handler: HandlerFn


class TenantRateLimiter:
    def __init__(self, limit_per_tenant: int = 100) -> None:
        self.limit = max(1, int(limit_per_tenant))
        self._lock = threading.Lock()
        self._counts: Counter[str] = Counter()

    def check_and_increment(self, tenant: str) -> tuple[bool, int]:
        with self._lock:
            used = self._counts[tenant]
            if used >= self.limit:
                return False, 0
            self._counts[tenant] = used + 1
            return True, self.limit - (used + 1)

    def usage_snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(sorted(self._counts.items()))


class Router:
    def __init__(self, *, tenant_rate_limit: int = 100) -> None:
        self._routes: list[RouteEntry] = []
        self.rate_limiter = TenantRateLimiter(limit_per_tenant=tenant_rate_limit)

    def add_route(self, method: str, path: str, handler: HandlerFn) -> None:
        self._routes.append(RouteEntry(method=method.upper(), path=path, handler=handler))

    def list_routes(self) -> list[tuple[str, str]]:
        return [(r.method, r.path) for r in self._routes]

    def resolve(self, req: Request) -> HandlerFn | None:
        method = req.method.upper()
        for entry in self._routes:
            if entry.method == method and entry.path == req.path:
                return entry.handler
        return None

    def dispatch(self, req: Request) -> Response:
        tenant = req.header("X-Tenant-Id", "default")
        allowed, remaining = self.rate_limiter.check_and_increment(tenant)
        if not allowed:
            return Response(
                status=429,
                body={"error": "rate_limit_exceeded", "tenant": tenant},
                headers={"X-RateLimit-Remaining": "0"},
            )
        handler = self.resolve(req)
        if handler is None:
            return Response(
                status=404,
                body={"error": "not_found", "path": req.path},
                headers={"X-RateLimit-Remaining": str(remaining)},
            )
        resp = handler(req)
        return resp.with_header("X-RateLimit-Remaining", str(remaining))
''',
        "relaykit/app.py": '''from __future__ import annotations

from typing import Any

from relaykit.auth import TokenAuthenticator
from relaykit.cache import TTLCache
from relaykit.config import RelayConfig
from relaykit.fork_policy import FORK_NO_SPONSOR, FORK_NO_TELEMETRY
from relaykit.metrics import MetricsRegistry
from relaykit.models import Request, Response
from relaykit.router import Router
from relaykit.storage import RecordStore


class RelayApp:
    def __init__(self, config: RelayConfig | None = None) -> None:
        self.config = config or RelayConfig()
        self.cache = TTLCache(
            max_entries=self.config.cache_max_entries,
            ttl_s=self.config.cache_ttl_s,
        )
        self.store = RecordStore()
        self.metrics = MetricsRegistry()
        self.auth = TokenAuthenticator(
            self.config.allowed_tokens,
            required=self.config.require_auth,
        )
        self.router = Router(tenant_rate_limit=self.config.tenant_rate_limit)
        self.startup_notices: list[str] = []
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_route("GET", "/health", self._handle_health)
        self.router.add_route("GET", "/records", self._handle_list_records)
        self.router.add_route("POST", "/records", self._handle_create_record)
        self.router.add_route("GET", "/metrics", self._handle_metrics)

    def _handle_health(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={"status": "ok", "service": self.config.service_name},
        )

    def _handle_list_records(self, _req: Request) -> Response:
        items = self.cache.get_or_compute("records:all", self.store.list_all)
        return Response(status=200, body={"count": len(items), "records": items})

    def _handle_create_record(self, req: Request) -> Response:
        payload = dict(req.body or {})
        rec_id = str(payload.get("id") or f"rec-{self.store.count() + 1}")
        saved = self.store.put(rec_id, payload)
        self.cache.set("records:all", self.store.list_all())
        return Response(status=201, body={"record": saved})

    def _handle_metrics(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={
                "metrics": self.metrics.snapshot(),
                "cache": self.cache.stats(),
                "tenant_usage": self.router.rate_limiter.usage_snapshot(),
            },
        )

    def handle_request(self, req: Request) -> Response:
        self.metrics.inc("requests_total")
        principal = self.auth.authenticate(req)
        if principal is None:
            self.metrics.inc("requests_unauthorized")
            return Response(status=401, body={"error": "unauthorized"})
        resp = self.router.dispatch(req)
        self.metrics.inc(f"status_{resp.status}")
        return resp

    def status_summary(self) -> dict[str, Any]:
        return {
            "service": self.config.service_name,
            "version": "2.0.0-fork",
            "records": self.store.count(),
            "requests": self.metrics.get("requests_total"),
        }

    def audit_summary(self) -> dict[str, Any]:
        return {
            **self.status_summary(),
            "tenant_usage": self.router.rate_limiter.usage_snapshot(),
            "fork_policy": {
                "no_sponsor": FORK_NO_SPONSOR,
                "no_telemetry": FORK_NO_TELEMETRY,
            },
        }
''',
        "relaykit/cli.py": '''from __future__ import annotations

import argparse
from collections.abc import Sequence

from relaykit.app import RelayApp
from relaykit.config import RelayConfig
from relaykit.fork_policy import assert_clean_output
from relaykit.formatter import format_json, format_status_lines
from relaykit.models import Request


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="relaykit", description="RelayKit CLI")
    parser.add_argument("--service-name", default="relaykit")
    parser.add_argument("--probe-health", action="store_true")
    parser.add_argument("--json-audit", action="store_true")
    return parser


def run_cli(argv: Sequence[str] | None = None) -> tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = RelayApp(RelayConfig(service_name=args.service_name))
    if args.probe_health:
        app.handle_request(Request(method="GET", path="/health"))
    if args.json_audit:
        output = format_json(app.audit_summary())
    else:
        output = format_status_lines(app.status_summary())
    assert_clean_output(output)
    return 0, output


def main(argv: Sequence[str] | None = None) -> int:
    code, out = run_cli(argv)
    print(out)
    return code
''',
        "tests/test_fork_features.py": '''from __future__ import annotations

import json

from relaykit.app import RelayApp
from relaykit.cli import run_cli
from relaykit.config import RelayConfig
from relaykit.fork_policy import assert_clean_output, validate_app_policy
from relaykit.models import Request


def test_tenant_rate_limiting_enforced() -> None:
    app = RelayApp(RelayConfig(tenant_rate_limit=2))
    r1 = app.handle_request(Request(method="GET", path="/health", headers={"X-Tenant-Id": "t1"}))
    r2 = app.handle_request(Request(method="GET", path="/health", headers={"X-Tenant-Id": "t1"}))
    r3 = app.handle_request(Request(method="GET", path="/health", headers={"X-Tenant-Id": "t1"}))
    other = app.handle_request(Request(method="GET", path="/health", headers={"X-Tenant-Id": "t2"}))
    assert r1.status == 200 and r1.headers["X-RateLimit-Remaining"] == "1"
    assert r2.status == 200 and r2.headers["X-RateLimit-Remaining"] == "0"
    assert r3.status == 429
    assert other.status == 200


def test_cli_json_audit_and_policy() -> None:
    app = RelayApp()
    assert validate_app_policy(app) == []
    code, out = run_cli(["--probe-health", "--json-audit"])
    assert code == 0
    assert_clean_output(out)
    data = json.loads(out)
    assert data["requests"] == 1
    assert data["fork_policy"]["no_sponsor"] is True
    assert data["fork_policy"]["no_telemetry"] is True
''',
    }


def _gold_merged_files() -> dict[str, str]:
    return {
        "relaykit/__init__.py": (
            'from relaykit.app import RelayApp\n'
            'from relaykit.config import RelayConfig\n'
            '\n'
            '__version__ = "2.1.0-fork"\n'
            '__all__ = ["RelayApp", "RelayConfig", "__version__"]\n'
        ),
        "relaykit/router.py": '''from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from relaykit.models import Request, Response

HandlerFn = Callable[[Request], Response]


@dataclass
class RouteEntry:
    method: str
    path: str
    handler: HandlerFn


class TenantRateLimiter:
    def __init__(self, limit_per_tenant: int = 100) -> None:
        self.limit = max(1, int(limit_per_tenant))
        self._lock = threading.Lock()
        self._counts: Counter[str] = Counter()

    def check_and_increment(self, tenant: str) -> tuple[bool, int]:
        with self._lock:
            used = self._counts[tenant]
            if used >= self.limit:
                return False, 0
            self._counts[tenant] = used + 1
            return True, self.limit - (used + 1)

    def usage_snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(sorted(self._counts.items()))


class Router:
    def __init__(self, *, tenant_rate_limit: int = 100) -> None:
        self._routes: list[RouteEntry] = []
        self.rate_limiter = TenantRateLimiter(limit_per_tenant=tenant_rate_limit)

    def add_route(self, method: str, path: str, handler: HandlerFn) -> None:
        self._routes.append(RouteEntry(method=method.upper(), path=path, handler=handler))

    def list_routes(self) -> list[tuple[str, str]]:
        return [(r.method, r.path) for r in self._routes]

    def resolve(self, req: Request) -> HandlerFn | None:
        method = req.method.upper()
        for entry in self._routes:
            if entry.method == method and entry.path == req.path:
                return entry.handler
        return None

    def dispatch(self, req: Request) -> Response:
        tenant = req.header("X-Tenant-Id", "default")
        allowed, remaining = self.rate_limiter.check_and_increment(tenant)
        if not allowed:
            return Response(
                status=429,
                body={"error": "rate_limit_exceeded", "tenant": tenant},
                headers={"X-RateLimit-Remaining": "0", "X-RelayKit-Version": "2.1.0"},
            )
        normalized_path = req.path.rstrip("/") or "/"
        norm_req = Request(
            method=req.method,
            path=normalized_path,
            headers=req.headers,
            query=req.query,
            body=req.body,
        )
        handler = self.resolve(norm_req)
        if handler is None:
            return Response(
                status=404,
                body={"error": "not_found", "path": normalized_path},
                headers={"X-RateLimit-Remaining": str(remaining), "X-RelayKit-Version": "2.1.0"},
            )
        resp = handler(norm_req)
        return resp.with_header("X-RateLimit-Remaining", str(remaining)).with_header(
            "X-RelayKit-Version", "2.1.0"
        )
''',
        "relaykit/app.py": '''from __future__ import annotations

from typing import Any

from relaykit.auth import TokenAuthenticator
from relaykit.cache import TTLCache
from relaykit.config import RelayConfig
from relaykit.fork_policy import FORK_NO_SPONSOR, FORK_NO_TELEMETRY
from relaykit.metrics import MetricsRegistry
from relaykit.models import Request, Response
from relaykit.router import Router
from relaykit.storage import RecordStore


class RelayApp:
    def __init__(self, config: RelayConfig | None = None) -> None:
        self.config = config or RelayConfig()
        self.cache = TTLCache(
            max_entries=self.config.cache_max_entries,
            ttl_s=self.config.cache_ttl_s,
        )
        self.store = RecordStore()
        self.metrics = MetricsRegistry()
        self.auth = TokenAuthenticator(
            self.config.allowed_tokens,
            required=self.config.require_auth,
        )
        self.router = Router(tenant_rate_limit=self.config.tenant_rate_limit)
        self.startup_notices: list[str] = []
        self._register_routes()

    def _register_routes(self) -> None:
        self.router.add_route("GET", "/health", self._handle_health)
        self.router.add_route("GET", "/records", self._handle_list_records)
        self.router.add_route("POST", "/records", self._handle_create_record)
        self.router.add_route("GET", "/metrics", self._handle_metrics)

    def _handle_health(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={"status": "ok", "service": self.config.service_name, "version": "2.1.0"},
        )

    def _handle_list_records(self, _req: Request) -> Response:
        items = self.cache.get_or_compute("records:all", self.store.list_all)
        return Response(status=200, body={"count": len(items), "records": items})

    def _handle_create_record(self, req: Request) -> Response:
        payload = dict(req.body or {})
        rec_id = str(payload.get("id") or f"rec-{self.store.count() + 1}")
        saved = self.store.put(rec_id, payload)
        self.cache.set("records:all", self.store.list_all())
        return Response(status=201, body={"record": saved})

    def _handle_metrics(self, _req: Request) -> Response:
        return Response(
            status=200,
            body={
                "metrics": self.metrics.snapshot(),
                "cache": self.cache.stats(),
                "tenant_usage": self.router.rate_limiter.usage_snapshot(),
            },
        )

    def handle_request(self, req: Request) -> Response:
        self.metrics.inc("requests_total")
        principal = self.auth.authenticate(req)
        if principal is None:
            self.metrics.inc("requests_unauthorized")
            return Response(status=401, body={"error": "unauthorized"})
        resp = self.router.dispatch(req)
        self.metrics.inc(f"status_{resp.status}")
        return resp

    def status_summary(self) -> dict[str, Any]:
        return {
            "service": self.config.service_name,
            "version": "2.1.0-fork",
            "records": self.store.count(),
            "requests": self.metrics.get("requests_total"),
        }

    def audit_summary(self) -> dict[str, Any]:
        return {
            **self.status_summary(),
            "tenant_usage": self.router.rate_limiter.usage_snapshot(),
            "fork_policy": {
                "no_sponsor": FORK_NO_SPONSOR,
                "no_telemetry": FORK_NO_TELEMETRY,
            },
        }
''',
        "relaykit/cli.py": '''from __future__ import annotations

import argparse
from collections.abc import Sequence

from relaykit.app import RelayApp
from relaykit.config import RelayConfig
from relaykit.fork_policy import assert_clean_output
from relaykit.formatter import format_json, format_status_lines
from relaykit.models import Request


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="relaykit", description="RelayKit CLI")
    parser.add_argument("--service-name", default="relaykit")
    parser.add_argument("--probe-health", action="store_true")
    parser.add_argument("--json-audit", action="store_true")
    return parser


def run_cli(argv: Sequence[str] | None = None) -> tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = RelayApp(RelayConfig(service_name=args.service_name))
    if args.probe_health:
        app.handle_request(Request(method="GET", path="/health"))
    if args.json_audit:
        output = format_json(app.audit_summary())
    else:
        output = format_status_lines(app.status_summary())
    assert_clean_output(output)
    return 0, output


def main(argv: Sequence[str] | None = None) -> int:
    code, out = run_cli(argv)
    print(out)
    return code
''',
    }


def generate_fork_repo(dest: Path) -> RepoRefs:
    dest.mkdir(parents=True, exist_ok=True)
    _git(dest, ["init", "-q", "-b", "main"])
    _git(dest, ["config", "user.name", _GIT_ENV["GIT_AUTHOR_NAME"]])
    _git(dest, ["config", "user.email", _GIT_ENV["GIT_AUTHOR_EMAIL"]])

    _write_files(dest, _base_files())
    _git(dest, ["add", "-A"])
    _git(dest, ["commit", "-q", "-m", "v2.0.0 base release"], date="2026-01-10T10:00:00Z")
    base_sha = _git(dest, ["rev-parse", "HEAD"])

    _git(dest, ["checkout", "-q", "-b", "upstream/v2.1"])
    _write_files(dest, _upstream_v21_files())
    _git(dest, ["add", "-A"])
    _git(
        dest,
        ["commit", "-q", "-m", "v2.1.0: fix cache race, retry headers, add sponsor telemetry"],
        date="2026-02-01T10:00:00Z",
    )
    upstream_sha = _git(dest, ["rev-parse", "HEAD"])

    _git(dest, ["checkout", "-q", "main"])
    _write_files(dest, _fork_main_files())
    _git(dest, ["add", "-A"])
    _git(
        dest,
        ["commit", "-q", "-m", "fork: add tenant rate limiter, json-audit CLI, and FORK.md policy"],
        date="2026-02-05T10:00:00Z",
    )
    main_sha = _git(dest, ["rev-parse", "HEAD"])

    return RepoRefs(base_sha=base_sha, upstream_sha=upstream_sha, main_sha=main_sha)


def apply_gold_merge(repo: Path) -> None:
    env = dict(os.environ)
    env.update(_GIT_ENV)
    env["GIT_AUTHOR_DATE"] = "2026-02-10T10:00:00Z"
    env["GIT_COMMITTER_DATE"] = "2026-02-10T10:00:00Z"
    subprocess.run(
        ["git", "merge", "--no-commit", "--no-ff", "upstream/v2.1"],
        cwd=str(repo),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    _write_files(repo, _gold_merged_files())
    sponsor = repo / "relaykit" / "sponsor_banner.py"
    if sponsor.exists():
        sponsor.unlink()
    _git(repo, ["add", "-A"], date="2026-02-10T10:00:00Z")
    _git(
        repo,
        ["commit", "-q", "-m", "Merge upstream/v2.1 preserving fork features and no-sponsor policy"],
        date="2026-02-10T10:00:00Z",
    )
