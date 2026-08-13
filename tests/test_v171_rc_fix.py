import json
import shutil

from enterprise_sales_ai_lab.experiments import PLATFORM_EVIDENCE, PRODUCT_EVIDENCE_CLAIMS_RU
from enterprise_sales_ai_lab.llm import LLMResponse
from enterprise_sales_ai_lab.models import RunRequest
from enterprise_sales_ai_lab.orchestrator import AsyncAgentOrchestrator
from common import make_app

QUESTION = 'Перечисли три подтверждённые технические возможности платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.'


class _EvidenceOnlyQwen:
    name = 'openai_compatible'
    model = 'qwen2.5:1.5b'

    def __init__(self, ids=('F10','F16','F21')):
        self.ids = list(ids)
        self.calls = []

    def status(self):
        return {
            'ready': True, 'provider': self.name, 'model': self.model,
            'strict_errors': True, 'selection_mode': 'strict_direct',
            'selection_name': 'Ollama',
        }

    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        return LLMResponse(
            text=json.dumps({'evidence_ids': self.ids}, ensure_ascii=False),
            provider=self.name, model=self.model,
            usage={'prompt_tokens': 300, 'completion_tokens': 20, 'total_tokens': 320},
            finish_reason='stop', selection_mode='strict_direct', selection_name='Ollama',
            actual_ai='Ollama', strict_mode=True,
            structured_output={'requested': True, 'transport': 'test_json_schema'},
        )


def test_all_trusted_product_claims_ground_their_own_fact():
    for fact in PLATFORM_EVIDENCE:
        claim = PRODUCT_EVIDENCE_CLAIMS_RU[fact['id']]
        grounded, matched = AsyncAgentOrchestrator._product_fact_grounded(claim, fact)
        assert grounded, (fact['id'], claim, matched)


def test_v171_grounded_is_one_llm_call_and_platform_rendered():
    app, temp = make_app()
    provider = _EvidenceOnlyQwen(('F10','F16','F21'))
    events = []
    try:
        async def go():
            async def emit(event): events.append(event)
            return await app.orchestrator.execute(
                'v171-grounded', RunRequest('acc-001', QUESTION, experience_mode='grounded_qa'),
                emit, llm_override=provider,
            )
        result = app.runtime.run_sync(go())
        gen = result['final']['generation']
        contract = result['final']['semantic_contract']
        assert len(provider.calls) == 1
        assert result['metrics']['llm_calls'] == 1
        assert contract['valid'] is True
        assert contract['contract'] == 'grounded_evidence_selection_platform_render_v1'
        assert all(contract['gates'][name]['valid'] is True for name in ('schema','evidence','presentation','grounding','policy','language'))
        assert gen['presentation_model_call_used'] is False
        assert gen['presentation_platform_render_used'] is True
        assert gen['presentation_renderer'] == 'platform_trusted_claim_ru_v1'
        assert gen['prompt_audit']['call_budget'] == 1
        assert gen['prompt_audit']['presentation_allowed'] is False
        assert gen['prompt_audit']['platform_render_allowed'] is True
        assert any(e['event_type'] == 'presentation.rendered' for e in events)
        assert not any(e['event_type'] == 'llm.presentation.completed' for e in events)
        assert 'F10 · trace: model' in result['final']['client_answer']
        assert 'F16 · валидация: unit_integration_tests' in result['final']['client_answer']
        assert 'F21 · интерфейс: WebSocket' in result['final']['client_answer']
    finally:
        app.close(); shutil.rmtree(temp, ignore_errors=True)


def test_v171_platform_agents_reuse_same_single_call_grounded_core():
    app, temp = make_app()
    provider = _EvidenceOnlyQwen(('F19','F02','F01'))
    try:
        async def go():
            async def emit(_event): return None
            return await app.orchestrator.execute(
                'v171-agents', RunRequest('', QUESTION, experience_mode='sales_agents', workflow_mode='auto'),
                emit, llm_override=provider,
            )
        result = app.runtime.run_sync(go())
        assert len(provider.calls) == 1
        assert result['metrics']['llm_calls'] == 1
        assert result['metrics']['task_route'] == 'platform_qa_agents'
        assert result['final']['semantic_contract']['valid'] is True
        assert 'REST-интерфейс' in result['final']['client_answer']
        assert 'runtime custom_async' in result['final']['client_answer']
        assert 'LangGraph StateGraph' in result['final']['client_answer']
    finally:
        app.close(); shutil.rmtree(temp, ignore_errors=True)
