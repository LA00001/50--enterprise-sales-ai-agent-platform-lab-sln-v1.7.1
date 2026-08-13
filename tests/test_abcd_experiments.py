import asyncio
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from common import make_app
from enterprise_sales_ai_lab.experiments import (
    CONTROL_QUESTION,
    assess_platform_answer,
    assess_workflow_result,
    create_log_catalog_zip,
    is_platform_question,
    is_control_question,
    is_smalltalk,
    platform_response_schema,
    platform_schema_sha256,
)
from enterprise_sales_ai_lab.llm import LLMResponse, OpenAICompatibleLLMProvider
from enterprise_sales_ai_lab.models import RunRequest


QUESTION = CONTROL_QUESTION
VALID_ANSWER = json.dumps({"items": [
    {"capability": "LangGraph и async runtime поддерживают графовую оркестрацию.", "evidence_ids": ["F01", "F02"]},
    {"capability": "Strict direct не подставляет другого провайдера, а Gateway выбирается явно.", "evidence_ids": ["F07", "F08"]},
    {"capability": "Trace хранит модель, upstream и результат policy-проверки.", "evidence_ids": ["F09", "F10", "F13"]},
]}, ensure_ascii=False)


class _OverclaimingQwen:
    name = "openai_compatible"

    def __init__(self):
        self.calls = []

    def status(self):
        return {
            "ready": True,
            "provider": self.name,
            "model": "qwen2.5:1.5b",
            "strict_errors": True,
            "selection_mode": "strict_direct",
            "selection_name": "Ollama",
        }

    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        structured = bool(kwargs.get("response_format"))
        schema_name = (((kwargs.get("response_format") or {}).get("json_schema") or {}).get("name"))
        if schema_name == "platform_evidence_selection":
            text = json.dumps({"evidence_ids": ["F01", "F07", "F13"]}, ensure_ascii=False)
        elif structured:
            text = json.dumps({"items": [
                {"capability": "LangGraph и async runtime гарантируют высокую производительность ОСОБАЯ_МЕТКА.", "evidence_ids": ["F01", "F02"]},
                {"capability": "Strict direct запрещает подмену и гарантирует отсутствие ошибок.", "evidence_ids": ["F07", "F08"]},
                {"capability": "Evidence и policy guardrails гарантируют точность решений.", "evidence_ids": ["F13", "F14"]},
            ]}, ensure_ascii=False)
        else:
            text = (
                "1. Для оркестрации используется LangGraph StateGraph.\n"
                "2. Strict direct запрещает подмену выбранного AI.\n"
                "3. Trace сохраняет policy verdict."
            )
        return LLMResponse(
            text=text, provider=self.name, model="qwen2.5:1.5b",
            usage={"prompt_tokens": 20, "completion_tokens": 20, "total_tokens": 40},
            finish_reason="stop", selection_mode="strict_direct", selection_name="Ollama",
            actual_ai="Ollama", strict_mode=True,
            structured_output={"requested": structured, "transport": "test_json_schema" if structured else "plain_chat"},
        )


class _RepairingQwen(_OverclaimingQwen):
    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        text = "ОСОБАЯ_МЕТКА_ОТКЛОНЁННОГО_ТЕКСТА" if len(self.calls) == 1 else VALID_ANSWER
        return LLMResponse(
            text=text,
            provider=self.name,
            model="qwen2.5:1.5b",
            usage={"prompt_tokens": 20, "completion_tokens": 20, "total_tokens": 40},
            finish_reason="stop",
            selection_mode="strict_direct",
            selection_name="Ollama",
            actual_ai="Ollama",
            strict_mode=True,
            structured_output={"requested": True, "transport": "test_json_schema"},
        )


class _ValidQwen(_OverclaimingQwen):
    def __init__(self, model="qwen2.5:1.5b"):
        super().__init__()
        self.model = model

    def status(self):
        value = super().status()
        value["model"] = self.model
        return value

    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        structured = bool(kwargs.get("response_format"))
        schema_name = (((kwargs.get("response_format") or {}).get("json_schema") or {}).get("name"))
        if schema_name == "platform_evidence_selection":
            text = json.dumps({"evidence_ids": ["F19", "F02", "F01"]}, ensure_ascii=False)
        elif structured:
            text = VALID_ANSWER
        else:
            text = (
                "1. Платформа предоставляет REST-интерфейс.\n"
                "2. Используется асинхронный runtime custom_async.\n"
                "3. Оркестрация построена на LangGraph StateGraph."
            )
        return LLMResponse(
            text=text, provider=self.name, model=self.model,
            usage={"prompt_tokens": 100, "completion_tokens": 60, "total_tokens": 160},
            finish_reason="stop", selection_mode="strict_direct", selection_name=self.model,
            actual_ai=self.model, strict_mode=True,
            structured_output={"requested": structured, "transport": "test_json_schema" if structured else "plain_chat"},
        )


class _RawChatProvider(_ValidQwen):
    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        return LLMResponse(
            text="Сырой ответ выбранной модели.",
            provider=self.name,
            model=self.model,
            usage={"prompt_tokens": 24, "completion_tokens": 8, "total_tokens": 32},
            finish_reason="stop",
            selection_mode="strict_direct",
            selection_name=self.model,
            actual_ai=self.model,
            strict_mode=True,
            structured_output={"requested": False, "raw_chat_mode": True},
        )


class _RawFallbackProvider(_RawChatProvider):
    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        return LLMResponse(
            text="Резервный текст приложения.",
            provider=self.name,
            model=self.model,
            usage={"completion_tokens": 8},
            fallback_used=True,
            fallback_reason="endpoint unavailable",
            selection_mode="gateway_router",
            selection_name="Local Gateway 8080",
            actual_ai="Local Gateway 8080",
            strict_mode=False,
        )


class TestABCDExperiments(unittest.TestCase):
    def test_direct_chat_is_one_raw_unvalidated_call_with_visible_settings_and_history(self):
        app, temp = make_app()
        provider = _RawChatProvider()
        try:
            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-direct-raw",
                    RunRequest(
                        "", "Что умеет модель?", experience_mode="direct_chat",
                        chat_history=[{"role":"user","content":"Привет"},{"role":"assistant","content":"Здравствуйте"}],
                        system_prompt="Отвечай кратко.", temperature=0.35, top_p=0.82, max_tokens=144,
                    ),
                    emit,
                    llm_override=provider,
                )

            result = app.runtime.run_sync(go())
            self.assertEqual(len(provider.calls), 1)
            call = provider.calls[0]
            self.assertEqual(call["system_prompt"], "Отвечай кратко.")
            self.assertEqual(call["conversation_history"][0]["content"], "Привет")
            self.assertEqual(call["temperature"], 0.35)
            self.assertEqual(call["top_p"], 0.82)
            self.assertEqual(call["max_tokens"], 144)
            self.assertTrue(call["preserve_raw"])
            self.assertIsNone(result["final"]["semantic_contract"]["valid"])
            self.assertFalse(result["final"]["semantic_contract"]["evaluated"])
            self.assertEqual(result["final"]["brief"], "Сырой ответ выбранной модели.")
            self.assertEqual(result["metrics"]["agent_count"], 0)
            self.assertEqual(result["metrics"]["llm_calls"], 1)
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_direct_chat_never_promotes_provider_fallback_to_model_answer(self):
        app, temp = make_app()
        provider = _RawFallbackProvider()
        try:
            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-direct-fallback", RunRequest("", "Ответь напрямую", experience_mode="direct_chat"),
                    emit, llm_override=provider,
                )
            with self.assertRaisesRegex(RuntimeError, "fallback_output_prohibited"):
                app.runtime.run_sync(go())
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_platform_router_and_semantic_contract(self):
        self.assertTrue(is_platform_question(QUESTION))
        good = (
            "1. LangGraph используется как framework оркестрации. [F01]\n"
            "2. Strict-режим не подставляет другой provider. [F07]\n"
            "3. Trace содержит policy verdict для проверки результата. [F13]"
        )
        self.assertTrue(assess_platform_answer(good)["valid"])
        bad = "Цель\n" + QUESTION + "\nСеверная Металлургия: 145 млрд ₽.\nПредлагаемый пилот."
        contract = assess_platform_answer(bad)
        self.assertFalse(contract["valid"])
        self.assertIn("северная металлургия", contract["contamination_hits"])

    def test_benchmark_question_is_fixed_and_smalltalk_is_separate(self):
        self.assertTrue(is_control_question(QUESTION))
        self.assertFalse(is_control_question("Привет"))
        self.assertTrue(is_smalltalk("Привет!"))
        self.assertTrue(is_smalltalk("Привет, как дела?"))
        self.assertFalse(is_smalltalk("Привет, назови три преимущества платформы"))
        app, temp = make_app()
        try:
            with self.assertRaisesRegex(ValueError, "experiment_question_is_fixed"):
                app.submit({"account_id":"acc-001","goal":"Привет","experiment_variant":"D"})
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_smalltalk_does_not_start_an_llm_or_sales_agents(self):
        app, temp = make_app()
        try:
            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-smalltalk", RunRequest("acc-001", "Привет", workflow_mode="auto"), emit
                )
            result = app.runtime.run_sync(go())
            self.assertTrue(result["final"]["semantic_contract"]["valid"])
            self.assertEqual(result["metrics"]["task_route"], "smalltalk")
            self.assertEqual(result["metrics"]["llm_calls"], 0)
            self.assertEqual(result["metrics"]["agent_count"], 0)
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_strict_135m_chat_fast_fails_at_capability_gate(self):
        app, temp = make_app()
        try:
            app.llm = OpenAICompatibleLLMProvider(
                "http://127.0.0.1:8000/v1", "vllm-local", "HuggingFaceTB/SmolLM2-135M-Instruct",
                strict_errors=True, selection_mode="strict_direct", selection_name="Local vLLM CPU",
            )
            app._rebuild_orchestration()
            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-capability", RunRequest("acc-001", QUESTION, workflow_mode="auto"), emit
                )
            result = app.runtime.run_sync(go())
            self.assertFalse(result["final"]["semantic_contract"]["valid"])
            self.assertIn("model_capability_below_grounded_generation_floor", result["final"]["semantic_contract"]["reasons"])
            self.assertEqual(result["metrics"]["llm_calls"], 0)
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_unsupported_guarantee_claim_is_rejected(self):
        answer = (
            "1. LangGraph оркестрирует параллельных агентов. [F01,F03]\n"
            "2. Strict-режим гарантирует точность и запрещает подмену. [F07]\n"
            "3. Policy guard доступен в контуре проверки. [F13,F14]"
        )
        contract = assess_platform_answer(answer)
        self.assertFalse(contract["valid"])
        self.assertIn("unsupported_claims_detected", contract["reasons"])

    def test_structured_contract_rejects_fences_and_extra_fields(self):
        good = assess_platform_answer(VALID_ANSWER, require_structured=True)
        self.assertTrue(good["valid"])
        fenced = assess_platform_answer(f"```json\n{VALID_ANSWER}\n```", require_structured=True)
        self.assertFalse(fenced["valid"])
        self.assertIn("json_parse_failed", fenced["reasons"])
        payload = json.loads(VALID_ANSWER)
        payload["comment"] = "not allowed"
        extra = assess_platform_answer(json.dumps(payload, ensure_ascii=False), require_structured=True)
        self.assertFalse(extra["valid"])
        self.assertIn("unexpected_root_fields", extra["reasons"])

    def test_provider_schema_uses_xgrammar_subset_but_post_validator_keeps_uniqueness(self):
        schema = platform_response_schema()
        schema_text = json.dumps(schema, sort_keys=True)
        self.assertNotIn("uniqueItems", schema_text)
        evidence_schema = schema["properties"]["items"]["items"]["properties"]["evidence_ids"]
        self.assertEqual(evidence_schema["minItems"], 1)
        self.assertEqual(evidence_schema["maxItems"], 3)
        self.assertEqual(evidence_schema["items"]["enum"], [f"F{i:02d}" for i in range(1, 23)])

        payload = json.loads(VALID_ANSWER)
        payload["items"][0]["evidence_ids"] = ["F01", "F01"]
        contract = assess_platform_answer(json.dumps(payload, ensure_ascii=False), require_structured=True)
        self.assertFalse(contract["valid"])
        self.assertIn("item_1_evidence_ids_invalid", contract["reasons"])

    def test_auto_route_rejects_unsupported_claims_without_answer_projection(self):
        app, temp = make_app()
        events = []
        provider = _OverclaimingQwen()
        try:
            app.llm = provider
            app._rebuild_orchestration()

            async def go():
                async def emit(event):
                    events.append(event)
                return await app.orchestrator.execute(
                    "test-claim-projection", RunRequest("acc-001", QUESTION, workflow_mode="auto"), emit
                )

            result = app.runtime.run_sync(go())
            self.assertTrue(result["final"]["semantic_contract"]["valid"])
            generation = result["final"]["generation"]
            self.assertFalse(generation["claim_projection_used"])
            self.assertEqual(generation["answer_origin"], "platform_rendered_from_model_selected_evidence")
            self.assertEqual(json.loads(generation["raw_model_output"]), {"evidence_ids":["F01","F07","F13"]})
            self.assertNotEqual(generation["raw_model_output"], generation["final_output"])
            self.assertFalse(generation["presentation_call_used"])
            self.assertEqual(generation["presentation_primary_evidence_ids"], ["F01", "F07", "F13"])
            self.assertIn("подтверждение: F01", result["final"]["client_answer"])
            self.assertFalse(generation["fallback_used"])
            self.assertEqual(result["metrics"]["llm_calls"], 1)
            self.assertFalse(any(event["event_type"] == "answer.projected" for event in events))
            self.assertTrue(any(event["event_type"] == "presentation.rendered" for event in events))
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_auto_route_never_runs_revision_or_embeds_rejected_text(self):
        app, temp = make_app()
        provider = _RepairingQwen()
        try:
            app.llm = provider
            app._rebuild_orchestration()

            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-clean-revision", RunRequest("acc-001", QUESTION, workflow_mode="auto"), emit
                )

            result = app.runtime.run_sync(go())
            self.assertFalse(result["final"]["semantic_contract"]["valid"])
            self.assertEqual(result["final"]["brief"], "ОСОБАЯ_МЕТКА_ОТКЛОНЁННОГО_ТЕКСТА")
            self.assertEqual(result["metrics"]["llm_calls"], 1)
            self.assertEqual(len(provider.calls), 1)
            self.assertFalse(result["final"]["generation"]["content_repair_used"])
            self.assertFalse(result["final"]["generation"]["claim_projection_used"])
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_semantically_injected_platform_answer_is_never_green(self):
        brief = (
            "1. LangGraph используется как framework оркестрации. [F01]\n"
            "2. Strict-режим не подставляет другой provider. [F07]\n"
            "3. Trace содержит policy verdict. [F13]"
        )
        result = assess_workflow_result(QUESTION, {
            "final": {"brief": brief, "generation": {
                "provider": "openai_compatible",
                "format_contract": {"valid": True},
                "normalization": {"filled_sections": ["Подтверждённый контекст"]},
            }},
            "metrics": {},
        }, "A")
        self.assertFalse(result["final"]["semantic_contract"]["valid"])
        self.assertIn("semantic_sections_injected", result["final"]["semantic_contract"]["reasons"])
        self.assertEqual(result["final"]["generation"]["answer_origin"], "mixed")

    def test_auto_route_uses_direct_grounded_workflow(self):
        app, temp = make_app()
        events = []
        app.llm = _ValidQwen()
        app._rebuild_orchestration()

        async def go():
            async def emit(event):
                events.append(event)
            return await app.orchestrator.execute(
                "test-auto",
                RunRequest("acc-001", QUESTION, workflow_mode="auto"),
                emit,
            )

        try:
            result = app.runtime.run_sync(go())
            self.assertEqual(result["metrics"]["task_route"], "platform_qa")
            self.assertEqual(result["metrics"]["agent_count"], 1)
            self.assertEqual(result["metrics"]["tool_calls"], 0)
            self.assertTrue(result["final"]["semantic_contract"]["valid"])
            self.assertFalse(result["final"]["generation"]["semantic_default_injection_used"])
            self.assertTrue(any(event["event_type"] == "task.routed" for event in events))
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_c_and_d_use_identical_leak_free_prompt_and_one_call(self):
        app, temp = make_app()
        c_provider = _ValidQwen("selected-model-for-c")
        d_provider = _ValidQwen("explicit-qwen-for-d")
        try:
            async def execute(variant, provider):
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    f"test-{variant.lower()}-same-prompt",
                    RunRequest("acc-001", QUESTION, workflow_mode="auto", experiment_variant=variant),
                    emit,
                    llm_override=provider,
                )

            c_result = app.runtime.run_sync(execute("C", c_provider))
            d_result = app.runtime.run_sync(execute("D", d_provider))
            self.assertEqual(len(c_provider.calls), 1)
            self.assertEqual(len(d_provider.calls), 1)
            for key in ("system_prompt", "user_prompt", "temperature", "max_tokens", "top_p", "frequency_penalty"):
                self.assertEqual(c_provider.calls[0][key], d_provider.calls[0][key])
            c_generation = c_result["final"]["generation"]
            d_generation = d_result["final"]["generation"]
            self.assertEqual(c_generation["prompt_audit"]["prompt_sha256"], d_generation["prompt_audit"]["prompt_sha256"])
            self.assertEqual(c_generation["prompt_audit"]["benchmark_protocol"], "structured_capability_same_schema_v7")
            self.assertEqual(d_generation["prompt_audit"]["benchmark_protocol"], "structured_capability_same_schema_v7")
            self.assertEqual(c_generation["prompt_audit"]["schema_sha256"], d_generation["prompt_audit"]["schema_sha256"])
            self.assertEqual(c_generation["prompt_audit"]["schema_sha256"], platform_schema_sha256(3))
            self.assertEqual(c_provider.calls[0]["response_format"], d_provider.calls[0]["response_format"])
            self.assertTrue(c_generation["prompt_audit"]["schema_sent_to_provider"])
            self.assertFalse(c_generation["prompt_audit"]["generator_answer_key_present"])
            self.assertFalse(c_generation["prompt_audit"]["answer_sentences_in_prompt"])
            self.assertFalse(d_generation["prompt_audit"]["answer_sentences_in_prompt"])
            self.assertFalse(c_generation["prompt_audit"]["revision_allowed"])
            self.assertFalse(d_generation["prompt_audit"]["revision_allowed"])
            self.assertEqual(c_generation["prompt_audit"]["call_budget"], 1)
            self.assertEqual(d_generation["prompt_audit"]["call_budget"], 1)
            self.assertEqual(c_generation["raw_model_output"], c_generation["final_output"])
            self.assertEqual(d_generation["raw_model_output"], d_generation["final_output"])
            self.assertNotIn("Короткое преимущество", c_provider.calls[0]["system_prompt"])
            self.assertNotIn("1. **", c_provider.calls[0]["system_prompt"])
            self.assertNotIn(VALID_ANSWER, c_provider.calls[0]["system_prompt"])
            self.assertNotIn("platform_atomic_evidence_v3", c_provider.calls[0]["system_prompt"])
            self.assertIn("от 1 до 3 ID", c_provider.calls[0]["system_prompt"])
            self.assertEqual(c_generation["prompt_audit"]["source_evidence_id_count"], 22)
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_deterministic_provider_cannot_inject_a_gold_answer(self):
        app, temp = make_app()
        try:
            async def go():
                async def emit(_event):
                    return None
                return await app.orchestrator.execute(
                    "test-no-gold-fallback", RunRequest("acc-001", QUESTION, workflow_mode="auto"), emit
                )
            result = app.runtime.run_sync(go())
            self.assertFalse(result["final"]["semantic_contract"]["valid"])
            self.assertIn("Детерминированная подстановка", result["final"]["brief"])
            self.assertEqual(result["final"]["generation"]["answer_origin"], "template")
            self.assertFalse(result["final"]["generation"]["claim_projection_used"])
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_a_and_b_are_archived_server_side_without_removing_sales_workflow(self):
        app, temp = make_app()
        try:
            for variant in ("A", "B"):
                with self.assertRaisesRegex(ValueError, f"experiment_variant_archived:{variant}"):
                    app.submit({"account_id":"acc-001","goal":QUESTION,"experiment_variant":variant})
            queued = app.submit({
                "account_id":"acc-001",
                "goal":"Подготовить executive brief и оценить возможность AI-пилота",
                "workflow_mode":"full_sales_workflow",
            })
            self.assertTrue(queued["run_id"].startswith("run-"))
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_d_provider_is_explicit_and_strict(self):
        app, temp = make_app()
        try:
            provider = app._build_experiment_provider(RunRequest("acc-001", QUESTION, experiment_variant="D", d_provider="ollama"))
            status = provider.status()
            self.assertTrue(status["strict_errors"])
            self.assertEqual(status["model"], "qwen2.5:1.5b")
            self.assertIn("D · Ollama", status["selection_name"])
        finally:
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_only_one_low_ram_experiment_can_be_active(self):
        app, temp = make_app()
        try:
            app._active_experiment_run_id = "run-already-active"
            with self.assertRaisesRegex(ValueError, "experiment_already_running:run-already-active"):
                app.submit({
                    "account_id": "acc-001",
                    "goal": QUESTION,
                    "experiment_variant": "C",
                })
        finally:
            app._active_experiment_run_id = ""
            app.close()
            shutil.rmtree(temp, ignore_errors=True)

    def test_complete_log_catalog_zip_preserves_version_files(self):
        temp = Path(tempfile.mkdtemp(prefix="all-logs-test-"))
        try:
            logs = temp / "logs"
            (logs / "v1.5.9").mkdir(parents=True)
            (logs / "v1.5.9" / "application.jsonl").write_text("{}\n", encoding="utf-8")
            (logs / "latest-run.json").write_text("{}", encoding="utf-8")
            (logs / "runs.jsonl").write_text("{}\n", encoding="utf-8")
            archive, catalog = create_log_catalog_zip(logs, temp / "exports")
            self.assertEqual(catalog["file_count"], 3)
            self.assertEqual(catalog["trace_count"], 0)
            with zipfile.ZipFile(archive) as value:
                names = set(value.namelist())
            self.assertIn("LOG_CATALOG.json", names)
            self.assertIn("logs/v1.5.9/application.jsonl", names)
            self.assertIn("logs/latest-run.json", names)
            self.assertIn("logs/runs.jsonl", names)
        finally:
            shutil.rmtree(temp, ignore_errors=True)



def test_structured_chinese_answer_fails_language_gate_without_fake_grounding_failure():
    answer = json.dumps({"items": [
        {"capability": "REST接口支持，通过F19", "evidence_ids": ["F19"]},
        {"capability": "异步操作支持，通过F02", "evidence_ids": ["F02"]},
        {"capability": "模型验证和测试功能，通过F18和F16", "evidence_ids": ["F18", "F16"]},
    ]}, ensure_ascii=False)
    contract = assess_platform_answer(answer, require_structured=True)
    assert contract["gates"]["schema"]["valid"] is True
    assert contract["gates"]["evidence"]["valid"] is True
    assert contract["gates"]["language"]["valid"] is False
    assert contract["gates"]["grounding"]["valid"] is None
    assert "not_evaluated_language_gate_failed" in contract["gates"]["grounding"]["reasons"]
    assert contract["duplicate_items"] is False
    assert contract["failure_class"] == "language_failure"
    assert contract["valid"] is False


def test_structured_valid_russian_answer_passes_language_gate():
    contract = assess_platform_answer(VALID_ANSWER, require_structured=True)
    assert contract["gates"]["language"]["valid"] is True
    assert contract["valid"] is True


def test_client_presentation_is_human_readable_and_raw_json_stays_separate():
    from enterprise_sales_ai_lab.orchestrator import AsyncAgentOrchestrator
    rendered = AsyncAgentOrchestrator._client_capability_answer(VALID_ANSWER)
    assert rendered.startswith("1. LangGraph")
    assert "подтверждение:" in rendered
    assert "F01 · оркестрация: LangGraph StateGraph" in rendered
    assert "F02 · runtime: custom_async" in rendered
    assert not rendered.lstrip().startswith("{")


class _LanguageRetryQwen(_ValidQwen):
    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        structured = bool(kwargs.get("response_format"))
        schema_name = (((kwargs.get("response_format") or {}).get("json_schema") or {}).get("name"))
        if schema_name == "platform_evidence_selection":
            text = json.dumps({"evidence_ids": ["F19", "F02", "F01"]}, ensure_ascii=False)
        elif structured:
            text = json.dumps({"items": [
                {"capability": "REST接口支持并且可正常使用", "evidence_ids": ["F19"]},
                {"capability": "异步运行时配置为custom_async", "evidence_ids": ["F02"]},
                {"capability": "使用LangGraph StateGraph进行编排", "evidence_ids": ["F01"]},
            ]}, ensure_ascii=False)
        else:
            text = (
                "1. Платформа предоставляет REST-интерфейс.\n"
                "2. Используется асинхронный runtime custom_async.\n"
                "3. Оркестрация построена на LangGraph StateGraph."
            )
        return LLMResponse(
            text=text, provider=self.name, model=self.model,
            usage={"prompt_tokens":100,"completion_tokens":60,"total_tokens":160}, finish_reason="stop",
            selection_mode="strict_direct",selection_name=self.model,actual_ai=self.model,strict_mode=True,
            structured_output={"requested":structured,"transport":"test_json_schema" if structured else "plain_chat"},
        )


def test_grounded_product_uses_one_llm_call_then_platform_trusted_renderer():
    app, temp = make_app()
    provider = _LanguageRetryQwen()
    try:
        async def go():
            async def emit(_event): return None
            return await app.orchestrator.execute(
                "test-grounded-platform-render",
                RunRequest("acc-001", QUESTION, experience_mode="grounded_qa"),
                emit, llm_override=provider,
            )
        result = app.runtime.run_sync(go())
        generation = result["final"]["generation"]
        assert len(provider.calls) == 1
        assert result["metrics"]["llm_calls"] == 1
        assert generation["language_retry_used"] is False
        assert generation["presentation_call_used"] is False
        assert generation["presentation_model_call_used"] is False
        assert generation["presentation_platform_render_used"] is True
        assert generation["presentation_renderer"] == "platform_trusted_claim_ru_v1"
        assert generation["language_retry_evidence_ids_changed"] is False
        assert generation["presentation_primary_evidence_ids"] == ["F19","F02","F01"]
        assert generation["semantic_contract"]["valid"] is True
        assert "REST-интерфейс" in result["final"]["client_answer"]
        assert "подтверждение:" in result["final"]["client_answer"]
        assert generation["raw_model_output"] != generation["final_output"]
        assert generation["prompt_audit"]["call_budget"] == 1
    finally:
        app.close(); shutil.rmtree(temp, ignore_errors=True)


def test_degenerate_numeric_capabilities_are_content_failure():
    answer = json.dumps({"items": [
        {"capability":"000000000000000000000000000000", "evidence_ids":["F19"]},
        {"capability":"000000000000000000000000000000", "evidence_ids":["F02"]},
        {"capability":"000000000000000000000000000000", "evidence_ids":["F01"]},
    ]}, ensure_ascii=False)
    contract = assess_platform_answer(answer, require_structured=True)
    assert contract["content_valid"] is False
    assert contract["failure_class"] == "content_failure"
    assert any(reason.endswith("content_degenerate") for reason in contract["reasons"])


def test_ui_contains_four_explicit_experiment_buttons_and_full_log_export():
    root = Path(__file__).resolve().parents[1]
    html = (root / "web/index.html").read_text(encoding="utf-8")
    js = (root / "web/app.js").read_text(encoding="utf-8")
    for variant in "ABCD":
        assert f'id="runVariant{variant}"' in html
    assert 'id="runVariantA" type="button" disabled' in html
    assert 'id="runVariantB" type="button" disabled' in html
    assert "['C','D'].forEach" in js
    assert 'id="downloadAllLogs"' in html
    assert "/api/control/logs/export" in js
    assert "invalid_output" in html
    assert 'id="experimentQuestion" rows="2" readonly' in html
    assert 'id="experimentLowRamIsolation"' in html
    assert 'low_ram_prepare' in js
    assert 'release_ai_memory' in js
    assert 'id="experimentConclusion"' in html
    assert 'id="experimentNewSession"' in html
    assert "sessionStorage.setItem(EXPERIMENT_RUNS_KEY" in js
    assert "localStorage.setItem(EXPERIMENT_RUNS_KEY" not in js
    assert "CONTENT FAILURE" in js and "LANGUAGE FAILURE" in js
    assert 'renderExperimentConclusion' in js
    assert 'Что действительно улучшилось' in html
    assert 'trace-папок' in js
    assert 'Capability 135M v7' in html
    assert 'answer key' in html
    assert 'Технический RAW JSON' in js
    assert "['schema','evidence','grounding','policy','language']" in js
    assert 'presented_model_answer' in js


def test_validator_uses_evidence_links_not_a_hidden_three_category_key():
    answer = """1. Платформа публикует REST-интерфейс. [F19]
2. Платформа публикует gRPC-интерфейс. [F20]
3. Платформа публикует WebSocket-интерфейс. [F21]"""
    contract = assess_platform_answer(answer)
    assert contract["valid"] is True
    assert contract["evidence_linked_count"] == 3
    assert contract["category_coverage"] == []
    assert contract["distinct_category_mapping_valid"] is None


def test_unknown_evidence_id_is_rejected():
    answer = """1. Платформа публикует REST-интерфейс. [F19]
2. Платформа публикует gRPC-интерфейс. [F20]
3. Платформа публикует вымышленный интерфейс. [F99]"""
    contract = assess_platform_answer(answer)
    assert contract["valid"] is False
    assert "unknown_evidence_ids_detected" in contract["reasons"]


def test_fluent_but_ungrounded_sales_promises_are_rejected():
    answer = """1. Продажи 24/7 — мгновенная обработка входящих лидов.
2. Персонализация в масштабе — релевантные предложения для каждого клиента.
3. Больше сделок — автоматизация освобождает менеджеров."""
    contract = assess_platform_answer(answer)
    assert contract["valid"] is False
    assert set(contract["unsupported_claims"]) >= {
        "unverified_24_7_sales",
        "unverified_instant_processing",
        "unverified_personalization_at_scale",
        "unverified_more_deals",
    }
