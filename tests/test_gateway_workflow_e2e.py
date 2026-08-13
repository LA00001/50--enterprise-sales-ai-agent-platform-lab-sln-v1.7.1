import shutil
import threading
import unittest
from http.server import ThreadingHTTPServer

from common import make_app
from enterprise_sales_ai_lab.gateway import GatewayUpstream
from enterprise_sales_ai_lab.models import RunRequest
from test_real_llm_e2e import LocalLLMHandler


class TestGatewayWorkflowE2E(unittest.TestCase):
    def test_full_agent_workflow_routes_through_local_gateway(self):
        LocalLLMHandler.payloads = []
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), LocalLLMHandler)
        upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        upstream_thread.start()
        app, temp = make_app()
        try:
            app.gateway.port = 0
            app.gateway.configure(
                upstreams=[GatewayUpstream(
                    name="Remote vLLM GPU",
                    base_url=f"http://127.0.0.1:{upstream.server_port}/v1",
                    api_key="remote-key",
                    model="qwen-test",
                )],
                gateway_api_key="gateway-key",
                gateway_model_alias="sales-local",
            )
            app.gateway.start()
            app.activate_llm(
                base_url=app.gateway.base_url,
                api_key="gateway-key",
                model="sales-local",
                timeout_seconds=10,
            )

            async def execute():
                async def emit(_event):
                    return None

                return await app.orchestrator.execute(
                    "gateway-e2e",
                    RunRequest("acc-001", "Подготовить измеримый AI-пилот через gateway", "parallel_reflection"),
                    emit,
                )

            result = app.runtime.run_sync(execute(), timeout=30)
            self.assertEqual(result["final"]["generation"]["provider"], "openai_compatible")
            self.assertEqual(result["final"]["generation"]["model"], "sales-local")
            self.assertFalse(result["metrics"]["fallback_used"])
            self.assertTrue(result["metrics"]["llm_format_valid"])
            self.assertEqual(result["metrics"]["llm_calls"], 2)
            self.assertEqual([row["model"] for row in LocalLLMHandler.payloads], ["qwen-test", "qwen-test"])
            gateway_status = app.gateway.status()
            self.assertEqual(gateway_status["stats"]["successful_requests"], 2)
            self.assertEqual(gateway_status["stats"]["last_upstream"], "Remote vLLM GPU")
            self.assertEqual(gateway_status["inference_mode"], "proxy_only_no_local_inference")
        finally:
            app.close()
            upstream.shutdown()
            upstream.server_close()
            upstream_thread.join(timeout=3)
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
