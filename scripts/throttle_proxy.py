#!/usr/bin/env python3
"""HTTP throttling proxy for slow-network testing.

Sits in front of the backend and emulates a degraded network by adding
per-request latency and capping response bandwidth. Pure Python standard
library — no third-party dependencies.

Usage:
    python scripts/throttle_proxy.py \
        --listen 8099 --backend http://127.0.0.1:5001 \
        --latency-ms 750 --rate-kbytes 256

  --latency-ms  Extra round-trip delay added to every request (default 0).
  --rate-kbytes Cap on response throughput in kilobytes/second (0 = unlimited).
"""
from __future__ import annotations

import argparse
import http.client
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

# Headers that must not be forwarded across a proxy hop.
_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "content-length", "host",
}

_CHUNK = 4096


class ThrottlingProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    latency = 0.0
    rate = 0  # bytes per second (0 = unlimited)
    backend_host = "127.0.0.1"
    backend_port = 5001

    # Quiet the default per-line access logging; the harness reports timings.
    def log_message(self, fmt, *args):  # noqa: D401 - intentional no-op
        return

    def _forward(self, method: str) -> None:
        if self.latency:
            time.sleep(self.latency)

        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length > 0 else None

        forward_headers = {
            key: val for key, val in self.headers.items()
            if key.lower() not in _HOP_BY_HOP
        }

        conn = http.client.HTTPConnection(self.backend_host, self.backend_port, timeout=120)
        try:
            conn.request(method, self.path, body=body, headers=forward_headers)
            resp = conn.getresponse()
            data = resp.read()
            headers = resp.getheaders()

            self.send_response(resp.status)
            saw_content_length = False
            for key, val in headers:
                if key.lower() in ("transfer-encoding", "connection"):
                    continue
                self.send_header(key, val)
                if key.lower() == "content-length":
                    saw_content_length = True
            if not saw_content_length and method != "HEAD":
                self.send_header("Content-Length", str(len(data)))
            self.end_headers()

            if method != "HEAD" and data:
                if self.rate:
                    for i in range(0, len(data), _CHUNK):
                        self.wfile.write(data[i:i + _CHUNK])
                        self.wfile.flush()
                        time.sleep(_CHUNK / self.rate)
                else:
                    self.wfile.write(data)
        except (OSError, http.client.HTTPException) as exc:
            try:
                self.send_error(502, f"Bad Gateway: {exc}")
            except Exception:
                pass
        finally:
            conn.close()

    def do_GET(self): self._forward("GET")
    def do_POST(self): self._forward("POST")
    def do_PUT(self): self._forward("PUT")
    def do_DELETE(self): self._forward("DELETE")
    def do_PATCH(self): self._forward("PATCH")
    def do_HEAD(self): self._forward("HEAD")
    def do_OPTIONS(self): self._forward("OPTIONS")


def main() -> None:
    parser = argparse.ArgumentParser(description="HTTP throttling proxy")
    parser.add_argument("--listen", type=int, default=8099)
    parser.add_argument("--backend", default="http://127.0.0.1:5001")
    parser.add_argument("--latency-ms", type=float, default=0.0)
    parser.add_argument("--rate-kbytes", type=float, default=0.0,
                        help="response throughput cap in KB/s (0 = unlimited)")
    args = parser.parse_args()

    parts = urlsplit(args.backend)
    ThrottlingProxyHandler.latency = max(0.0, args.latency_ms) / 1000.0
    ThrottlingProxyHandler.rate = int(args.rate_kbytes * 1024) if args.rate_kbytes > 0 else 0
    ThrottlingProxyHandler.backend_host = parts.hostname or "127.0.0.1"
    ThrottlingProxyHandler.backend_port = parts.port or 5001

    server = ThreadingHTTPServer(("127.0.0.1", args.listen), ThrottlingProxyHandler)
    print(
        f"[throttle] 127.0.0.1:{args.listen} -> {args.backend} "
        f"(latency={args.latency_ms:.0f}ms, rate={args.rate_kbytes:.0f}KB/s)",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()