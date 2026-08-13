import asyncio
import json
import shutil
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import make_app
from enterprise_sales_ai_lab.models import RunRequest


class LocalLLMHandler(BaseHTTPRequestHandler):
    payloads = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        type(self).payloads.append(payload)
        if len(type(self).payloads) == 1:
            content = (
                "Цель\nПроверить управляемый AI-пилот.\n\n"
                "Пилот\nЗапустить ограниченный сценарий с evidence и контролем человека.\n\n"
                "KPI\nСократить время подготовки и измерить качество результата.\n\n"
                "Стоимость\nИспользовать рассчитанную стоимость из контекста.\n\n"
                "Ограничения\nФинальное решение принимает человек.<END>"
            )
        else:
            content = (
                "**EXECUTIVE BRIEF**\n\n"
                "Цель: Проверить измеримый AI-пилот.\n\n"
                "Пилот: Ограниченный запуск с контролем человека.\n\n"
                "KPI: Время подготовки и качество результата.\n\n"
                "Ограничения:\n- Юридически значимые решения не автоматизируются.\n\n"
                "Приоритетные действия:\n1. Согласовать владельца и критерии успеха.\n\n**<END>"
            )
        response = {
            "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 90, "total_tokens": 210},
        }
        body = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        del args


class TestRealLLME2E(unittest.TestCase):
    def test_real_model_without_fallback_is_still_rejected_when_semantics_are_injected(self):
        LocalLLMHandler.payloads = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), LocalLLMHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        app, temp = make_app()
        try:
            app.activate_llm(
                base_url=f"http://127.0.0.1:{server.server_port}/v1",
                api_key="",
                model="qwen-test",
                timeout_seconds=10,
            )
            events = []

            async def run():
                async def emit(event):
                    events.append(event)

                return await app.orchestrator.execute(
                    "real-llm-e2e",
                    RunRequest("acc-001", "Подготовить измеримый AI-пилот", "parallel_reflection"),
                    emit,
                )

            result = app.runtime.run_sync(run(), timeout=30)
            proposal = next(row for row in result["agent_results"] if row["agent"] == "proposal_composer")
            self.assertFalse(proposal["data"]["generation"]["fallback_used"])
            self.assertFalse(result["final"]["generation"]["fallback_used"])
            self.assertEqual(result["final"]["generation"]["provider"], "openai_compatible")
            self.assertEqual(result["final"]["generation"]["model"], "qwen-test")
            self.assertTrue(proposal["data"]["generation"]["format_contract"]["valid"])
            self.assertTrue(result["final"]["generation"]["format_contract"]["valid"])
            self.assertIn("Подтверждённый контекст", result["final"]["brief"])
            self.assertNotIn("**", result["final"]["brief"])
            self.assertTrue(result["final"]["generation"]["normalized"])
            self.assertIn("Подтверждённый контекст", result["final"]["generation"]["normalization"]["filled_sections"])
            self.assertTrue(result["final"]["generation"]["normalization"]["alias_normalized"])
            self.assertEqual(result["metrics"]["llm_calls"], 2)
            self.assertEqual(result["metrics"]["llm_fallback_count"], 0)
            self.assertFalse(result["metrics"]["fallback_used"])
            self.assertTrue(result["metrics"]["llm_format_valid"])
            self.assertFalse(result["final"]["semantic_contract"]["valid"])
            self.assertEqual(result["final"]["generation"]["answer_origin"], "mixed")
            self.assertTrue(result["final"]["generation"]["semantic_default_injection_used"])
            self.assertIn("semantic_sections_injected", result["final"]["semantic_contract"]["reasons"])
            self.assertEqual(len(LocalLLMHandler.payloads), 2)
            self.assertLess(len(LocalLLMHandler.payloads[0]["messages"][1]["content"]), 5000)
            self.assertLess(len(LocalLLMHandler.payloads[1]["messages"][1]["content"]), 6000)
            self.assertEqual(LocalLLMHandler.payloads[0]["max_tokens"], 360)
            self.assertEqual(LocalLLMHandler.payloads[1]["max_tokens"], 750)
            self.assertIn("только plain text по указанному шаблону", LocalLLMHandler.payloads[1]["messages"][0]["content"])
            self.assertIn("каждый один раз", LocalLLMHandler.payloads[1]["messages"][0]["content"])
            self.assertFalse(any(event["event_type"] == "run.completed" for event in events))
            self.assertTrue(any(event["event_type"] == "run.invalid_output" for event in events))
        finally:
            app.close()
            server.shutdown()
            server.server_close()
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
