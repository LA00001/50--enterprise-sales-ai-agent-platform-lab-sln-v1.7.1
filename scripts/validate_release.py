from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.7.1"
REQUIRED = [
    "47-enterprise-sales-ai-agent-platform-lab.sln",
    "INSTALL_AND_START.cmd",
    "COLLECT_DIAGNOSTICS.cmd",
    "COLLECT_DIAGNOSTICS.ps1",
    "README.md",
    "README_FIRST.txt",
    "VERSION",
    "Dockerfile",
    "docker-compose.yml",
    "src/enterprise_sales_ai_lab/application.py",
    "src/enterprise_sales_ai_lab/orchestrator.py",
    "src/enterprise_sales_ai_lab/experiments.py",
    "src/enterprise_sales_ai_lab/llm.py",
    "src/enterprise_sales_ai_lab/control_plane.py",
    "src/enterprise_sales_ai_lab/storage.py",
    "src/enterprise_sales_ai_lab/langgraph_runtime.py",
    "services/grpc_service.py",
    "services/kafka_worker.py",
    "services/rabbitmq_worker.py",
    "services/taskiq_worker.py",
    "contracts/proto/agent_orchestrator.proto",
    "deploy/k8s/deployment.yaml",
    "deploy/openshift/route.yaml",
    "web/index.html",
    "web/app.js",
    "web/styles.css",
    "web/platform-maturity-reference.txt",
    "data/platform_qa_eval_v2.json",
    "docs/RELEASE_1.7.1.md",
    "docs/VERSION_EVOLUTION_v1.7.1.xlsx",
    "docs/VERSION_EVOLUTION_v1.7.1.csv",
    "docs/VERSION_EVOLUTION.md",
    "RELEASE_1.7.1.md",
    "VERSION_EVOLUTION_v1.7.1.xlsx",
    "CUMULATIVE_HISTORY_TO_v1.7.1.md",
    "SHA-256.txt",
    "docs/PLATFORM_QA_EVAL_V2.md",
    "docs/REAL_WINDOWS_MATRIX_v1.6.16_BASELINE.md",
    "docs/REAL_WINDOWS_MATRIX_v1.6.17_BASELINE.md",
    "docs/REAL_WINDOWS_MATRIX_v1.7.0_BASELINE.md",
    "docs/GITHUB_RC_ACCEPTANCE_v1.7.1.md",
    "docs/RAW_MODEL_COMPARISON.md",
    "docs/DEMO_SCOPE_AND_ROADMAP.md",
    "docs/INSTALLATION_AND_RESOURCE_MAP.md",
    "docs/WSL_DISK_RUNBOOK.md",
    "docs/FULL_ONE_CLICK_BUILD_GUIDE.md",
    "scripts/package_release.py",
    "scripts/run_platform_eval_v2.py",
    "scripts/wsl/vllm_cpu.sh",
]


missing = [relative for relative in REQUIRED if not (ROOT / relative).exists()]
if missing:
    raise SystemExit(f"missing release files: {missing}")

version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
assert version == VERSION
assert f'__version__ = "{VERSION}"' in (ROOT / "src/enterprise_sales_ai_lab/version.py").read_text(encoding="utf-8")
launcher = (ROOT / "launcher/EnterpriseSalesAIAgentLab.Launcher/Program.cs").read_text(encoding="utf-8")
assert f'LauncherBuildVersion = "{VERSION}"' in launcher
assert "ReadProjectVersion" in launcher and "Несовпадение версий" in launcher

for path in (ROOT / "data").glob("*.json"):
    json.loads(path.read_text(encoding="utf-8"))
for path in ROOT.rglob("*.py"):
    compile(path.read_text(encoding="utf-8"), str(path), "exec")

index = (ROOT / "web/index.html").read_text(encoding="utf-8")
app_js = (ROOT / "web/app.js").read_text(encoding="utf-8")
application = (ROOT / "src/enterprise_sales_ai_lab/application.py").read_text(encoding="utf-8")
orchestrator = (ROOT / "src/enterprise_sales_ai_lab/orchestrator.py").read_text(encoding="utf-8")
experiments = (ROOT / "src/enterprise_sales_ai_lab/experiments.py").read_text(encoding="utf-8")
control = (ROOT / "src/enterprise_sales_ai_lab/control_plane.py").read_text(encoding="utf-8")
storage = (ROOT / "src/enterprise_sales_ai_lab/storage.py").read_text(encoding="utf-8")
packager = (ROOT / "scripts/package_release.py").read_text(encoding="utf-8")
wsl = (ROOT / "scripts/wsl/vllm_cpu.sh").read_text(encoding="utf-8")

# Four intentionally separate product experiences.
for mode in ("direct_chat", "grounded_qa", "sales_agents"):
    assert f'data-chat-mode="{mode}"' in index
    assert mode in application and mode in orchestrator
assert "Direct AI Chat" in index and "Grounded Answer" in index and "AI Agents" in index
assert "Direct AI Chat — всё, что нативные приложения" in index
assert "conversation_history=request.chat_history" in orchestrator
assert "preserve_raw=True" in orchestrator
assert "direct_chat_unvalidated_v1" in orchestrator
assert "fallback_output_prohibited" in orchestrator
assert "client_answer" in orchestrator
assert "run.final && run.final.client_answer" in app_js
assert "presented_model_answer" in orchestrator and "presented_model_answer" in app_js
assert "Технический RAW JSON" in app_js

# Honest C/D v7: A/B disabled, same schema/prompt, no answer key or repair path.
for variant in "ABCD":
    assert f'id="runVariant{variant}"' in index
assert 'id="runVariantA" type="button" disabled' in index
assert 'id="runVariantB" type="button" disabled' in index
assert "Capability 135M v7" in index and "Проверить C v7" in index and "Проверить D v7" in index
assert "grounded_structured_one_call_v7" in orchestrator
assert "structured_capability_same_schema_v7" in orchestrator
assert "platform_capability_evidence_json_v3" in orchestrator
assert "generator_answer_key_present':False" in orchestrator
assert "allow_revision=False" in orchestrator
assert "claim_projection_used':False" in orchestrator
assert '"uniqueItems"' not in experiments
assert "len(evidence_ids) != len(set(evidence_ids))" in experiments
assert '"maxItems": 3' in experiments
assert '"enum": sorted(PLATFORM_EVIDENCE_IDS)' in experiments
assert '"schema": "platform_atomic_evidence_v3"' not in experiments
assert '"capability"' in experiments
for gate in ("schema", "evidence", "grounding", "policy", "language"):
    assert f'"{gate}"' in experiments
assert "stable shuffled evidence" in (ROOT / "docs/RELEASE_1.6.8.md").read_text(encoding="utf-8")


# v1.7.1 session/evaluator/product-language integrity.
assert "experimentNewSession" in index
assert "sessionStorage.setItem(EXPERIMENT_RUNS_KEY" in app_js
assert "localStorage.setItem(EXPERIMENT_RUNS_KEY" not in app_js
assert "CONTENT FAILURE" in app_js and "LANGUAGE FAILURE" in app_js
assert "_normalize_capability_for_duplicate" in experiments and "unicodedata.normalize" in experiments
assert "content_failure" in experiments and "language_failure" in experiments
assert "presentation.rendered" in orchestrator
assert "llm.presentation.completed" not in orchestrator
assert "language_retry_evidence_ids_changed" in orchestrator
assert "variant=='AUTO_C'" in orchestrator
assert "подтверждение:" in orchestrator
assert "Всегда отвечай на русском языке" in index
assert "Запустить LM Studio Server здесь" in app_js
assert "lmstudio_server_start" in app_js and "lmstudio_server_start" in control
assert "lms server start" in control or "'server', 'start'" in control or '"server", "start"' in control

# v1.7.1 product boundaries, Direct history/context preflight and matrix runner.
llm = (ROOT / "src/enterprise_sales_ai_lab/llm.py").read_text(encoding="utf-8")
server = (ROOT / "src/enterprise_sales_ai_lab/server.py").read_text(encoding="utf-8")
assert "directChatHistories" in app_js
assert "У каждого AI своя история" in app_js
assert "history_messages_trimmed" in llm and "history_trimmed_before_http" in llm
assert "drop_oldest_history_from_payload" in llm
assert "evidence_selection_then_platform_trusted_render_v4" in orchestrator
assert "product_evidence_selection_v1" in orchestrator
assert "presentation_model_provenance_id_forbidden" in orchestrator
assert "platform_qa_agents_v1" in orchestrator and "platform_grounding_verifier" in orchestrator
assert "emit_lifecycle=False" in orchestrator
assert "presentation_primary_evidence_ids" in orchestrator
assert "product_evidence_selection_format" in orchestrator and "platform_evidence_selection" in experiments
assert "presentation_plain_chat" in orchestrator
assert "presentation_model_call_used" in orchestrator and "presentation_platform_render_used" in orchestrator
assert "grounded_platform_qa_v11" in orchestrator
assert "grounded_evidence_selection_platform_render_v1" in orchestrator
assert "grounded_platform_render_v1" in orchestrator
assert "platform_trusted_claim_ru_v1" in orchestrator
assert "'call_budget':1" in orchestrator
assert "presentation_numbering_owner" in orchestrator
assert "PRODUCT_EVIDENCE_CLAIMS_RU" in experiments and "PRODUCT_GROUNDING_GROUPS" in experiments
assert "parser_strategy" in orchestrator and "sentence_split" in orchestrator
assert "'valid':None,'evaluated':False" in orchestrator
assert 'id="matrix3Start"' in index and 'id="matrix3Stop"' in index and 'id="matrix3Export"' in index
assert "Контрольная матрица 3×3" in index
assert "def start_matrix" in application and "def export_matrix" in application
assert "matrix_run_id" in application and "matrix.cell.completed" in application
assert "matrix.json" in application and "events.jsonl" in application and "REPORT.md" in application
assert "raw_completed_unvalidated" in application and "raw_degraded" in application and "validated_pass" in application
assert "llm_prompt_tokens_total" in application and "llm_completion_tokens_total" in application and "llm_total_tokens_total" in application
assert "/api/matrix/3x3" in server
assert "Model Evaluation Lab · C / D" in index
assert "9/9 означает, что все ячейки обработаны" in index
assert "validated_pass_target" in application and "acceptance_ready" in application
assert "GITHUB RC READY" in app_js
assert "d_provider=str(payload.get('d_provider',''))" in application
assert "legacy benchmark-only selector must not pollute product/matrix trace" in application
assert "max_tokens=(160 if cell" in application

# Trace/evidence and disk lifecycle boundaries.
assert "one_trace_per_directory_v2" in storage
assert "version_logs / \"traces\"" in (ROOT / "src/enterprise_sales_ai_lab/config.py").read_text(encoding="utf-8")
assert "trace.json" in storage and "events.jsonl" in storage
assert "wsl_vhdx=$wslVhdx" in control
assert "snapshot_before" in control and "snapshot_after" in control
assert 'prepare_local_vllm = provider_priority in {"auto", "vllm_cpu"}' in control
assert "WSL2 не изменялся: выбран внешний AI" in control

# Persistent inference lifecycle: UI/release restart must not equal Stop-all.
assert "prepare_shutdown(self, *, release_ai: bool=True)" in application
assert "ui_stopped_ai_preserved" in application
assert "persistent_ai_runtimes_preserved=true" in application
assert "releaseAiRuntimes: false" in launcher
assert "releaseAiRuntimes: userRequested" in launcher
assert "legacy_release_handoff preserve_ai=true" in launcher
assert "serverVersion >= new System.Version(1, 6, 11)" in launcher
assert "vllm_cpu_fast_path=runtime_and_model_ready" in control
assert "runtime-ready" in wsl
assert "skipping pip/setuptools reinstall" in wsl
assert "model snapshot already prepared; skipping Hugging Face network/cache verification" in wsl
assert "vllmCpuSetupLabel" in index and "vllmCpuSetupStamp" in index
assert "clientResourceDetails" in index and "snapshot.windows" in app_js
assert "VHDX растёт" in index
assert "HCS/ERROR_SHARING_VIOLATION" in (ROOT / "docs/WSL_DISK_RUNBOOK.md").read_text(encoding="utf-8")

# Zero-thought startup attach and timestamped maintenance states.
assert "auto_attach_existing_ai" in control
assert "startup_auto_attach_existing_only" in control
assert "installs_started" in control and "cold_model_start_started" in control
assert "ai-readiness.json" in control
assert "/api/control/startup/attach" in (ROOT / "src/enterprise_sales_ai_lab/server.py").read_text(encoding="utf-8")
assert "ГОТОВО · ПЕРЕУСТАНАВЛИВАТЬ НЕ НУЖНО" in app_js
assert "УСТАНОВЛЕНО · НУЖНО ТОЛЬКО ЗАПУСТИТЬ" in app_js
assert "ОШИБКА · НУЖНО ВОССТАНОВИТЬ / ПЕРЕУСТАНОВИТЬ" in app_js
assert "Проверено:" in app_js
assert "autoAttachExistingAI" in app_js
assert "vllm_cpu_max_model_len" in app_js and "actual_max_model_len" in control

# v1.7.1 inline Local vLLM recovery/start in Client Workspace.
assert "startInlineVllmFromProviderCard" in app_js
assert 'data-provider-action="vllm-start"' in app_js
assert "inlineVllmJobActive" in app_js
assert "provider-inline-progress" in app_js
assert "Запустить Local vLLM здесь" in app_js
assert "вкладку One-click Setup открывать не нужно" in app_js
assert "client-provider-card.starting" in (ROOT / "web/styles.css").read_text(encoding="utf-8")

# One-click, current version and current evidence ledger.
assert "full_bootstrap" in control and "installation-receipt.json" in control and "resource-samples.jsonl" in control
assert "HF_HUB_OFFLINE=\"1\"" in wsl and "TRANSFORMERS_OFFLINE=\"1\"" in wsl
assert "docs/VERSION_EVOLUTION_v1.7.1.xlsx" in packager
for companion in ("VERSION_EVOLUTION_v1.7.1.xlsx", "CUMULATIVE_HISTORY_TO_v1.7.1.md", "RELEASE_1.7.1.md", "SHA-256.txt"):
    assert companion in packager
assert "root_flat" in packager
assert "Контрольная точка v1.7.1" in index
assert "matrix-47f5d5042e1a" in (ROOT / "docs/REAL_WINDOWS_MATRIX_v1.6.16_BASELINE.md").read_text(encoding="utf-8")
assert "Выполнено в v1.7.1" in index
assert "12.08.2026" in index
assert "Предстоит · зафиксировано" in index

# Canonical 8,369-character maturity explanation stays byte-audited.
reference = (ROOT / "web/platform-maturity-reference.txt").read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
assert len(reference) == 8369
assert hashlib.sha256(reference.encode("utf-8")).hexdigest() == "d5fcda70e44a5f02ae977a8b3d0c870516ac0afa8239215692e339919c0964f0"

baseline170 = (ROOT / "docs/REAL_WINDOWS_MATRIX_v1.7.0_BASELINE.md").read_text(encoding="utf-8")
assert "matrix-1ad6eb060732" in baseline170 and "GROUNDING FAILURE" in baseline170
assert "presentation_model_call_used':False" in orchestrator
assert "presentation_platform_render_used':platform_render_used" in orchestrator
assert "presentation_renderer':'platform_trusted_claim_ru_v1" in orchestrator
assert "Product Grounded Answer v11 / v1.7.1 RC-fix" in orchestrator

eval_suite = json.loads((ROOT / "data/platform_qa_eval_v2.json").read_text(encoding="utf-8"))
assert eval_suite["protocol"] == "structured_capability_same_schema_v7"
assert len(eval_suite["cases"]) >= 24
assert eval_suite["decision_rule"]["status"] == "provisional_until_real_windows_runs"

print(
    f"release validation ok: {len(REQUIRED)} required files, Python/JSON valid, "
    "product mode boundaries, per-AI Direct history/context preflight, one-call grounded platform rendering, sequential 3x3 matrix logging/export, C/D v7 lab gates, inline Local vLLM start, persistent lifecycle, WSL self-heal and embedded release evidence present"
)
