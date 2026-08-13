from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass(frozen=True)
class GatewayUpstream:
    name: str
    base_url: str
    api_key: str = ""
    enabled: bool = True
    timeout_seconds: float = 300.0
    model: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "base_url": self.base_url,
            "enabled": self.enabled,
            "timeout_seconds": self.timeout_seconds,
            "model": self.model,
            "secret_configured": bool(self.api_key),
        }


@dataclass
class GatewayStats:
    requests_total: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    failovers_total: int = 0
    upstream_requests: dict[str, int] = field(default_factory=dict)
    upstream_failures_total: int = 0
    upstream_errors: dict[str, int] = field(default_factory=dict)
    last_upstream: str = ""
    last_status: int | None = None
    last_error: str = ""
    last_failover_error: str = ""
    last_request_at: float | None = None

    def public(self) -> dict[str, Any]:
        return {
            "requests_total": self.requests_total,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "failovers_total": self.failovers_total,
            "upstream_requests": dict(self.upstream_requests),
            "upstream_failures_total": self.upstream_failures_total,
            "upstream_errors": dict(self.upstream_errors),
            "last_upstream": self.last_upstream,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "last_failover_error": self.last_failover_error,
            "last_request_at": self.last_request_at,
        }


class GatewayError(RuntimeError):
    pass


class _GatewayHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], controller: "LocalAIGateway"):
        super().__init__(address, _GatewayHandler)
        self.controller = controller


class _GatewayHandler(BaseHTTPRequestHandler):
    server: _GatewayHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        del format, args

    def _safe_write(self, data: bytes) -> bool:
        try:
            self.wfile.write(data)
            return True
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # Browser refreshes and cancelled health probes commonly close the
            # loopback socket after headers are sent. This is not a Gateway or
            # upstream failure and must not produce a server traceback.
            return False

    def _write_json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._safe_write(data)

    def _authorized(self) -> bool:
        key = self.server.controller.gateway_api_key
        if not key:
            return True
        supplied = self.headers.get("Authorization", "")
        return supplied == f"Bearer {key}"

    def _handle(self) -> None:
        if not self._authorized():
            self._write_json(401, {"error": {"message": "invalid_gateway_api_key", "type": "authentication_error"}})
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in {"/health", "/v1/health"}:
            self._write_json(200, self.server.controller.status())
            return
        if parsed.path == "/v1/models" and self.command == "GET":
            status, headers, body = self.server.controller.models_response()
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self._safe_write(body)
            return
        if not parsed.path.startswith("/v1/"):
            self._write_json(404, {"error": {"message": "gateway_only_proxies_v1", "type": "invalid_request_error"}})
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length else b""
        try:
            status, headers, response_body = self.server.controller.proxy(
                method=self.command,
                path=parsed.path + (("?" + parsed.query) if parsed.query else ""),
                body=body,
                request_headers={key: value for key, value in self.headers.items()},
            )
            self.send_response(status)
            for key, value in headers.items():
                if key.lower() not in {"content-length", "transfer-encoding", "connection"}:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self._safe_write(response_body)
        except GatewayError as exc:
            self._write_json(502, {"error": {"message": str(exc), "type": "gateway_error"}})

    do_GET = _handle
    do_POST = _handle


class LocalAIGateway:
    """Loopback-only OpenAI-compatible routing gateway.

    The gateway performs no model inference. It forwards OpenAI-compatible calls
    to Ollama, LM Studio, or an operator-configured remote vLLM/TGI endpoint.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 8080):
        self.host = host
        self.port = int(port)
        self.gateway_api_key = "gateway-local"
        self.gateway_model_alias = "sales-local"
        self._upstreams: list[GatewayUpstream] = []
        self._server: _GatewayHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._stats = GatewayStats()

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}/v1"

    def configure(self, *, upstreams: list[GatewayUpstream], gateway_api_key: str = "gateway-local", gateway_model_alias: str = "sales-local") -> None:
        cleaned: list[GatewayUpstream] = []
        seen: set[str] = set()
        for upstream in upstreams:
            base_url = upstream.base_url.strip().rstrip("/")
            if not upstream.enabled or not base_url:
                continue
            if not base_url.startswith(("http://", "https://")):
                raise ValueError(f"invalid_upstream_url:{upstream.name}")
            identity = base_url.casefold()
            if identity in seen:
                continue
            seen.add(identity)
            cleaned.append(
                GatewayUpstream(
                    name=upstream.name.strip() or base_url,
                    base_url=base_url,
                    api_key=upstream.api_key,
                    enabled=True,
                    timeout_seconds=max(1.0, min(float(upstream.timeout_seconds), 900.0)),
                    model=upstream.model.strip(),
                )
            )
        if not cleaned:
            raise ValueError("gateway_requires_at_least_one_upstream")
        with self._lock:
            self._upstreams = cleaned
            self.gateway_api_key = str(gateway_api_key or "")
            self.gateway_model_alias = str(gateway_model_alias or "sales-local").strip() or "sales-local"

    def start(self) -> dict[str, Any]:
        with self._lock:
            if self._server is not None:
                return self.status()
            if not self._upstreams:
                raise ValueError("gateway_not_configured")
            self._server = _GatewayHTTPServer((self.host, self.port), self)
            self.port = int(self._server.server_address[1])
            self._thread = threading.Thread(target=self._server.serve_forever, name="local-ai-gateway", daemon=True)
            self._thread.start()
        return self.status()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)
        return self.status()

    def close(self) -> None:
        self.stop()

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self._server is not None and self._thread is not None and self._thread.is_alive()
            upstreams = [item.public() for item in self._upstreams]
            stats = self._stats.public()
        return {
            "running": running,
            "host": self.host,
            "port": self.port,
            "base_url": self.base_url,
            "gateway_api_key_configured": bool(self.gateway_api_key),
            "gateway_model_alias": self.gateway_model_alias,
            "inference_mode": "proxy_only_no_local_inference",
            "upstreams": upstreams,
            "stats": stats,
        }

    def _ordered_upstreams(self) -> list[GatewayUpstream]:
        with self._lock:
            return list(self._upstreams)

    @staticmethod
    def _forward_headers(headers: dict[str, str], upstream: GatewayUpstream) -> dict[str, str]:
        forwarded = {"Content-Type": headers.get("Content-Type", "application/json")}
        if upstream.api_key:
            forwarded["Authorization"] = f"Bearer {upstream.api_key}"
        forwarded["User-Agent"] = "enterprise-sales-ai-local-gateway/1.7.1"
        return forwarded

    def _request_upstream(
        self,
        upstream: GatewayUpstream,
        *,
        method: str,
        path: str,
        body: bytes,
        request_headers: dict[str, str],
        timeout_override: float | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        request = urllib.request.Request(
            upstream.base_url + path.removeprefix("/v1"),
            data=body if method not in {"GET", "HEAD"} else None,
            headers=self._forward_headers(request_headers, upstream),
            method=method,
        )
        timeout = timeout_override if timeout_override is not None else upstream.timeout_seconds
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
                response_headers = {
                    "Content-Type": response.headers.get("Content-Type", "application/json"),
                    "X-Gateway-Upstream": upstream.name,
                }
                return int(response.status), response_headers, payload
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            if 400 <= exc.code < 500 and exc.code not in {408, 429}:
                # Client/model errors are definitive and should not be hidden by failover.
                return int(exc.code), {
                    "Content-Type": exc.headers.get("Content-Type", "application/json"),
                    "X-Gateway-Upstream": upstream.name,
                }, payload
            raise

    def _body_for_upstream(self, upstream: GatewayUpstream, *, path: str, body: bytes) -> bytes:
        if not body or not upstream.model or path.split("?", 1)[0] not in {"/v1/chat/completions", "/v1/completions", "/v1/embeddings"}:
            return body
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return body
        requested = str(payload.get("model", ""))
        if not requested or requested == self.gateway_model_alias:
            payload["model"] = upstream.model
            return json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return body


    @staticmethod
    def _error_detail(status: int, body: bytes) -> str:
        text = body.decode("utf-8", errors="replace").strip() if body else ""
        if text:
            try:
                payload = json.loads(text)
                error = payload.get("error") if isinstance(payload, dict) else None
                if isinstance(error, dict):
                    message = error.get("message") or error.get("detail")
                    if message:
                        return f"HTTP {status}: {message}"[:1200]
                if isinstance(payload, dict) and payload.get("detail"):
                    return f"HTTP {status}: {payload['detail']}"[:1200]
            except json.JSONDecodeError:
                pass
            return f"HTTP {status}: {text}"[:1200]
        return f"HTTP {status}"

    def _record_upstream_failure(self, upstream: GatewayUpstream, detail: str, status: int | None = None) -> None:
        with self._lock:
            self._stats.upstream_failures_total += 1
            self._stats.upstream_errors[upstream.name] = self._stats.upstream_errors.get(upstream.name, 0) + 1
            self._stats.last_upstream = upstream.name
            self._stats.last_status = status
            self._stats.last_failover_error = detail

    def proxy(self, *, method: str, path: str, body: bytes, request_headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        upstreams = self._ordered_upstreams()
        errors: list[str] = []
        last_http_response: tuple[int, dict[str, str], bytes] | None = None
        with self._lock:
            self._stats.requests_total += 1
            self._stats.last_request_at = time.time()
        for index, upstream in enumerate(upstreams):
            try:
                with self._lock:
                    self._stats.upstream_requests[upstream.name] = self._stats.upstream_requests.get(upstream.name, 0) + 1
                status, headers, response_body = self._request_upstream(
                    upstream,
                    method=method,
                    path=path,
                    body=self._body_for_upstream(upstream, path=path, body=body),
                    request_headers=request_headers,
                )
                if 200 <= status < 300:
                    with self._lock:
                        self._stats.successful_requests += 1
                        if index:
                            self._stats.failovers_total += 1
                        self._stats.last_upstream = upstream.name
                        self._stats.last_status = status
                        self._stats.last_error = ""
                    headers["X-Gateway-Failover-Count"] = str(index)
                    return status, headers, response_body

                detail = f"{upstream.name}: {self._error_detail(status, response_body)}"
                errors.append(detail)
                self._record_upstream_failure(upstream, detail, status)
                last_http_response = (status, headers, response_body)
            except (OSError, TimeoutError, urllib.error.URLError, urllib.error.HTTPError) as exc:
                detail = f"{upstream.name}: {type(exc).__name__}: {exc}"
                errors.append(detail)
                self._record_upstream_failure(upstream, detail)

        detail = " | ".join(errors) or "no_enabled_upstreams"
        with self._lock:
            self._stats.failed_requests += 1
            self._stats.last_error = detail
        if last_http_response is not None:
            status, headers, response_body = last_http_response
            headers["X-Gateway-Failover-Count"] = str(max(0, len(upstreams) - 1))
            headers["X-Gateway-All-Upstreams-Failed"] = "true"
            return status, headers, response_body
        raise GatewayError(f"all_upstreams_failed: {detail}")

    def models_response(self) -> tuple[int, dict[str, str], bytes]:
        models: list[dict[str, Any]] = []
        errors: list[str] = []
        successful_upstreams = 0
        for upstream in self._ordered_upstreams():
            try:
                status, _, body = self._request_upstream(
                    upstream,
                    method="GET",
                    path="/v1/models",
                    body=b"",
                    request_headers={"Content-Type": "application/json"},
                    timeout_override=min(upstream.timeout_seconds, 5.0),
                )
                if status != 200:
                    errors.append(f"{upstream.name}: HTTP {status}")
                    continue
                parsed = json.loads(body.decode("utf-8"))
                successful_upstreams += 1
                for row in parsed.get("data", []) if isinstance(parsed, dict) else []:
                    if isinstance(row, dict) and row.get("id"):
                        item = dict(row)
                        item.setdefault("object", "model")
                        item["gateway_upstream"] = upstream.name
                        models.append(item)
            except Exception as exc:  # discovery must report partial availability
                errors.append(f"{upstream.name}: {type(exc).__name__}: {exc}")
        deduped: dict[str, dict[str, Any]] = {}
        for item in models:
            deduped.setdefault(str(item["id"]), item)
        ordered_upstreams = self._ordered_upstreams()
        alias_owners = [item.name for item in ordered_upstreams if item.model] if successful_upstreams else []
        data_rows = list(deduped.values())
        if alias_owners:
            alias_row: dict[str, Any] = {
                "id": self.gateway_model_alias,
                "object": "model",
                "owned_by": "local-ai-gateway",
                "gateway_upstreams": alias_owners,
            }
            first = ordered_upstreams[0] if ordered_upstreams else None
            if first is not None:
                first_model = next((
                    row for row in data_rows
                    if str(row.get("gateway_upstream", "")) == first.name
                    and (not first.model or str(row.get("id", "")) == first.model)
                ), None)
                if isinstance(first_model, dict):
                    for field in ("max_model_len", "context_length", "max_context_length", "n_ctx", "context_window"):
                        try:
                            value = int(first_model.get(field, 0) or 0)
                        except (TypeError, ValueError):
                            value = 0
                        if value > 0:
                            alias_row["max_model_len"] = value
                            alias_row["context_source_upstream"] = first.name
                            break
            data_rows.insert(0, alias_row)
        payload = {
            "object": "list",
            "data": data_rows,
            "gateway": {
                "upstreams_checked": len(self._ordered_upstreams()),
                "ready_upstreams": successful_upstreams,
                "errors": errors,
            },
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        status = 200 if successful_upstreams else 503
        return status, {"Content-Type": "application/json; charset=utf-8", "X-Gateway-Upstream": "aggregate"}, data
