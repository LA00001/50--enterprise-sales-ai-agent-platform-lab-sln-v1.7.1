import json
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from enterprise_sales_ai_lab.gateway import GatewayUpstream, LocalAIGateway, _GatewayHandler


class _MockHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        del format, args

    def do_GET(self):
        if self.path == "/v1/models":
            data = json.dumps({"object": "list", "data": [{"id": self.server.model, "object": "model", "max_model_len": self.server.max_model_len}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        size = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(size).decode())
        self.server.received_models.append(payload.get("model"))
        if self.server.response_status != 200:
            data = json.dumps({"error": {"message": self.server.error_message, "type": "invalid_request_error"}}).encode()
            self.send_response(self.server.response_status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        data = json.dumps({
            "choices": [{"message": {"role": "assistant", "content": f"reply-from-{self.server.label}"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class TestLocalAIGateway(unittest.TestCase):
    def test_client_disconnect_does_not_escape_as_gateway_error(self):
        class ClosedSocket:
            def write(self, _data):
                raise ConnectionAbortedError(10053, "client closed")

        handler = _GatewayHandler.__new__(_GatewayHandler)
        handler.wfile = ClosedSocket()
        self.assertFalse(handler._safe_write(b"response"))

    def setUp(self):
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        self.upstream.model = "real-gpu-model"
        self.upstream.label = "gpu"
        self.upstream.received_models = []
        self.upstream.response_status = 200
        self.upstream.error_message = "request rejected"
        self.upstream.max_model_len = 2048
        self.upstream_thread = threading.Thread(target=self.upstream.serve_forever, daemon=True)
        self.upstream_thread.start()
        self.gateway = LocalAIGateway(port=0)
        self.gateway.configure(
            upstreams=[GatewayUpstream(
                name="Remote vLLM",
                base_url=f"http://127.0.0.1:{self.upstream.server_address[1]}/v1",
                api_key="remote-secret",
                model="real-gpu-model",
            )],
            gateway_api_key="gateway-secret",
            gateway_model_alias="sales-local",
        )
        self.gateway.start()

    def tearDown(self):
        self.gateway.close()
        self.upstream.shutdown()
        self.upstream.server_close()
        self.upstream_thread.join(timeout=3)

    def request(self, path, *, method="GET", payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(
            self.gateway.base_url + path,
            data=data,
            headers={"Authorization": "Bearer gateway-secret", "Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return response, json.loads(response.read().decode())

    def test_models_exposes_gateway_alias(self):
        _, body = self.request("/models")
        ids = [row["id"] for row in body["data"]]
        self.assertIn("sales-local", ids)
        self.assertIn("real-gpu-model", ids)
        alias = next(row for row in body["data"] if row["id"] == "sales-local")
        self.assertEqual(alias["max_model_len"], 2048)
        self.assertEqual(alias["context_source_upstream"], "Remote vLLM")

    def test_chat_alias_is_rewritten_to_upstream_model(self):
        response, body = self.request(
            "/chat/completions",
            method="POST",
            payload={"model": "sales-local", "messages": [{"role": "user", "content": "hello"}]},
        )
        self.assertEqual(response.headers["X-Gateway-Upstream"], "Remote vLLM")
        self.assertEqual(body["choices"][0]["message"]["content"], "reply-from-gpu")
        self.assertEqual(self.upstream.received_models, ["real-gpu-model"])
        status = self.gateway.status()
        self.assertEqual(status["inference_mode"], "proxy_only_no_local_inference")
        self.assertEqual(status["stats"]["successful_requests"], 1)


    def test_unreachable_first_upstream_fails_over(self):
        self.gateway.stop()
        self.gateway.configure(
            upstreams=[
                GatewayUpstream(name="Unavailable", base_url="http://127.0.0.1:1/v1", model="missing"),
                GatewayUpstream(
                    name="Remote vLLM",
                    base_url=f"http://127.0.0.1:{self.upstream.server_address[1]}/v1",
                    model="real-gpu-model",
                ),
            ],
            gateway_api_key="gateway-secret",
            gateway_model_alias="sales-local",
        )
        self.gateway.start()
        response, body = self.request(
            "/chat/completions",
            method="POST",
            payload={"model": "sales-local", "messages": [{"role": "user", "content": "hello"}]},
        )
        self.assertEqual(response.headers["X-Gateway-Upstream"], "Remote vLLM")
        self.assertEqual(response.headers["X-Gateway-Failover-Count"], "1")
        self.assertEqual(body["choices"][0]["message"]["content"], "reply-from-gpu")
        self.assertEqual(self.gateway.status()["stats"]["failovers_total"], 1)


    def test_http_400_first_upstream_fails_over_and_is_not_counted_as_success(self):
        failing = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        failing.model = "small-model"
        failing.label = "small"
        failing.received_models = []
        failing.response_status = 400
        failing.error_message = "maximum context length exceeded"
        failing.max_model_len = 512
        failing_thread = threading.Thread(target=failing.serve_forever, daemon=True)
        failing_thread.start()
        try:
            self.gateway.stop()
            self.gateway.configure(
                upstreams=[
                    GatewayUpstream(
                        name="Local vLLM CPU",
                        base_url=f"http://127.0.0.1:{failing.server_address[1]}/v1",
                        model="small-model",
                    ),
                    GatewayUpstream(
                        name="Remote vLLM",
                        base_url=f"http://127.0.0.1:{self.upstream.server_address[1]}/v1",
                        model="real-gpu-model",
                    ),
                ],
                gateway_api_key="gateway-secret",
                gateway_model_alias="sales-local",
            )
            self.gateway.start()
            response, body = self.request(
                "/chat/completions",
                method="POST",
                payload={"model": "sales-local", "messages": [{"role": "user", "content": "hello"}]},
            )
            self.assertEqual(response.headers["X-Gateway-Upstream"], "Remote vLLM")
            self.assertEqual(response.headers["X-Gateway-Failover-Count"], "1")
            self.assertEqual(body["choices"][0]["message"]["content"], "reply-from-gpu")
            stats = self.gateway.status()["stats"]
            self.assertEqual(stats["successful_requests"], 1)
            self.assertEqual(stats["failed_requests"], 0)
            self.assertEqual(stats["failovers_total"], 1)
            self.assertEqual(stats["upstream_failures_total"], 1)
            self.assertEqual(stats["upstream_errors"]["Local vLLM CPU"], 1)
            self.assertIn("maximum context length exceeded", stats["last_failover_error"])
        finally:
            failing.shutdown()
            failing.server_close()
            failing_thread.join(timeout=3)

    def test_authentication_is_required_when_key_configured(self):
        request = urllib.request.Request(self.gateway.base_url + "/models")
        with self.assertRaises(Exception):
            urllib.request.urlopen(request, timeout=5)


if __name__ == "__main__":
    unittest.main()
