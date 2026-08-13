import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from enterprise_sales_ai_lab.llm import (
    DeterministicLLMProvider,
    OpenAICompatibleLLMProvider,
    probe_openai_compatible,
    xgrammar_schema_compatibility_issues,
)


class Handler(BaseHTTPRequestHandler):
    last_payload = None
    response_text = "Проверенный ответ модели"
    max_model_len = 0

    def do_GET(self):
        if self.path == "/v1/models":
            row = {"id": "model", "object": "model"}
            if type(self).max_model_len:
                row["max_model_len"] = type(self).max_model_len
            body = json.dumps({"object": "list", "data": [row]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).last_payload = json.loads(self.rfile.read(length))
        payload = {
            "choices": [{"message": {"content": type(self).response_text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
        }
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Gateway-Upstream", "Local vLLM CPU")
        self.send_header("X-Gateway-Failover-Count", "1")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        del args


class ErrorHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"object": "list", "data": [{"id": "model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        body = json.dumps({"error": {"message": "provider unavailable"}}).encode()
        self.send_response(503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        del args


class SchemaRejectedHandler(ErrorHandler):
    def do_POST(self):
        body = json.dumps({
            "error": {
                "message": "Grammar error: Unimplemented keys: [\"futureKey\"]",
                "type": "BadRequestError",
                "code": 400,
            }
        }).encode()
        self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ContextOverflowThenSuccessHandler(BaseHTTPRequestHandler):
    payloads = []

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"object": "list", "data": [{"id": "model", "max_model_len": 2048}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length))
        type(self).payloads.append(payload)
        if len(type(self).payloads) <= 2:
            requested = 750 if len(type(self).payloads) == 1 else 621
            lower_bound = 1299 if len(type(self).payloads) == 1 else 1428
            body = json.dumps({"error": {"message": f"This model's maximum context length is 2048 tokens. However, you requested {requested} output tokens and your prompt contains at least {lower_bound} input tokens, for a total of at least 2049 tokens.", "type": "BadRequestError", "param": "input_tokens", "code": 400}}).encode()
            self.send_response(400)
        else:
            body = json.dumps({"choices": [{"message": {"content": "Ответ после корректировки бюджета"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1557, "completion_tokens": 40, "total_tokens": 1597}}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        del args


class OllamaStructuredHandler(BaseHTTPRequestHandler):
    last_path = ""
    last_payload = None

    def do_GET(self):
        if self.path == "/v1/models":
            body = json.dumps({"data": [{"id": "qwen2.5:1.5b", "max_model_len": 4096}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        type(self).last_path = self.path
        length = int(self.headers.get("Content-Length", "0"))
        type(self).last_payload = json.loads(self.rfile.read(length))
        content = json.dumps({"items": [{"advantage": "Проверяемое преимущество платформы", "evidence_ids": ["F01"]}]}, ensure_ascii=False)
        body = json.dumps({
            "message": {"role": "assistant", "content": content},
            "done": True, "done_reason": "stop", "prompt_eval_count": 11, "eval_count": 17,
        }, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        del args


class TestLLM(unittest.TestCase):
    def setUp(self):
        Handler.last_payload = None
        Handler.response_text = "Проверенный ответ модели"
        Handler.max_model_len = 0
        ContextOverflowThenSuccessHandler.payloads = []

    def test_deterministic(self):
        provider = DeterministicLLMProvider()
        result = asyncio.run(provider.generate(system_prompt="s", user_prompt="u", fallback_text="fallback"))
        self.assertEqual(result.text, "fallback")
        self.assertFalse(result.fallback_used)
        self.assertEqual(result.finish_reason, "stop")

    def test_openai_compatible_contract_and_generation_controls(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(f"http://127.0.0.1:{server.server_port}/v1", "test", "model")
        result = asyncio.run(
            provider.generate(
                system_prompt="s",
                user_prompt="u",
                fallback_text="fallback",
                temperature=0.1,
                max_tokens=321,
                top_p=0.8,
                frequency_penalty=0.45,
                stop=["<END>"],
            )
        )
        server.shutdown()
        server.server_close()
        self.assertEqual(result.text, "Проверенный ответ модели")
        self.assertEqual(result.usage["completion_tokens"], 4)
        self.assertEqual(result.finish_reason, "stop")
        self.assertFalse(result.fallback_used)
        self.assertEqual(result.gateway_upstream, "Local vLLM CPU")
        self.assertEqual(result.gateway_failover_count, 1)
        self.assertEqual(result.actual_ai, "Local vLLM CPU")
        self.assertEqual(Handler.last_payload["max_tokens"], 321)
        self.assertEqual(Handler.last_payload["stop"], ["<END>"])
        self.assertEqual(Handler.last_payload["frequency_penalty"], 0.45)

    def test_openai_json_schema_is_sent_and_raw_json_is_preserved(self):
        Handler.response_text = '{"items":[{"advantage":"Проверяемое преимущество","evidence_ids":["F01"]}]}'
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        provider = OpenAICompatibleLLMProvider(f"http://127.0.0.1:{server.server_port}/v1", "", "model")
        response_format = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": {"type": "object"}}}
        result = asyncio.run(provider.generate(system_prompt="s", user_prompt="u", fallback_text="fallback", response_format=response_format))
        server.shutdown(); server.server_close()
        self.assertEqual(Handler.last_payload["response_format"], response_format)
        self.assertFalse(result.normalized)
        self.assertEqual(result.text, Handler.response_text)
        self.assertEqual(result.structured_output["transport"], "openai_response_format_json_schema")

    def test_ollama_uses_native_schema_transport(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), OllamaStructuredHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        provider = OpenAICompatibleLLMProvider(
            f"http://127.0.0.1:{server.server_port}/v1", "ollama", "qwen2.5:1.5b",
            strict_errors=True, selection_mode="strict_direct", selection_name="D · Ollama Qwen 1.5B",
        )
        schema = {"type": "object", "required": ["items"], "properties": {"items": {"type": "array"}}}
        response_format = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
        result = asyncio.run(provider.generate(system_prompt="s", user_prompt="u", fallback_text="fallback", response_format=response_format))
        server.shutdown(); server.server_close()
        self.assertEqual(OllamaStructuredHandler.last_path, "/api/chat")
        self.assertEqual(OllamaStructuredHandler.last_payload["format"], schema)
        self.assertFalse(OllamaStructuredHandler.last_payload["stream"])
        self.assertEqual(result.usage["total_tokens"], 28)
        self.assertEqual(result.structured_output["transport"], "ollama_native_format_json_schema")

    def test_xgrammar_schema_preflight_lists_documented_unsupported_keywords(self):
        schema = {
            "type": "object",
            "properties": {
                "items": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
                "score": {"type": "number", "multipleOf": 0.1},
            },
        }
        issues = xgrammar_schema_compatibility_issues(schema)
        self.assertIn("$.properties.items.uniqueItems", issues)
        self.assertIn("$.properties.score.multipleOf", issues)

    def test_schema_preflight_blocks_before_post_and_preserves_strict_no_fallback(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        provider = OpenAICompatibleLLMProvider(
            f"http://127.0.0.1:{server.server_port}/v1", "", "model",
            strict_errors=True, selection_mode="strict_direct", selection_name="C · Local vLLM CPU 135M",
        )
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "answer",
                "strict": True,
                "schema": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
            },
        }
        with self.assertRaisesRegex(RuntimeError, "schema_unsupported") as captured:
            asyncio.run(provider.generate(
                system_prompt="s", user_prompt="u", fallback_text="MUST NOT BE RETURNED",
                response_format=response_format,
            ))
        server.shutdown(); server.server_close()
        generation = captured.exception.generation
        self.assertFalse(generation["fallback_used"])
        structured = generation["structured_output"]
        self.assertEqual(structured["failure_class"], "schema_unsupported")
        self.assertFalse(structured["schema_preflight_valid"])
        self.assertIn("$.uniqueItems", structured["schema_preflight_issues"])

    def test_provider_schema_400_is_classified_without_exposing_raw_runtime_error(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), SchemaRejectedHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        provider = OpenAICompatibleLLMProvider(
            f"http://127.0.0.1:{server.server_port}/v1", "", "model",
            strict_errors=True, selection_mode="strict_direct", selection_name="C · Local vLLM CPU 135M",
        )
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": {"type": "object"}},
        }
        with self.assertRaisesRegex(RuntimeError, "schema_unsupported:futureKey") as captured:
            asyncio.run(provider.generate(
                system_prompt="s", user_prompt="u", fallback_text="MUST NOT BE RETURNED",
                response_format=response_format,
            ))
        server.shutdown(); server.server_close()
        structured = captured.exception.generation["structured_output"]
        self.assertEqual(structured["failure_class"], "schema_unsupported")
        self.assertEqual(structured["unsupported_keywords"], ["futureKey"])
        self.assertIn("Unimplemented keys", captured.exception.generation["blocked_reason"])


    def test_dynamic_token_budget_uses_model_context(self):
        Handler.max_model_len = 512
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(f"http://127.0.0.1:{server.server_port}/v1", "", "model")
        result = asyncio.run(provider.generate(
            system_prompt="Правила " * 55,
            user_prompt="Контекст " * 55,
            fallback_text="fallback",
            max_tokens=750,
        ))
        server.shutdown()
        server.server_close()
        self.assertFalse(result.fallback_used)
        self.assertLess(Handler.last_payload["max_tokens"], 750)
        self.assertGreaterEqual(Handler.last_payload["max_tokens"], 16)
        self.assertTrue(result.token_budget["adjusted"])
        self.assertEqual(result.token_budget["context_window"], 512)


    def test_provider_context_400_retries_same_strict_ai_with_smaller_output(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ContextOverflowThenSuccessHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(
            f"http://127.0.0.1:{server.server_port}/v1", "", "model",
            strict_errors=True, selection_mode="strict_direct", selection_name="Local vLLM CPU",
        )
        result = asyncio.run(provider.generate(
            system_prompt="s", user_prompt="u", fallback_text="MUST NOT BE USED", max_tokens=750,
        ))
        server.shutdown()
        server.server_close()
        self.assertEqual(len(ContextOverflowThenSuccessHandler.payloads), 3)
        self.assertEqual(ContextOverflowThenSuccessHandler.payloads[0]["max_tokens"], 750)
        self.assertEqual(ContextOverflowThenSuccessHandler.payloads[1]["max_tokens"], 621)
        self.assertEqual(ContextOverflowThenSuccessHandler.payloads[2]["max_tokens"], 492)
        self.assertEqual(result.text, "Ответ после корректировки бюджета")
        self.assertFalse(result.fallback_used)
        self.assertTrue(result.strict_mode)
        self.assertEqual(result.token_budget["actual_prompt_tokens"], 1557)
        self.assertEqual(result.token_budget["provider_prompt_token_lower_bound"], 1428)
        self.assertEqual(result.token_budget["prompt_token_count_kind"], "provider_usage_exact")
        self.assertEqual(result.token_budget["retry_count"], 2)
        self.assertEqual(len(result.token_budget["context_retry_history"]), 2)
        self.assertTrue(all(row["prompt_tokens_are_lower_bound"] for row in result.token_budget["context_retry_history"]))
        self.assertEqual(result.token_budget["policy"], "provider_context_retry")

    def test_repetition_is_normalized_without_marking_fallback(self):
        Handler.response_text = (
            "## Цель\nПроверить пилот.\n\n"
            "## Следующие шаги\nПровести встречу с владельцем процесса.\n\n"
            "## Следующие шаги\nПровести встречу с владельцем процесса.\n<END>"
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(f"http://127.0.0.1:{server.server_port}/v1", "", "model")
        result = asyncio.run(
            provider.generate(
                system_prompt="s",
                user_prompt="u",
                fallback_text="fallback",
                stop=["<END>"],
                max_output_chars=1000,
            )
        )
        server.shutdown()
        server.server_close()
        self.assertFalse(result.fallback_used)
        self.assertTrue(result.normalized)
        self.assertEqual(result.text.count("Провести встречу с владельцем процесса."), 1)
        self.assertNotIn("<END>", result.text)

    def test_empty_model_response_uses_fallback_with_reason(self):
        Handler.response_text = "   "
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(f"http://127.0.0.1:{server.server_port}/v1", "", "model")
        result = asyncio.run(provider.generate(system_prompt="s", user_prompt="u", fallback_text="fallback"))
        server.shutdown()
        server.server_close()
        self.assertTrue(result.fallback_used)
        self.assertEqual(result.text, "fallback")
        self.assertIn("empty_or_too_short_model_response", result.fallback_reason)

    def test_strict_direct_mode_blocks_instead_of_using_fallback_text(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ErrorHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        provider = OpenAICompatibleLLMProvider(
            f"http://127.0.0.1:{server.server_port}/v1", "", "model",
            strict_errors=True, selection_mode="strict_direct", selection_name="Local vLLM CPU",
        )
        with self.assertRaisesRegex(RuntimeError, "strict_ai_request_blocked:Local vLLM CPU") as captured:
            asyncio.run(provider.generate(system_prompt="s", user_prompt="u", fallback_text="MUST NOT BE RETURNED"))
        self.assertEqual(captured.exception.generation["selection_name"], "Local vLLM CPU")
        self.assertEqual(captured.exception.generation["model"], "model")
        self.assertFalse(captured.exception.generation["fallback_used"])
        server.shutdown()
        server.server_close()

    def test_strict_status_is_explicit(self):
        provider = OpenAICompatibleLLMProvider(
            "http://127.0.0.1:8000/v1", "vllm-local", "model",
            strict_errors=True, selection_mode="strict_direct", selection_name="Local vLLM CPU",
        )
        status = provider.status()
        self.assertTrue(status["strict_errors"])
        self.assertEqual(status["selection_mode"], "strict_direct")
        self.assertEqual(status["selection_name"], "Local vLLM CPU")
        self.assertEqual(status["mode"], "strict_direct")

    def test_status_allows_keyless_local_gateway(self):
        provider = OpenAICompatibleLLMProvider("http://127.0.0.1:1234/v1", "", "local-model", 300)
        status = provider.status()
        self.assertTrue(status["ready"])
        self.assertEqual(status["timeout_seconds"], 300)
        self.assertNotIn("api_key", status)

    def test_strict_probe(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        result = probe_openai_compatible(
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            api_key="secret",
            model="model",
            timeout_seconds=5,
        )
        server.shutdown()
        server.server_close()
        self.assertTrue(result["ok"])
        self.assertEqual(result["model"], "model")
        self.assertEqual(result["gateway_upstream"], "Local vLLM CPU")
        self.assertIn("Проверенный ответ", result["response_preview"])
        self.assertEqual(Handler.last_payload["max_tokens"], 64)


if __name__ == "__main__":
    unittest.main()
