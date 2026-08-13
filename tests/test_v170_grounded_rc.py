from pathlib import Path

from enterprise_sales_ai_lab.experiments import PLATFORM_EVIDENCE
from enterprise_sales_ai_lab.orchestrator import AsyncAgentOrchestrator


def _facts(*ids):
    return [dict(next(row for row in PLATFORM_EVIDENCE if row['id'] == evidence_id)) for evidence_id in ids]


def test_v170_presentation_parser_accepts_provider_markers_but_platform_owns_numbering():
    text = (
        'N. Язык моделирования: gRPC.\n'
        'N. Возможность валидации: unit_integration_tests.\n'
        'N. Интерфейс взаимодействия с клиентом: WebSocket.'
    )
    contract = AsyncAgentOrchestrator._presentation_contract(text, _facts('F10', 'F16', 'F21'))
    assert contract['gates']['presentation']['valid'] is True
    assert contract['parser_strategy'] == 'line_split'
    # The old v1.7.0 output is no longer mislabeled as a format failure, but its
    # first claim is correctly rejected because gRPC/modeling does not ground F10 trace.model.
    assert contract['gates']['grounding']['valid'] is False
    assert 'presentation_item_1_evidence_text_mismatch' in contract['reasons']


def test_v170_one_paragraph_three_sentences_are_extracted_without_semantic_repair():
    text = (
        'N. Я модель построена на основе трассировки. '
        'Наличие доступа к валидации обеспечивает полное тестирование через единицу и интеграцию. '
        'Интерфейс реализован с использованием gRPC для лучшего взаимодействия с клиентами.'
    )
    contract = AsyncAgentOrchestrator._presentation_contract(text, _facts('F10', 'F16', 'F20'))
    assert contract['gates']['presentation']['valid'] is True
    assert contract['parser_strategy'] == 'sentence_split'
    assert [item['platform_evidence_id'] for item in contract['items']] == ['F10', 'F16', 'F20']
    assert contract['gates']['grounding']['valid'] is False


def test_v170_failed_presentation_short_circuits_grounding_and_language():
    contract = AsyncAgentOrchestrator._presentation_contract(
        'Только одно предложение.', _facts('F19', 'F02', 'F01')
    )
    assert contract['gates']['presentation']['valid'] is False
    assert contract['gates']['grounding']['valid'] is None
    assert contract['gates']['grounding']['evaluated'] is False
    assert contract['gates']['language']['valid'] is None
    assert contract['gates']['language']['evaluated'] is False


def test_v170_path_aware_grounding_passes_trusted_product_claims():
    text = (
        'Trace фиксирует фактически использованную модель.\n'
        'В проекте реализованы unit- и integration-тесты.\n'
        'Платформа предоставляет gRPC-интерфейс.'
    )
    contract = AsyncAgentOrchestrator._presentation_contract(text, _facts('F10', 'F16', 'F20'))
    assert contract['gates']['presentation']['valid'] is True
    assert contract['gates']['grounding']['valid'] is True
    assert contract['gates']['language']['valid'] is True
    rendered = AsyncAgentOrchestrator._presentation_client_answer(contract, _facts('F10', 'F16', 'F20'))
    assert rendered.startswith('1. Trace фиксирует')
    assert 'F10 · trace: model' in rendered
    assert 'F16 · валидация: unit_integration_tests' in rendered
    assert 'F20 · интерфейс: gRPC' in rendered


def test_v170_source_contracts_remove_prompt_validator_contradiction_and_legacy_matrix_d_provider():
    root = Path(__file__).resolve().parents[1]
    orchestrator = (root / 'src/enterprise_sales_ai_lab/orchestrator.py').read_text(encoding='utf-8')
    application = (root / 'src/enterprise_sales_ai_lab/application.py').read_text(encoding='utf-8')
    models = (root / 'src/enterprise_sales_ai_lab/models.py').read_text(encoding='utf-8')
    assert 'platform_trusted_claim_ru_v1' in orchestrator
    assert 'presentation_numbering_owner' in orchestrator
    assert 'grounded_evidence_selection_platform_render_v1' in orchestrator
    assert 'grounded_platform_render_v1' in orchestrator
    assert "'call_budget':1" in orchestrator
    assert "'presentation_model_call_used':False" in orchestrator
    assert 'legacy benchmark-only selector must not pollute product/matrix trace' in application
    assert 'max_tokens=(160 if cell' in application
    assert 'd_provider: str = ""' in models
