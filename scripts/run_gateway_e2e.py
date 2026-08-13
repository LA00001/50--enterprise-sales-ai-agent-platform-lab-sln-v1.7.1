from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from enterprise_sales_ai_lab.application import EnterpriseSalesApplication
from enterprise_sales_ai_lab.gateway import GatewayUpstream
from enterprise_sales_ai_lab.models import RunRequest


class ControlledGPUCompatibleHandler(BaseHTTPRequestHandler):
    payloads: list[dict] = []

    def log_message(self, format, *args):
        del format, args

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"object": "list", "data": [{"id": "controlled-gpu-model", "object": "model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode())
        type(self).payloads.append(payload)
        if len(type(self).payloads) == 1:
            content = (
                "Цель\nПроверить управляемый AI-пилот.\n\n"
                "Пилот\nЗапустить ограниченный сценарий с evidence и контролем человека.\n\n"
                "KPI\nСократить время подготовки и измерить качество результата.\n\n"
                "Ограничения\nФинальное решение принимает человек.<END>"
            )
        else:
            content = (
                "EXECUTIVE BRIEF\n\n"
                "Цель\nПроверить измеримый AI-пилот.\n\n"
                "Подтверждённый контекст\nИспользованы только evidence текущего workflow.\n\n"
                "Предлагаемый пилот\nОграниченный запуск с контролем человека.\n\n"
                "Измеримые KPI\nВремя подготовки и качество результата.\n\n"
                "Риски и ограничения\nЮридически значимые решения не автоматизируются.\n\n"
                "Следующие шаги\nСогласовать владельца и критерии успеха.<END>"
            )
        response = {
            "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 90, "total_tokens": 210},
        }
        body = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="reports/sample_gateway_e2e_v1.6.8.json")
    args = parser.parse_args()

    ControlledGPUCompatibleHandler.payloads = []
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), ControlledGPUCompatibleHandler)
    upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    upstream_thread.start()
    temp = Path(tempfile.mkdtemp(prefix="gateway-e2e-"))
    import os
    previous_home = os.environ.get("ENTERPRISE_SALES_AGENT_HOME")
    os.environ["ENTERPRISE_SALES_AGENT_HOME"] = str(temp / "home")
    app = EnterpriseSalesApplication()
    try:
        app.gateway.port = 0
        app.gateway.configure(
            upstreams=[GatewayUpstream(
                name="Controlled remote vLLM/TGI-compatible GPU endpoint",
                base_url=f"http://127.0.0.1:{upstream.server_port}/v1",
                api_key="controlled-remote-key",
                model="controlled-gpu-model",
            )],
            gateway_api_key="gateway-key",
            gateway_model_alias="sales-local",
        )
        app.gateway.start()
        app.activate_llm(base_url=app.gateway.base_url, api_key="gateway-key", model="sales-local", timeout_seconds=10)

        async def execute():
            async def emit(_event):
                return None
            return await app.orchestrator.execute(
                "gateway-report-e2e",
                RunRequest("acc-001", "Gateway E2E: подготовить измеримый AI-пилот", "parallel_reflection"),
                emit,
            )

        result = app.runtime.run_sync(execute(), timeout=30)
        report = {
            "version": "1.6.8",
            "disclaimer": "Controlled OpenAI-compatible upstream validates routing semantics; this is not evidence of a real external GPU server or production SLA.",
            "gateway": app.gateway.status(),
            "workflow": {
                "provider": result["final"]["generation"]["provider"],
                "model": result["final"]["generation"]["model"],
                "llm_calls": result["metrics"]["llm_calls"],
                "llm_fallback_count": result["metrics"]["llm_fallback_count"],
                "fallback_used": result["metrics"]["fallback_used"],
                "llm_format_valid": result["metrics"]["llm_format_valid"],
                "error": result.get("error"),
            },
            "upstream_received_models": [row.get("model") for row in ControlledGPUCompatibleHandler.payloads],
            "assertions": {
                "proxy_only": app.gateway.status()["inference_mode"] == "proxy_only_no_local_inference",
                "two_calls_routed": len(ControlledGPUCompatibleHandler.payloads) == 2,
                "alias_rewritten": all(row.get("model") == "controlled-gpu-model" for row in ControlledGPUCompatibleHandler.payloads),
                "no_fallback": result["metrics"]["fallback_used"] is False,
                "contract_valid": result["metrics"]["llm_format_valid"] is True,
            },
        }
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if all(report["assertions"].values()) else 1
    finally:
        app.close()
        upstream.shutdown()
        upstream.server_close()
        upstream_thread.join(timeout=3)
        if previous_home is None:
            os.environ.pop("ENTERPRISE_SALES_AGENT_HOME", None)
        else:
            os.environ["ENTERPRISE_SALES_AGENT_HOME"] = previous_home
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
