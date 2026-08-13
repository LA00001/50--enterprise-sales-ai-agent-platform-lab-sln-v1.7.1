import json
import os
import shutil
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication


class _RemoteGPUHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        del format, args

    def do_GET(self):
        if self.path != "/v1/models":
            self.send_error(404)
            return
        body = json.dumps({"object": "list", "data": [{"id": "Qwen/Qwen2.5-1.5B-Instruct", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        size = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(size).decode())
        self.server.received_models.append(payload.get("model"))
        body = json.dumps({
            "id": "chatcmpl-one-click",
            "object": "chat.completion",
            "model": "Qwen/Qwen2.5-1.5B-Instruct",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "The language model is operational."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 9},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TestOneClickGatewaySetup(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.temp = Path(tempfile.mkdtemp(prefix="gateway-auto-test-"))
        os.environ["ENTERPRISE_SALES_AGENT_HOME"] = str(self.temp / "home")
        self.remote = ThreadingHTTPServer(("127.0.0.1", 0), _RemoteGPUHandler)
        self.remote.received_models = []
        self.remote_thread = threading.Thread(target=self.remote.serve_forever, daemon=True)
        self.remote_thread.start()
        self.app = EnterpriseSalesApplication(self.root)

    def tearDown(self):
        self.app.close()
        self.remote.shutdown()
        self.remote.server_close()
        self.remote_thread.join(timeout=3)
        shutil.rmtree(self.temp, ignore_errors=True)
        os.environ.pop("ENTERPRISE_SALES_AGENT_HOME", None)

    def test_remote_gpu_gateway_is_discovered_started_and_activated_in_one_call(self):
        port = _free_port()
        result = self.app.control.auto_configure_gateway({
            "port": port,
            "gateway_api_key": "gateway-secret",
            "gateway_model_alias": "sales-local",
            "priority": "remote",
            "remote_base_url": f"http://127.0.0.1:{self.remote.server_address[1]}/v1",
            "remote_model": "Qwen/Qwen2.5-1.5B-Instruct",
            "remote_api_key": "remote-secret",
            "ollama_model": "",
            "lmstudio_model": "",
            "timeout_seconds": 10,
            "probe_timeout_seconds": 0.5,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["inference_policy"], "proxy_only_no_cpu_model_process")
        self.assertTrue(result["gateway"]["running"])
        self.assertEqual(result["selected_upstreams"][0]["name"], "Remote vLLM/TGI")
        self.assertTrue(result["activation"]["activated"])
        self.assertEqual(result["provider_status"]["model"], "sales-local")
        self.assertEqual(result["provider_status"]["base_url"], f"http://127.0.0.1:{port}/v1")
        self.assertEqual(self.remote.received_models, ["Qwen/Qwen2.5-1.5B-Instruct"])

    def test_local_vllm_cpu_gateway_is_selected_and_marked_cpu(self):
        port = _free_port()
        result = self.app.control.auto_configure_gateway({
            "port": port,
            "gateway_api_key": "gateway-secret",
            "gateway_model_alias": "sales-local",
            "priority": "vllm_cpu",
            "vllm_cpu_base_url": f"http://127.0.0.1:{self.remote.server_address[1]}/v1",
            "vllm_cpu_model": "Qwen/Qwen2.5-1.5B-Instruct",
            "vllm_cpu_api_key": "vllm-local",
            "remote_base_url": "",
            "remote_model": "",
            "ollama_model": "",
            "lmstudio_model": "",
            "timeout_seconds": 10,
            "probe_timeout_seconds": 0.5,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["inference_policy"], "proxy_routes_to_local_vllm_cpu")
        self.assertEqual(result["selected_upstreams"][0]["name"], "Local vLLM CPU")
        self.assertTrue(result["activation"]["activated"])
        self.assertEqual(self.remote.received_models, ["Qwen/Qwen2.5-1.5B-Instruct"])


if __name__ == "__main__":
    unittest.main()
