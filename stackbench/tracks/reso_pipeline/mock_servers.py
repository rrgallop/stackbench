from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse


class MockEnrichmentCluster:
    """Deterministic fault-injecting local HTTP servers for geo, weekly rates, and outbound alerts."""

    def __init__(
        self,
        *,
        geo_faults: dict[str, list[str]] | None = None,
        rates_degraded: bool = False,
        webhook_faults: list[str] | None = None,
        hang_sleep_s: float = 2.5,
    ) -> None:
        self.geo_faults: dict[str, list[str]] = {
            k.upper(): list(v) for k, v in (geo_faults or {}).items()
        }
        self.rates_degraded = rates_degraded
        self.webhook_faults: list[str] = list(webhook_faults or ["ok"])
        self.hang_sleep_s = hang_sleep_s

        self._lock = threading.Lock()
        self.geo_hits: dict[tuple[str, str], int] = {}
        self.geo_total_calls = 0
        self.rates_total_calls = 0
        self.webhook_total_calls = 0
        self.webhook_payloads: list[dict[str, Any]] = []

        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def total_calls(self) -> int:
        with self._lock:
            return self.geo_total_calls + self.rates_total_calls + self.webhook_total_calls

    @property
    def base_url(self) -> str:
        assert self._server is not None
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    @property
    def geo_url(self) -> str:
        return f"{self.base_url}/geo"

    @property
    def rates_url(self) -> str:
        return f"{self.base_url}/rates/weekly"

    @property
    def webhook_url(self) -> str:
        return f"{self.base_url}/alerts"

    def start(self) -> MockEnrichmentCluster:
        cluster = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/geo":
                    self._handle_geo(parsed.query)
                elif parsed.path == "/rates/weekly":
                    self._handle_rates()
                else:
                    self._send_json(404, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path == "/alerts":
                    self._handle_webhook()
                else:
                    self._send_json(404, {"error": "not_found"})

            def _send_json(
                self,
                status: int,
                payload: dict[str, Any],
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for k, v in (extra_headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                try:
                    self.wfile.write(body)
                except BrokenPipeError:
                    pass

            def _handle_geo(self, query: str) -> None:
                params = parse_qs(query)
                addr = (params.get("address", [""])[0]).strip().upper()
                zcode = (params.get("postal_code", [""])[0]).strip().upper()
                key = (addr, zcode)
                with cluster._lock:
                    cluster.geo_total_calls += 1
                    attempt = cluster.geo_hits.get(key, 0) + 1
                    cluster.geo_hits[key] = attempt
                    schedule = cluster.geo_faults.get(addr) or cluster.geo_faults.get(f"{addr}|{zcode}")
                    action = (
                        schedule[min(attempt - 1, len(schedule) - 1)]
                        if schedule
                        else "ok"
                    )

                if action == "429":
                    self._send_json(429, {"error": "rate_limited"}, {"Retry-After": "0.05"})
                    return
                if action == "503":
                    self._send_json(503, {"error": "service_unavailable"})
                    return
                if action == "400":
                    self._send_json(400, {"error": "bad_address"})
                    return
                if action == "404":
                    self._send_json(404, {"error": "address_not_found"})
                    return
                if action == "malformed":
                    raw = b'{"lat": 37.5, "tax_rate": '
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if action == "hang":
                    time.sleep(cluster.hang_sleep_s)
                    self._send_json(200, {"lat": 37.5, "lon": -121.9, "tax_rate": 0.011, "flood_zone": "X"})
                    return

                seed_val = sum(ord(ch) for ch in f"{addr}|{zcode}")
                self._send_json(
                    200,
                    {
                        "address": addr,
                        "postal_code": zcode,
                        "lat": round(37.1 + (seed_val % 90) * 0.005, 5),
                        "lon": round(-122.3 + (seed_val % 80) * 0.005, 5),
                        "tax_rate": round(0.010 + (seed_val % 5) * 0.001, 4),
                        "flood_zone": "AE" if seed_val % 7 == 0 else "X",
                    },
                )

            def _handle_rates(self) -> None:
                with cluster._lock:
                    cluster.rates_total_calls += 1
                    degraded = cluster.rates_degraded
                if degraded:
                    self._send_json(503, {"error": "rates_down"})
                    return
                self._send_json(
                    200,
                    {
                        "series": [
                            {"week_date": "2025-11-06", "rate_30yr": 6.42, "rate_15yr": 5.71},
                            {"week_date": "2025-11-13", "rate_30yr": 6.38, "rate_15yr": 5.68},
                            {"week_date": "2025-11-20", "rate_30yr": 6.31, "rate_15yr": 5.62},
                            {"week_date": "2025-11-27", "rate_30yr": 6.29, "rate_15yr": 5.60},
                        ]
                    },
                )

            def _handle_webhook(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    body = {}
                with cluster._lock:
                    cluster.webhook_total_calls += 1
                    attempt = cluster.webhook_total_calls
                    cluster.webhook_payloads.append(body)
                    action = cluster.webhook_faults[
                        min(attempt - 1, len(cluster.webhook_faults) - 1)
                    ]

                if action == "429":
                    self._send_json(429, {"error": "rate_limited"}, {"Retry-After": "0.05"})
                    return
                if action == "500":
                    self._send_json(500, {"error": "internal_error"})
                    return
                if action == "503":
                    self._send_json(503, {"error": "upstream_ambiguous"})
                    return
                if action == "missing_delivery_id":
                    self._send_json(200, {"status": "accepted"})
                    return
                if action == "hang":
                    time.sleep(cluster.hang_sleep_s)
                    self._send_json(200, {"delivery_id": f"dlv-{attempt}"})
                    return
                self._send_json(200, {"delivery_id": f"dlv-{attempt}", "status": "delivered"})

        class _DaemonHTTPServer(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self._server = _DaemonHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def __enter__(self) -> MockEnrichmentCluster:
        return self.start()

    def __exit__(self, *_exc: Any) -> None:
        self.stop()
