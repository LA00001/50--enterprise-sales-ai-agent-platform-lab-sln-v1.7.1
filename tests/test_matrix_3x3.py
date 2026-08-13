from pathlib import Path


def test_matrix_ui_api_and_logging_contracts_are_visible():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'web/index.html').read_text(encoding='utf-8')
    js = (root / 'web/app.js').read_text(encoding='utf-8')
    server = (root / 'src/enterprise_sales_ai_lab/server.py').read_text(encoding='utf-8')
    app = (root / 'src/enterprise_sales_ai_lab/application.py').read_text(encoding='utf-8')
    assert 'id="matrix3Start"' in html
    assert 'id="matrix3Stop"' in html
    assert 'id="matrix3Export"' in html
    assert 'Контрольная матрица 3×3' in html
    assert '/api/matrix/3x3' in js
    assert '/api/matrix/3x3/latest' in js
    assert '/api/matrix/3x3' in server
    assert 'def start_matrix' in app
    assert 'def export_matrix' in app
    assert "'vllm_cpu','Local vLLM CPU · SmolLM2-135M'" in app
    assert "('direct_chat','Direct AI Chat'),('grounded_qa','Grounded Answer'),('sales_agents','AI Agents')" in app
    assert "'matrix_json'" in app and "'events_jsonl'" in app and "'cell_dir'" in app
    assert "'capability_blocked'" in app
    assert "matrix_run_id" in html
    assert 'events.jsonl' in html
    assert 'REPORT.md' in html


def test_product_boundaries_and_direct_history_contracts_are_visible():
    root = Path(__file__).resolve().parents[1]
    html = (root / 'web/index.html').read_text(encoding='utf-8')
    js = (root / 'web/app.js').read_text(encoding='utf-8')
    llm = (root / 'src/enterprise_sales_ai_lab/llm.py').read_text(encoding='utf-8')
    orchestrator = (root / 'src/enterprise_sales_ai_lab/orchestrator.py').read_text(encoding='utf-8')
    assert 'Model Evaluation Lab · C / D' in html
    assert 'directChatHistories' in js
    assert 'У каждого AI своя история; при переключении чужой контекст автоматически не передаётся.' in js
    assert 'history_messages_trimmed' in llm
    assert 'history_trimmed_before_http' in llm
    assert 'drop_oldest_history_from_payload' in llm
    assert 'ollama_show' in llm
    assert 'lmstudio_native_models_' in llm and '("v1", "v0")' in llm
    assert 'evidence_selection_then_platform_trusted_render_v4' in orchestrator
    assert 'presentation.rendered' in orchestrator
    assert 'presentation_primary_evidence_ids' in orchestrator


def test_v1617_matrix_truthful_status_and_platform_agent_router_contracts():
    root = Path(__file__).resolve().parents[1]
    app = (root / 'src/enterprise_sales_ai_lab/application.py').read_text(encoding='utf-8')
    orchestrator = (root / 'src/enterprise_sales_ai_lab/orchestrator.py').read_text(encoding='utf-8')
    html = (root / 'web/index.html').read_text(encoding='utf-8')
    assert 'raw_completed_unvalidated' in app
    assert 'raw_degraded' in app
    assert 'validated_pass' in app and 'failed_validation' in app
    assert 'platform_qa_agents_v1' in orchestrator
    assert "account_context_used':False" in orchestrator
    assert '9/9 означает' in html
