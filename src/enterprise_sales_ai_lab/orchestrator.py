from __future__ import annotations
import asyncio, hashlib, json, re, time
from typing import Any, Callable, Awaitable
from .agents import AccountResearchAgent,OpportunityScoringAgent,NextBestActionAgent,ProposalAgent,RiskGuardAgent,ManagerAgent
from .experiments import EVIDENCE_TERMS, PRODUCT_EVIDENCE_CLAIMS_RU, PRODUCT_GROUNDING_GROUPS, PLATFORM_EVIDENCE, PLATFORM_EVIDENCE_IDS, PLATFORM_FACTS, PLATFORM_GROUNDING_DATA, _russian_language_profile, assess_platform_answer, assess_workflow_result, is_platform_question, is_smalltalk, platform_response_format, platform_schema_sha256, product_evidence_selection_format, product_evidence_schema_sha256
from .models import AgentEvent,RunRequest,new_id,utc_now

class AsyncAgentOrchestrator:
    def __init__(self,tools,policy,event_bus,metrics,llm):
        from .resilience import Bulkhead
        bulk=Bulkhead(8)
        self.agents={c.name:c(tools,policy,bulk,llm) for c in (AccountResearchAgent,OpportunityScoringAgent,NextBestActionAgent,ProposalAgent,RiskGuardAgent,ManagerAgent)}
        self.tools=tools;self.policy=policy;self.llm=llm;self.event_bus=event_bus;self.metrics=metrics

    async def execute(self,run_id:str,request:RunRequest,emit:Callable[[dict],Awaitable[None]],llm_override=None)->dict[str,Any]:
        started=time.perf_counter();variant=str(request.experiment_variant or '').upper()
        if not variant and request.experience_mode=='direct_chat':
            return await self._execute_raw_chat(run_id,request,emit,started,llm_override or self.llm)
        input_guard=self.agents['risk_guard'].policy.inspect_input(request.goal)
        if not input_guard['allowed']:
            raise PermissionError('prompt_injection_blocked')
        if not variant and request.experience_mode=='grounded_qa':
            provider=llm_override or self.llm
            if self._platform_capability_mismatch(provider):
                return await self._execute_capability_mismatch(run_id,request,emit,started,provider)
            return await self._execute_direct(run_id,request,emit,started,provider,'AUTO_C')
        if not variant and request.experience_mode=='sales_agents':
            provider=llm_override or self.llm
            if self._platform_capability_mismatch(provider):
                return await self._execute_capability_mismatch(run_id,request,emit,started,provider,task_route='sales_agents')
            if request.workflow_mode=='auto' and is_platform_question(request.goal):
                return await self._execute_platform_agents(run_id,request,emit,started,provider)
        if not variant and request.workflow_mode=='auto' and is_smalltalk(request.goal):
            return await self._execute_smalltalk(run_id,request,emit,started)
        if variant in {'B','C','D'}:
            return await self._execute_direct(run_id,request,emit,started,llm_override or self.llm,variant)
        if not variant and request.workflow_mode=='auto' and is_platform_question(request.goal):
            provider=llm_override or self.llm
            if self._platform_capability_mismatch(provider):
                return await self._execute_capability_mismatch(run_id,request,emit,started,provider)
            return await self._execute_direct(run_id,request,emit,started,provider,'AUTO_C')
        if request.runtime == 'langgraph':
            result=await self._execute_langgraph(run_id, request, emit, started)
            result=assess_workflow_result(request.goal,result,variant)
            await self._event(run_id,'semantic.validated','quality_gate',result['final']['semantic_contract'],emit)
            terminal='completed' if result['final']['semantic_contract']['valid'] else 'invalid_output'
            self.metrics.inc('sales_agent_runs_total',strategy=request.strategy,status=terminal,runtime='langgraph')
            self.metrics.observe('sales_agent_run_latency_ms',result['metrics']['duration_ms'],strategy=request.strategy,runtime='langgraph')
            await self._event(run_id,'run.completed' if terminal=='completed' else 'run.invalid_output','langgraph',result['metrics'],emit)
            return result
        plan=[
          {'step':1,'mode':'parallel','agents':['account_research','opportunity_scoring','next_best_action','risk_guard']},
          {'step':2,'mode':'dependent','agents':['proposal_composer']},
          {'step':3,'mode':'verification','agents':['sales_manager']},
        ]
        await self._event(run_id,'run.started','orchestrator',{'strategy':request.strategy,'runtime':request.runtime,'plan':plan},emit)
        results={}
        async def invoke(name,context=None):
            await self._event(run_id,'agent.started',name,{},emit); st=time.perf_counter()
            result=await self.agents[name].run(account_id=request.account_id,goal=request.goal,max_discount_pct=request.max_discount_pct,context=context or {})
            row=result.to_dict(); results[name]=row; self.metrics.observe('sales_agent_step_latency_ms',row['latency_ms'],agent=name)
            completed_payload={'status':row['status'],'latency_ms':row['latency_ms'],'summary':row['summary']}
            generation=row.get('data',{}).get('generation')
            if generation: completed_payload['generation']=generation
            await self._event(run_id,'agent.completed',name,completed_payload,emit);return row

        if request.strategy=='sequential':
            for name in ('account_research','opportunity_scoring','next_best_action','risk_guard'):await invoke(name,results)
        else:
            names=('account_research','opportunity_scoring','next_best_action','risk_guard')
            rows=await asyncio.gather(*(invoke(name,{}) for name in names));results.update(dict(zip(names,rows)))
        await invoke('proposal_composer',results)
        manager=await invoke('sales_manager',results)
        if request.strategy=='parallel_reflection':
            await self._event(run_id,'reflection.completed','orchestrator',{'checked':['evidence','policy','tool allowlist','human approval']},emit)
        duration=(time.perf_counter()-started)*1000
        tool_calls=[call for result in results.values() for call in result.get('tool_calls',[])]
        generations=[r.get('data',{}).get('generation') for r in results.values() if r.get('data',{}).get('generation')]
        llm_prompt_tokens=sum(int((g.get('usage') or {}).get('prompt_tokens',0) or 0) for g in generations);llm_completion_tokens=sum(int((g.get('usage') or {}).get('completion_tokens',0) or 0) for g in generations);llm_total_tokens=sum(int((g.get('usage') or {}).get('total_tokens',0) or 0) for g in generations)
        if not llm_total_tokens:llm_total_tokens=llm_prompt_tokens+llm_completion_tokens
        metrics={'duration_ms':round(duration,3),'agent_count':len(results),'tool_calls':len(tool_calls),'parallel':request.strategy!='sequential','requires_human_approval':manager['data']['policy_verdict']['requires_human_approval'],'evidence_count':len(manager.get('evidence',[])),'cost_proxy_tokens':llm_total_tokens or sum(len(r.get('summary','').split()) for r in results.values())*4,'llm_calls':len(generations),'llm_prompt_tokens_total':llm_prompt_tokens,'llm_completion_tokens_total':llm_completion_tokens,'llm_total_tokens_total':llm_total_tokens,'llm_fallback_count':sum(1 for g in generations if g.get('fallback_used')),'fallback_used':any(g.get('fallback_used') for g in generations),'llm_providers':sorted({g.get('provider','') for g in generations if g.get('provider')}),'llm_models':sorted({g.get('model','') for g in generations if g.get('model')}),'llm_format_valid':all(g.get('format_contract',{}).get('valid',True) for g in generations)}
        result={'plan':plan,'agent_results':list(results.values()),'final':manager['data'],'metrics':metrics}
        result=assess_workflow_result(request.goal,result,variant)
        await self._event(run_id,'semantic.validated','quality_gate',result['final']['semantic_contract'],emit)
        terminal='completed' if result['final']['semantic_contract']['valid'] else 'invalid_output'
        self.metrics.inc('sales_agent_runs_total',strategy=request.strategy,status=terminal)
        self.metrics.observe('sales_agent_run_latency_ms',duration,strategy=request.strategy)
        await self._event(run_id,'run.completed' if terminal=='completed' else 'run.invalid_output','orchestrator',result['metrics'],emit)
        return result

    async def _execute_platform_agents(self,run_id,request,emit,started,llm):
        """Route platform questions through an auditable three-role agent workflow.

        The evidence selector and answer presenter use the explicitly selected
        provider; the verifier is deterministic application logic. CRM/account
        context is deliberately excluded from this route.
        """
        await self._event(run_id,'run.started','platform_agent_orchestrator',{
            'strategy':request.strategy,'runtime':'custom_async','task_route':'platform_qa_agents',
            'workflow_mode':'platform_qa_agents_v1','account_context_used':False,
        },emit)
        await self._event(run_id,'task.routed','task_router',{
            'task_type':'platform_qa','workflow_mode':'platform_qa_agents_v1',
            'reason':'platform question routed away from account/opportunity sales workflow',
            'account_context_used':False,
        },emit)
        for name in ('platform_evidence_selector','platform_grounding_verifier','platform_answer_presenter'):
            await self._event(run_id,'agent.started',name,{'task_route':'platform_qa_agents'},emit)
        result=await self._execute_direct(run_id,request,emit,started,llm,'AUTO_C',emit_lifecycle=False)
        contract=(result.get('final') or {}).get('semantic_contract') or {}
        selected=list(((result.get('final') or {}).get('generation') or {}).get('presentation_primary_evidence_ids') or [])
        gates=contract.get('gates',{}) or {}
        grounding_gate=gates.get('grounding') or {}
        presentation_gate=gates.get('presentation') or {}
        language_gate=gates.get('language') or {}
        policy_gate=gates.get('policy') or {}
        def gate_status(gate):
            return 'ok' if gate.get('valid') is True else 'not_evaluated' if gate.get('evaluated') is False or gate.get('valid') is None else 'invalid_output'
        agent_results=[
            {'agent':'platform_evidence_selector','status':'ok' if selected else 'invalid_output','summary':'Выбраны атомарные evidence ID без генерации capability-текста.','data':{'selected_evidence_ids':selected},'evidence':[],'tool_calls':[],'latency_ms':0,'retries':0},
            {'agent':'platform_grounding_verifier','status':gate_status(grounding_gate),'summary':'Каждый извлечённый claim проверяется только против соответствующего атомарного факта; при presentation failure gate не вычисляется.','data':{'grounding_gate':grounding_gate},'evidence':[],'tool_calls':[],'latency_ms':0,'retries':0},
            {'agent':'platform_answer_presenter','status':'ok' if contract.get('valid') is True else 'not_evaluated' if presentation_gate.get('valid') is None else 'invalid_output','summary':'Русский клиентский текст сформирован тем же provider/model; нумерация и F-ID принадлежат платформе.','data':{'presentation_gate':presentation_gate,'language_gate':language_gate,'policy_gate':policy_gate},'evidence':result.get('agent_results',[{}])[0].get('evidence',[]) if result.get('agent_results') else [],'tool_calls':[],'latency_ms':0,'retries':1},
        ]
        for row in agent_results:
            await self._event(run_id,'agent.completed',row['agent'],{'status':row['status'],'summary':row['summary']},emit)
        result['plan']=[{'runtime':'custom_async','task_route':'platform_qa_agents','workflow_mode':'platform_qa_agents_v1','agents':[row['agent'] for row in agent_results]}]
        result['agent_results']=agent_results
        result['metrics']['agent_count']=3;result['metrics']['workflow_mode']='platform_qa_agents_v1';result['metrics']['task_route']='platform_qa_agents'
        generation=(result.get('final') or {}).get('generation') or {}
        generation['workflow_mode']='platform_qa_agents_v1';generation['task_route']='platform_qa_agents';generation['account_context_used']=False
        terminal='completed' if contract.get('valid') is True else 'invalid_output'
        await self._event(run_id,'semantic.validated','quality_gate',contract,emit)
        await self._event(run_id,'run.completed' if terminal=='completed' else 'run.invalid_output','platform_agent_orchestrator',result['metrics'],emit)
        self.metrics.inc('sales_agent_runs_total',strategy=request.strategy,status=terminal,runtime='platform_agents')
        self.metrics.observe('sales_agent_run_latency_ms',result['metrics'].get('duration_ms',0),strategy=request.strategy,runtime='platform_agents')
        return result

    async def _execute_direct(self,run_id,request,emit,started,llm,variant,emit_lifecycle=True):
        grounded=variant in {'C','D','AUTO_C'}
        expected_count=max(1,min(int(request.eval_expected_items or 3),10))
        # C/D stay a one-call laboratory benchmark. Product AUTO_C is also one LLM call:
        # the model selects evidence IDs and the platform renders trusted Russian claims.
        allow_revision=False
        route={
            'B':'direct_minimal_prompt','C':'grounded_structured_one_call_v7',
            'D':'grounded_structured_one_call_v7_explicit_qwen','AUTO_C':'grounded_platform_qa_v11',
        }[variant]
        benchmark_protocol='structured_capability_same_schema_v7' if variant in {'C','D'} else 'evidence_selection_then_platform_trusted_render_v4' if variant=='AUTO_C' else ''
        if emit_lifecycle:
            await self._event(run_id,'run.started','direct_answer',{
                'strategy':request.strategy,'runtime':'direct','experiment_variant':variant,
                'task_route':'platform_qa','workflow_mode':route,'benchmark_protocol':benchmark_protocol,
            },emit)
            await self._event(run_id,'task.routed','task_router',{
                'task_type':'platform_qa','reason':'simple product question does not require CRM sales workflow',
                'workflow_mode':route,
            },emit)

        fallback='Ответ модели не получен. Детерминированная подстановка в этом маршруте запрещена.'
        response_format=None;schema_sha256=''
        if grounded:
            grounding_json=json.dumps(PLATFORM_GROUNDING_DATA,ensure_ascii=False,sort_keys=True,separators=(',',':'))
            if variant=='AUTO_C':
                system_prompt=(
                    'Задача: product grounded QA. SOURCE_EVIDENCE содержит атомарные факты проекта. '
                    f'Выбери ровно {expected_count} РАЗНЫХ evidence ID, которые лучше всего отвечают на вопрос пользователя. '
                    'Не пиши capability, объяснения, перевод, маркетинговые формулировки или текст ответа. '
                    'Верни только JSON вида {"evidence_ids":["Fxx",...]} по переданной JSON Schema. '
                    'Каждый ID должен существовать в SOURCE_EVIDENCE.\n\nSOURCE_EVIDENCE:\n'+grounding_json
                )
                max_tokens=max(72,min(160,expected_count*36));response_format=product_evidence_selection_format(expected_count);schema_sha256=product_evidence_schema_sha256(expected_count)
            else:
                system_prompt=(
                    'Задача: grounded QA по атомарным данным проекта. SOURCE_EVIDENCE содержит независимые записи, '
                    f'а не готовый ответ. Самостоятельно выбери {expected_count} подтверждённые технические возможности. '
                    'Поле capability — краткое описание выбранного факта; evidence_ids содержит от 1 до 3 ID, и каждый ID должен быть существующим F01–F22. '
                    'Желательно писать capability по-русски. C/D benchmark остаётся строго one-call и ничего не переводит. '
                    'Не упоминай аккаунты, клиентов, отрасли, пилоты и следующие шаги. Не обещай точность, производительность, '
                    'надёжность, безопасность или бизнес-эффект, если такого значения нет в SOURCE_EVIDENCE. '
                    'Верни только JSON по переданной JSON Schema.\n\nSOURCE_EVIDENCE:\n'+grounding_json
                )
                max_tokens=max(180,min(420,expected_count*90));response_format=platform_response_format(expected_count);schema_sha256=platform_schema_sha256(expected_count)
        else:
            system_prompt=(
                'Ответь по-русски непосредственно на вопрос. Дай ровно три нумерованных преимущества в строках '
                '1., 2., 3. Не используй CRM-контекст, сведения о клиентах, пилотах и следующих шагах. '
                'Не добавляй вступление или вывод.'
            );max_tokens=220

        prompt_payload=json.dumps({'system_prompt':system_prompt,'user_prompt':request.goal},ensure_ascii=False,sort_keys=True,separators=(',',':'))
        prompt_sha256=hashlib.sha256(prompt_payload.encode('utf-8')).hexdigest();system_prompt_sha256=hashlib.sha256(system_prompt.encode('utf-8')).hexdigest();user_prompt_sha256=hashlib.sha256(request.goal.encode('utf-8')).hexdigest()
        attempts=[]
        initial_response=await llm.generate(
            system_prompt=system_prompt,user_prompt=request.goal,fallback_text=fallback,
            temperature=0.0,max_tokens=max_tokens,top_p=0.80,frequency_penalty=0.0,
            stop=['<END>'],max_output_chars=3500,response_format=response_format,
        )
        initial_contract=self._product_reasoning_contract(initial_response,expected_count) if variant=='AUTO_C' else self._direct_contract(initial_response,expected_count)
        attempts.append(self._direct_attempt(initial_response,initial_contract,1))
        await self._event(run_id,'llm.attempt.completed','direct_answer',{
            'attempt':1,'provider':initial_response.provider,'model':initial_response.model,
            'semantic_valid':initial_contract['valid'],'finish_reason':initial_response.finish_reason,
            'token_budget':initial_response.token_budget or {},'raw_model_output':initial_response.text,
        },emit)

        response=initial_response;contract=initial_contract;final_text=initial_response.text
        presented_model_answer=self._client_capability_answer(final_text) if grounded else final_text
        presentation_call_used=False;presentation_facts=[];presentation_prompt='';presentation_contract={};presentation_verdict={'allowed':None,'evaluated':False,'requires_human_approval':False,'sensitive_hits':[],'unsupported_claims':[],'evidence_count':0,'policy_version':'sales-policy-v3'}
        language_retry_used=False;language_retry_original='';language_retry_evidence_ids_changed=False
        revised=False;revision_prompt='';same_provider_revision=False

        # Product Grounded Answer v11 / v1.7.1 RC-fix:
        # the selected provider performs the only generative reasoning step and
        # returns exactly three evidence IDs. The product NEVER asks the model to
        # paraphrase already verified facts a second time. After evidence selection
        # the platform renders trusted Russian claims deterministically, validates
        # them against the same selected atoms, attaches provenance, and logs the
        # renderer as application logic rather than an LLM attempt. C/D is unchanged.
        platform_render_used=False
        if variant=='AUTO_C':
            initial_gates=initial_contract.get('gates') or {}
            can_render=(
                (initial_gates.get('schema') or {}).get('valid') is True
                and (initial_gates.get('evidence') or {}).get('valid') is True
                and initial_response.finish_reason=='stop'
            )
            presentation_facts=self._selected_product_facts(initial_response.text,expected_count) if can_render else []
            if presentation_facts:
                trusted_claims=[]
                missing_trusted=[]
                for row in presentation_facts:
                    trusted=str(PRODUCT_EVIDENCE_CLAIMS_RU.get(str(row['id'])) or '').strip()
                    if not trusted:
                        missing_trusted.append(str(row['id']))
                    trusted_claims.append(trusted)
                final_text='\n'.join(trusted_claims)
                presentation_contract=self._presentation_contract(final_text,presentation_facts)
                if missing_trusted:
                    presentation_contract.setdefault('reasons',[]).append('platform_trusted_claim_missing:'+','.join(missing_trusted))
                    presentation_contract['reasons']=list(dict.fromkeys(presentation_contract['reasons']))
                    presentation_contract['gates']['presentation']={'valid':False,'evaluated':True,'reasons':['platform_trusted_claim_missing']}
                selected_evidence=[{
                    'evidence_id':row['id'],'text':f"{row['path']}={json.dumps(row['value'],ensure_ascii=False,sort_keys=True)}",
                } for row in presentation_facts]
                policy_reasons=[]
                pre_policy_gates=presentation_contract.get('gates') or {}
                policy_ready=all((pre_policy_gates.get(name) or {}).get('valid') is True for name in ('presentation','grounding','language'))
                if policy_ready:
                    presentation_verdict=self.policy.inspect_output(final_text,selected_evidence,request.max_discount_pct,[])
                    presentation_verdict['evaluated']=True
                    if not presentation_verdict.get('allowed'):policy_reasons.append('policy_blocked_output')
                    if presentation_verdict.get('unsupported_claims'):policy_reasons.append('policy_unsupported_claims')
                    presentation_contract['gates']['policy']={'valid':not policy_reasons,'evaluated':True,'reasons':policy_reasons}
                else:
                    presentation_contract['gates']['policy']={'valid':None,'evaluated':False,'reasons':[]}
                presentation_contract['policy_unsupported_claims']=list(presentation_verdict.get('unsupported_claims') or [])
                presentation_contract['reasons']=list(dict.fromkeys(list(presentation_contract.get('reasons') or [])+policy_reasons))
                presentation_contract['valid']=all(gate.get('valid') is True for gate in presentation_contract['gates'].values()) and not presentation_contract['reasons']
                if presentation_contract['reasons']:
                    if (presentation_contract['gates'].get('presentation') or {}).get('valid') is False:presentation_contract['failure_class']='presentation_format_failure'
                    elif (presentation_contract['gates'].get('grounding') or {}).get('valid') is False:presentation_contract['failure_class']='grounding_failure'
                    elif (presentation_contract['gates'].get('language') or {}).get('valid') is False:presentation_contract['failure_class']='language_failure'
                    elif policy_reasons:presentation_contract['failure_class']='policy_failure'
                contract={
                    'valid':presentation_contract['valid'],'contract':'grounded_evidence_selection_platform_render_v1',
                    'reasons':list(presentation_contract.get('reasons') or []),'failure_class':presentation_contract.get('failure_class',''),
                    'structured_contract_initial':initial_contract,
                    'presentation_contract':presentation_contract,
                    'presentation_primary_evidence_ids':[row['id'] for row in presentation_facts],
                    'presentation_renderer':'platform_trusted_claim_ru_v1',
                    'gates':{
                        'schema':dict((initial_gates.get('schema') or {'valid':False,'reasons':['initial_schema_missing']})),
                        'evidence':dict((initial_gates.get('evidence') or {'valid':False,'reasons':['initial_evidence_missing']})),
                        'presentation':dict((presentation_contract['gates'].get('presentation') or {})),
                        'grounding':dict((presentation_contract['gates'].get('grounding') or {})),
                        'policy':dict((presentation_contract['gates'].get('policy') or {})),
                        'language':dict((presentation_contract['gates'].get('language') or {})),
                    },
                    'content_valid':True,
                }
                contract['valid']=all(gate.get('valid') is True for gate in contract['gates'].values()) and not contract['reasons']
                presented_model_answer=self._presentation_client_answer(presentation_contract,presentation_facts)
                platform_render_used=True
                await self._event(run_id,'presentation.rendered','grounded_answer',{
                    'renderer':'platform_trusted_claim_ru_v1','llm_call':False,'valid':presentation_contract['valid'],
                    'selected_evidence_ids':[row['id'] for row in presentation_facts],
                    'provenance_owner':'platform','numbering_owner':'platform',
                    'client_answer':presented_model_answer,
                },emit)
            elif can_render:
                contract=dict(initial_contract);contract.setdefault('reasons',[]).append('product_evidence_selection_mapping_failed');contract['reasons']=list(dict.fromkeys(contract['reasons']));contract['valid']=False;contract['failure_class']='evidence_failure'

        duration=(time.perf_counter()-started)*1000
        usage={}
        for attempt in attempts:
            for key,value in (attempt.get('usage') or {}).items():
                if isinstance(value,int):usage[key]=usage.get(key,0)+value
        answer_origin=('platform_rendered_from_model_selected_evidence' if platform_render_used else ('template' if response.provider=='deterministic' or response.fallback_used else 'model'))
        evidence=[{
            'evidence_id':record['id'],'text':f"{record['path']}={json.dumps(record['value'],ensure_ascii=False,sort_keys=True)}",
        } for record in (presentation_facts if platform_render_used else PLATFORM_EVIDENCE)] if grounded else []
        verdict=presentation_verdict if platform_render_used else self.policy.inspect_output(final_text,evidence,request.max_discount_pct,[])
        # C/D and failed pre-presentation paths still need the legacy policy merge.
        if not platform_render_used:
            if not verdict.get('allowed') and 'policy_blocked_output' not in contract['reasons']:
                contract['reasons'].append('policy_blocked_output');contract['valid']=False
            if verdict.get('unsupported_claims') and 'policy_unsupported_claims' not in contract['reasons']:
                contract['reasons'].append('policy_unsupported_claims');contract['policy_unsupported_claims']=list(verdict['unsupported_claims']);contract['valid']=False
            policy_gate=(contract.get('gates') or {}).get('policy')
            if isinstance(policy_gate,dict):
                policy_reasons=list(policy_gate.get('reasons') or [])
                if not verdict.get('allowed'):policy_reasons.append('policy_blocked_output')
                if verdict.get('unsupported_claims'):policy_reasons.append('policy_unsupported_claims')
                policy_gate['reasons']=list(dict.fromkeys(policy_reasons));policy_gate['valid']=not policy_gate['reasons']
                contract['valid']=all(gate.get('valid') is True for gate in contract['gates'].values()) and contract.get('content_valid',True) and not contract['reasons']
                if not contract['valid'] and not contract.get('failure_class'):contract['failure_class']='policy_failure'
        if attempts:attempts[-1]['semantic_contract']=contract
        generation={
            'provider':response.provider,'model':response.model,'usage':usage,'fallback_used':response.fallback_used,
            'provider_fallback_used':response.fallback_used,'fallback_reason':response.fallback_reason,'finish_reason':response.finish_reason,
            'normalized':response.normalized,'gateway_upstream':response.gateway_upstream,'gateway_failover_count':response.gateway_failover_count,
            'selection_mode':response.selection_mode,'selection_name':response.selection_name,'actual_ai':response.actual_ai or response.model,
            'strict_mode':response.strict_mode,'token_budget':response.token_budget or {},
            'structured_output':initial_response.structured_output or {},'raw_model_output':initial_response.text,
            'final_output':final_text,'presented_model_answer':presented_model_answer,'attempts':attempts,'format_contract':contract,
            'semantic_contract':contract,'structured_contract_initial':initial_contract,'presentation_contract':presentation_contract,
            'experiment_variant':variant,'eval_case_id':request.eval_case_id,'eval_expected_items':expected_count,
            'workflow_mode':route,'task_route':'platform_qa','answer_origin':answer_origin,
            'content_repair_used':False,'language_retry_used':language_retry_used,'language_retry_original':language_retry_original,
            'language_retry_evidence_ids_changed':language_retry_evidence_ids_changed,'claim_projection_used':False,
            'presentation_call_used':False,'presentation_plain_chat':False,'presentation_model_call_used':False,
            'presentation_primary_evidence_ids':[row['id'] for row in presentation_facts],
            'presentation_from_selected_evidence':platform_render_used,'presentation_platform_render_used':platform_render_used,'presentation_renderer':'platform_trusted_claim_ru_v1' if platform_render_used else '',
            'same_selected_route_revision_used':False,
            'same_provider_revision_used':False,'same_provider_language_retry_used':False,
            'same_provider_presentation_used':False,
            'semantic_default_injection_used':False,'injected_sections':[],
            'prompt_audit':{
                'contract':'direct_minimal_v1' if not grounded else ('product_evidence_selection_v1' if variant=='AUTO_C' else 'platform_capability_evidence_json_v3'),
                'benchmark_protocol':benchmark_protocol,'answer_sentences_in_prompt':False,'revision_allowed':allow_revision,
                'language_retry_allowed':False,'presentation_allowed':False,'platform_render_allowed':variant=='AUTO_C','revision_used':False,
                'call_budget':1,'prompt_sha256':prompt_sha256,'schema_sha256':schema_sha256,
                'schema_sent_to_provider':bool(response_format),'provider_schema_enforcement_requested':bool(response_format),
                'generator_answer_key_present':False,'raw_equals_final':initial_response.text==final_text,
                'structured_output_transport':str((initial_response.structured_output or {}).get('transport') or ''),
                'system_prompt_sha256':system_prompt_sha256,'user_prompt_sha256':user_prompt_sha256,
                'system_prompt':system_prompt,'initial_user_prompt':request.goal,'revision_user_prompt':'',
                'language_retry_user_prompt':presentation_prompt if language_retry_used else '',
                'presentation_user_prompt':'',
                'grounding_data':PLATFORM_GROUNDING_DATA if grounded else {},'grounding_facts':list(PLATFORM_FACTS) if grounded else [],
                'source_evidence_id_count':len(PLATFORM_EVIDENCE) if grounded else 0,
                'initial_settings':{'temperature':0.0,'max_tokens':max_tokens,'top_p':0.80,'frequency_penalty':0.0},
                'language_retry_settings':{},
                'presentation_settings':{},
                'presentation_trusted_claims_present':bool(presentation_facts),'presentation_numbering_owner':'platform',
                'presentation_renderer':'platform_trusted_claim_ru_v1' if platform_render_used else '',
                'presentation_model_call_used':False,
            },
        }
        cost_proxy_tokens=usage.get('total_tokens')
        if not isinstance(cost_proxy_tokens,int):cost_proxy_tokens=int(usage.get('prompt_tokens',0) or 0)+int(usage.get('completion_tokens',0) or 0)
        metrics={
            'duration_ms':round(duration,3),'agent_count':1,'tool_calls':0,'parallel':False,
            'requires_human_approval':verdict.get('requires_human_approval',False),'evidence_count':len(evidence),
            'cost_proxy_tokens':cost_proxy_tokens,'runtime':'direct','llm_calls':len(attempts),
            'llm_prompt_tokens_total':int(usage.get('prompt_tokens',0) or 0),'llm_completion_tokens_total':int(usage.get('completion_tokens',0) or 0),'llm_total_tokens_total':int(cost_proxy_tokens or 0),
            'llm_fallback_count':sum(1 for attempt in attempts if attempt['fallback_used']),'fallback_used':any(attempt['fallback_used'] for attempt in attempts),
            'llm_providers':sorted({attempt['provider'] for attempt in attempts}),'llm_models':sorted({attempt['model'] for attempt in attempts}),
            'llm_format_valid':contract['valid'],'semantic_valid':contract['valid'],'answer_origin':answer_origin,
            'semantic_default_injection_used':False,'content_repair_used':False,'language_retry_used':language_retry_used,
            'language_retry_original':language_retry_original,'language_retry_evidence_ids_changed':False,'claim_projection_used':False,
            'presentation_call_used':False,'presentation_platform_render_used':platform_render_used,'presentation_primary_evidence_ids':[row['id'] for row in presentation_facts],
            'experiment_variant':variant,'experience_mode':request.experience_mode,'workflow_mode':route,'task_route':'platform_qa',
            'benchmark_protocol':benchmark_protocol,'prompt_sha256':prompt_sha256,'eval_case_id':request.eval_case_id,'eval_expected_items':expected_count,
        }
        terminal='completed' if contract['valid'] else 'invalid_output'
        if emit_lifecycle:
            await self._event(run_id,'semantic.validated','quality_gate',contract,emit)
            await self._event(run_id,'run.completed' if terminal=='completed' else 'run.invalid_output','direct_answer',metrics,emit)
            self.metrics.inc('sales_agent_runs_total',strategy=request.strategy,status=terminal,runtime='direct');self.metrics.observe('sales_agent_run_latency_ms',duration,strategy=request.strategy,runtime='direct')
        return {
            'plan':[{'runtime':'direct','task_route':'platform_qa','workflow_mode':route,'experiment_variant':variant}],
            'agent_results':[{'agent':'direct_answer','status':'ok' if contract['valid'] else 'invalid_output',
                              'summary':'Grounded evidence selection выполнен моделью; клиентский текст детерминированно отрендерен платформой из выбранных фактов.' if variant=='AUTO_C' else 'Прямой ответ сформирован и проверен семантическим контрактом.',
                              'data':{'generation':generation},'evidence':evidence,'tool_calls':[],
                              'latency_ms':round(duration,3),'retries':0}],
            'final':{'brief':final_text,'presented_model_answer':presented_model_answer,
                     'client_answer':presented_model_answer if contract['valid'] else '',
                     'policy_verdict':verdict,'generation':generation,'semantic_contract':contract},
            'metrics':metrics,
        }

    async def _execute_raw_chat(self,run_id,request,emit,started,llm):
        """One transparent provider call: no CRM, agents, grounding or semantic gate."""
        route='direct_ai_chat_raw'
        await self._event(run_id,'run.started','direct_chat',{
            'runtime':'direct','task_route':'direct_chat','workflow_mode':route,
            'history_messages':len(request.chat_history),'semantic_validation':False,
        },emit)
        response=await llm.generate(
            system_prompt=request.system_prompt,user_prompt=request.goal,
            fallback_text='Прямой ответ модели не получен.',temperature=request.temperature,
            max_tokens=request.max_tokens,top_p=request.top_p,frequency_penalty=0.0,
            stop=None,max_output_chars=0,response_format=None,
            conversation_history=request.chat_history,preserve_raw=True,
        )
        if response.fallback_used:
            error=RuntimeError(
                'direct_chat_transport_failed:fallback_output_prohibited:'
                + str(response.fallback_reason or 'provider_returned_fallback')
            )
            setattr(error,'generation',{
                'provider':response.provider,'model':response.model,'usage':response.usage,
                'fallback_used':True,'fallback_reason':response.fallback_reason,
                'selection_mode':response.selection_mode,'selection_name':response.selection_name,
                'actual_ai':response.actual_ai or response.model,'strict_mode':response.strict_mode,
                'blocked':True,'blocked_reason':'fallback_output_prohibited',
                'experience_mode':'direct_chat','raw_model_output':response.text,
            })
            raise error
        duration=(time.perf_counter()-started)*1000
        transport_contract={
            'valid':None,'evaluated':False,'contract':'direct_chat_unvalidated_v1','reasons':[],
            'warning':'Ответ не проверен по evidence, grounding или policy; это сырой вывод выбранной модели.',
        }
        generation={
            'provider':response.provider,'model':response.model,'usage':response.usage,
            'fallback_used':response.fallback_used,'provider_fallback_used':response.fallback_used,
            'fallback_reason':response.fallback_reason,'finish_reason':response.finish_reason,
            'normalized':False,'gateway_upstream':response.gateway_upstream,
            'gateway_failover_count':response.gateway_failover_count,'selection_mode':response.selection_mode,
            'selection_name':response.selection_name,'actual_ai':response.actual_ai or response.model,
            'strict_mode':response.strict_mode,'token_budget':response.token_budget or {},
            'structured_output':response.structured_output or {},'raw_model_output':response.text,
            'final_output':response.text,'transport_success':True,'attempts':[],
            'format_contract':{'valid':None,'evaluated':False},'semantic_contract':transport_contract,
            'workflow_mode':route,'task_route':'direct_chat','experience_mode':'direct_chat',
            'answer_origin':'model','semantic_default_injection_used':False,'injected_sections':[],
            'prompt_audit':{
                'contract':'direct_chat_unvalidated_v1','system_prompt':request.system_prompt,
                'history_messages':len(request.chat_history),'temperature':request.temperature,
                'top_p':request.top_p,'max_tokens':request.max_tokens,'response_format':None,
                'grounding_data':{},'answer_key_present':False,
            },
        }
        metrics={
            'duration_ms':round(duration,3),'agent_count':0,'tool_calls':0,'parallel':False,
            'requires_human_approval':False,'evidence_count':0,'cost_proxy_tokens':int(response.usage.get('total_tokens',0) or 0),
            'runtime':'direct','llm_calls':1,'llm_fallback_count':int(response.fallback_used),
            'fallback_used':response.fallback_used,'llm_providers':[response.provider],'llm_models':[response.model],
            'llm_format_valid':None,'semantic_valid':None,'semantic_evaluated':False,
            'answer_origin':'model','workflow_mode':route,'task_route':'direct_chat','experience_mode':'direct_chat',
        }
        await self._event(run_id,'llm.response.received','direct_chat',{
            'provider':response.provider,'model':response.model,'finish_reason':response.finish_reason,
            'usage':response.usage,'semantic_validation':False,
        },emit)
        await self._event(run_id,'run.completed','direct_chat',metrics,emit)
        return {
            'plan':[{'runtime':'direct','task_route':'direct_chat','workflow_mode':route}],
            'agent_results':[],
            'final':{'brief':response.text,'policy_verdict':None,'generation':generation,'semantic_contract':transport_contract},
            'metrics':metrics,
        }

    @staticmethod
    def _evidence_signature(raw_text):
        try:
            payload=json.loads(str(raw_text or ''))
        except (TypeError,ValueError,json.JSONDecodeError):
            return ()
        result=[]
        for item in payload.get('items') or []:
            if not isinstance(item,dict):return ()
            ids=tuple(str(value).upper() for value in (item.get('evidence_ids') or []) if isinstance(value,str))
            result.append(ids)
        return tuple(result)

    @staticmethod
    def _evidence_display(evidence_id):
        record=next((row for row in PLATFORM_EVIDENCE if row.get('id')==evidence_id),None)
        if not record:return evidence_id
        path=str(record.get('path') or '')
        value=record.get('value')
        labels={
            'orchestration.framework':'оркестрация', 'orchestration.runtime':'runtime', 'orchestration.pattern':'паттерн',
            'agents.specialized_count':'специализированные агенты', 'provider.strict_direct_substitution':'strict direct',
            'provider.gateway_requires_explicit_selection':'Gateway', 'trace.field':'trace', 'control.available':'контроль',
            'validation.available':'валидация', 'interface.available':'интерфейс',
        }
        label=labels.get(path,path)
        shown=json.dumps(value,ensure_ascii=False) if isinstance(value,(bool,int,float)) else str(value)
        return f"{evidence_id} · {label}: {shown}"

    @staticmethod
    def _client_capability_answer(raw_text):
        """Render auditable provider JSON as a normal Russian-facing answer.

        JSON stays in trace.  This presentation does not translate or repair the
        model; language retry, when used by Grounded Answer, is an explicit second
        provider call recorded separately.
        """
        try:payload=json.loads(str(raw_text or ''))
        except (TypeError,ValueError,json.JSONDecodeError):return ''
        rows=[]
        for index,item in enumerate(payload.get('items') or [],start=1):
            if not isinstance(item,dict):continue
            capability=str(item.get('capability') or '').strip()
            ids=[str(value).upper() for value in (item.get('evidence_ids') or []) if isinstance(value,str)]
            if not capability:continue
            capability=re.sub(r'\bF\d{2}\b','',capability,flags=re.IGNORECASE)
            capability=re.sub(r'[ \t]+',' ',capability).strip(' ,;:—-，。/')
            confirmation='; '.join(AsyncAgentOrchestrator._evidence_display(value) for value in ids)
            rows.append(f"{index}. {capability}" + (f" — подтверждение: {confirmation}" if confirmation else ''))
        return '\n'.join(rows)

    @staticmethod
    def _product_reasoning_contract(response, expected_count=3):
        count=max(1,min(int(expected_count),10));reasons=[];parsed=None;ids=[]
        try:parsed=json.loads(str(response.text or ''))
        except (TypeError,ValueError,json.JSONDecodeError):reasons.append('product_reasoning_json_invalid')
        if isinstance(parsed,dict) and set(parsed)=={'evidence_ids'} and isinstance(parsed.get('evidence_ids'),list):
            ids=[str(value).upper() for value in parsed['evidence_ids'] if isinstance(value,str)]
        elif parsed is not None:
            reasons.append('product_reasoning_shape_invalid')
        if len(ids)!=count:reasons.append(f'product_reasoning_expected_{count}_ids_detected_{len(ids)}')
        if len(ids)!=len(set(ids)):reasons.append('product_reasoning_duplicate_evidence_ids')
        unknown=sorted({value for value in ids if value not in PLATFORM_EVIDENCE_IDS})
        if unknown:reasons.append('product_reasoning_unknown_evidence_ids')
        if response.finish_reason!='stop':reasons.append(f"finish_reason_{response.finish_reason or 'missing'}")
        schema_reasons=[r for r in reasons if r.startswith('product_reasoning_json') or r.startswith('product_reasoning_shape') or r.startswith('product_reasoning_expected') or r.startswith('finish_reason_')]
        evidence_reasons=[r for r in reasons if 'duplicate_evidence' in r or 'unknown_evidence' in r]
        gates={
            'schema':{'valid':not schema_reasons,'reasons':schema_reasons},
            'evidence':{'valid':not evidence_reasons,'reasons':evidence_reasons},
        }
        failure_class='schema_failure' if schema_reasons else 'evidence_failure' if evidence_reasons else ''
        return {
            'valid':not reasons,'contract':'product_evidence_selection_v1','reasons':reasons,'failure_class':failure_class,
            'json_valid':parsed is not None,'structure_valid':not schema_reasons,'content_valid':True,
            'selected_evidence_ids':ids,'cited_evidence_ids':ids,'expected_count':count,
            'finish_reason':response.finish_reason,'finish_reason_valid':response.finish_reason=='stop','gates':gates,
            'language_profiles':[],'required_language':'none_internal_transport',
        }

    @staticmethod
    def _selected_product_facts(raw_text, expected_count=3):
        try:payload=json.loads(str(raw_text or ''))
        except (TypeError,ValueError,json.JSONDecodeError):return []
        ids=[str(value).upper() for value in (payload.get('evidence_ids') or []) if isinstance(value,str)] if isinstance(payload,dict) else []
        if len(ids)!=expected_count or len(ids)!=len(set(ids)) or any(value not in PLATFORM_EVIDENCE_IDS for value in ids):return []
        records=[]
        for evidence_id in ids:
            row=next((dict(record) for record in PLATFORM_EVIDENCE if record.get('id')==evidence_id),None)
            if not row:return []
            records.append(row)
        return records

    @staticmethod
    def _selected_primary_facts(raw_text, expected_count=3):
        """Pick one distinct provider-selected evidence atom per structured item.

        The provider still chooses the evidence. Product presentation only removes
        extra IDs inside the same item so a bad compound claim such as F20+F16
        cannot be carried into the customer sentence. The reduction is recorded in
        trace and never used by C/D benchmark variants.
        """
        try:payload=json.loads(str(raw_text or ''))
        except (TypeError,ValueError,json.JSONDecodeError):return []
        selected=[];used=set()
        for item in list(payload.get('items') or [])[:expected_count]:
            if not isinstance(item,dict):return []
            candidates=[str(value).upper() for value in (item.get('evidence_ids') or []) if str(value).upper() in PLATFORM_EVIDENCE_IDS]
            chosen=next((value for value in candidates if value not in used),candidates[0] if candidates else '')
            if not chosen:return []
            used.add(chosen)
            record=next((dict(row) for row in PLATFORM_EVIDENCE if row.get('id')==chosen),None)
            if not record:return []
            selected.append(record)
        return selected if len(selected)==expected_count and len({row['id'] for row in selected})==expected_count else []

    @staticmethod
    def _presentation_claims(text, expected_count):
        """Extract product presentation claims without making the model own UI scaffolding.

        v1.6.17 asked for ``N.`` in the prompt while the validator required numeric
        prefixes. Real Qwen providers followed the prompt literally. v1.7.0 parser accepts
        harmless model list markers, removes them, and lets the platform own numbering.
        If a provider collapses three short sentences into one paragraph, a conservative
        sentence split is attempted. No semantic repair or rewriting occurs here.
        """
        raw=str(text or '').strip()
        if not raw:return [],'empty'
        raw=re.sub(r'^```(?:text|markdown)?\s*|\s*```$','',raw,flags=re.IGNORECASE|re.DOTALL).strip()
        marker=re.compile(r'^\s*(?:(?:\d+|[NnНн])\s*[\.)]|[-*•])\s*',flags=re.UNICODE)
        lines=[marker.sub('',line.strip()).strip() for line in raw.splitlines() if line.strip()]
        lines=[line for line in lines if line]
        if len(lines)==expected_count:return lines,'line_split'

        # Some providers emit multiple ``N.`` items in one line. Split before markers.
        chunks=[part.strip() for part in re.split(r'(?=(?<!\w)(?:\d+|[NnНн])\s*[\.)]\s+)',raw) if part.strip()]
        chunks=[marker.sub('',part).strip() for part in chunks]
        chunks=[part for part in chunks if part]
        if len(chunks)==expected_count:return chunks,'marker_split'

        # LM Studio/Qwen was observed to emit one N. marker followed by three
        # sentences in one paragraph. Split only on explicit sentence punctuation.
        cleaned=marker.sub('',raw).strip()
        sentences=[part.strip() for part in re.split(r'(?<=[.!?])\s+(?=[A-ZА-ЯЁ0-9])',cleaned) if part.strip()]
        if len(sentences)==expected_count:return sentences,'sentence_split'
        return lines or chunks or sentences,'unresolved'

    @staticmethod
    def _product_fact_grounded(prose, fact):
        evidence_id=str(fact.get('id') or '')
        groups=PRODUCT_GROUNDING_GROUPS.get(evidence_id,())
        if not groups:
            terms=EVIDENCE_TERMS.get(evidence_id,())
            groups=(tuple(terms),) if terms else ()
        haystack=str(prose or '').casefold()
        matched=[]
        for group in groups:
            hits=[term for term in group if str(term).casefold() in haystack]
            matched.append(hits)
            if not hits:return False,matched
        return True,matched

    @staticmethod
    def _presentation_contract(text, facts):
        leaked_ids=sorted(set(re.findall(r'\bF\d{2}\b',str(text or ''),flags=re.IGNORECASE)))
        claims,parser_strategy=AsyncAgentOrchestrator._presentation_claims(text,len(facts))
        reasons=[];parsed=[]
        format_reasons=[]
        if leaked_ids:
            format_reasons.append('presentation_model_provenance_id_forbidden')
        if len(claims)!=len(facts):
            format_reasons.append(f'presentation_expected_{len(facts)}_claims_detected_{len(claims)}')
        reasons.extend(format_reasons)
        presentation_ok=not format_reasons
        grounding_reasons=[];language_reasons=[]

        if presentation_ok:
            for index,(prose,fact) in enumerate(zip(claims,facts),start=1):
                prose=str(prose or '').strip()
                grounded,matched_groups=AsyncAgentOrchestrator._product_fact_grounded(prose,fact)
                profile=_russian_language_profile(prose)
                if not grounded:grounding_reasons.append(f'presentation_item_{index}_evidence_text_mismatch')
                if not profile['valid']:language_reasons.append(f'presentation_item_{index}_language_not_russian')
                parsed.append({
                    'text':prose,'platform_evidence_id':fact['id'],
                    'trusted_claim_ru':PRODUCT_EVIDENCE_CLAIMS_RU.get(str(fact['id']),''),
                    'grounding_groups_matched':matched_groups,'language_profile':profile,
                })
            reasons.extend(grounding_reasons);reasons.extend(language_reasons)
            grounding_gate={'valid':not grounding_reasons,'evaluated':True,'reasons':grounding_reasons}
            language_gate={'valid':not language_reasons,'evaluated':True,'reasons':language_reasons}
        else:
            for index,fact in enumerate(facts,start=1):
                parsed.append({
                    'text':claims[index-1] if index-1<len(claims) else '',
                    'platform_evidence_id':fact['id'],
                    'trusted_claim_ru':PRODUCT_EVIDENCE_CLAIMS_RU.get(str(fact['id']),''),
                })
            grounding_gate={'valid':None,'evaluated':False,'reasons':[]}
            language_gate={'valid':None,'evaluated':False,'reasons':[]}

        return {
            'valid':False,'contract':'grounded_platform_render_v1','reasons':list(dict.fromkeys(reasons)),'items':parsed,
            'expected_evidence_ids':[str(row['id']) for row in facts],
            'provenance_owner':'platform','numbering_owner':'platform','model_writes_evidence_ids':False,
            'parser_strategy':parser_strategy,'raw_claim_count':len(claims),'raw_model_output':str(text or ''),
            'gates':{
                'presentation':{'valid':presentation_ok,'evaluated':True,'reasons':format_reasons},
                'evidence':{'valid':True,'evaluated':True,'reasons':[]},
                'grounding':grounding_gate,
                'language':language_gate,
            },
        }

    @staticmethod
    def _presentation_client_answer(contract, facts):
        items=list((contract or {}).get('items') or [])
        rows=[]
        for index,fact in enumerate(facts,start=1):
            prose=str((items[index-1] if index-1<len(items) else {}).get('text') or '').strip()
            if not prose:continue
            rows.append(f"{index}. {prose} — подтверждение: {AsyncAgentOrchestrator._evidence_display(str(fact['id']))}")
        return '\n'.join(rows)

    @staticmethod
    def _platform_capability_mismatch(llm):
        try:
            status=llm.status()
        except Exception:
            return False
        model=str(status.get('model','')).casefold()
        strict=bool(status.get('strict_errors'))
        return strict and ('smollm2-135m' in model or 'smollm-135m' in model)

    async def _execute_capability_mismatch(self,run_id,request,emit,started,llm,task_route='platform_qa'):
        status=llm.status()
        model=str(status.get('model') or 'unknown')
        selection=str(status.get('selection_name') or model)
        route='capability_gate'
        contract={
            'valid':False,'contract':'platform_evidence_linked_v2',
            'reasons':['model_capability_below_grounded_generation_floor'],
            'required_capability':'instruction-following model approximately 1.5B or stronger',
            'selected_model':model,
        }
        generation={
            'provider':str(status.get('provider') or 'openai_compatible'),'model':model,'usage':{},
            'fallback_used':False,'provider_fallback_used':False,'fallback_reason':'','finish_reason':'not_started',
            'selection_mode':str(status.get('selection_mode') or 'strict_direct'),'selection_name':selection,
            'actual_ai':selection,'strict_mode':True,'token_budget':{},'raw_model_output':'',
            'attempts':[],'format_contract':contract,'semantic_contract':contract,'experiment_variant':'AUTO_C',
            'workflow_mode':route,'task_route':task_route,'answer_origin':'quality_gate',
            'content_repair_used':False,'same_selected_route_revision_used':False,
            'same_provider_revision_used':False,'semantic_default_injection_used':False,'injected_sections':[],
        }
        duration=(time.perf_counter()-started)*1000
        metrics={
            'duration_ms':round(duration,3),'agent_count':0,'tool_calls':0,'parallel':False,
            'requires_human_approval':False,'evidence_count':0,'cost_proxy_tokens':0,'runtime':'direct',
            'llm_calls':0,'llm_fallback_count':0,'fallback_used':False,
            'llm_providers':[],'llm_models':[model],'llm_format_valid':False,'semantic_valid':False,
            'answer_origin':'quality_gate','semantic_default_injection_used':False,'content_repair_used':False,
            'experiment_variant':'AUTO_C','workflow_mode':route,'task_route':task_route,
        }
        await self._event(run_id,'run.started','capability_gate',{
            'strategy':'capability_gate','runtime':'direct','experiment_variant':'AUTO_C',
            'task_route':task_route,'workflow_mode':route,
        },emit)
        await self._event(run_id,'task.blocked','capability_gate',contract,emit)
        await self._event(run_id,'semantic.validated','quality_gate',contract,emit)
        await self._event(run_id,'run.invalid_output','capability_gate',metrics,emit)
        return {
            'plan':[{'runtime':'direct','task_route':task_route,'workflow_mode':route,'experiment_variant':'AUTO_C'}],
            'agent_results':[],
            'final':{
                'brief':'Этот режим не запускает 135M автоматически: измерения не подтвердили стабильное соблюдение grounded/agent-контракта. 135M остаётся доступна в прямом raw-чате и benchmark C v7. Для grounded-ответа или AI-агентов выберите Qwen 1.5B. Скрытая подмена не выполнялась.',
                'policy_verdict':{'allowed':True,'requires_human_approval':False,'sensitive_hits':[],
                                  'unsupported_claims':[],'evidence_count':0,'policy_version':'sales-policy-v3'},
                'generation':generation,'semantic_contract':contract,
            },
            'metrics':metrics,
        }


    async def _execute_smalltalk(self,run_id,request,emit,started):
        answer='Привет! Я готов помочь с вопросами о платформе или запустить полный sales-workflow для выбранного аккаунта.'
        contract={'valid':True,'contract':'smalltalk_v1','reasons':[]}
        generation={
            'provider':'task_router','model':'deterministic-intent-router-v1','usage':{},
            'fallback_used':False,'provider_fallback_used':False,'fallback_reason':'','finish_reason':'stop',
            'selection_mode':'task_router','selection_name':'Local Task Router','actual_ai':'модель не запускалась',
            'strict_mode':False,'token_budget':{},'raw_model_output':answer,'attempts':[],
            'format_contract':contract,'semantic_contract':contract,'experiment_variant':'',
            'workflow_mode':'local_smalltalk','task_route':'smalltalk','answer_origin':'router',
            'content_repair_used':False,'same_selected_route_revision_used':False,
            'same_provider_revision_used':False,'semantic_default_injection_used':False,'injected_sections':[],
        }
        duration=(time.perf_counter()-started)*1000
        metrics={
            'duration_ms':round(duration,3),'agent_count':0,'tool_calls':0,'parallel':False,
            'requires_human_approval':False,'evidence_count':0,'cost_proxy_tokens':0,'runtime':'direct',
            'llm_calls':0,'llm_fallback_count':0,'fallback_used':False,'llm_providers':[],
            'llm_models':[],'llm_format_valid':True,'semantic_valid':True,'answer_origin':'router',
            'semantic_default_injection_used':False,'content_repair_used':False,
            'experiment_variant':'','workflow_mode':'local_smalltalk','task_route':'smalltalk',
        }
        await self._event(run_id,'run.started','task_router',{
            'strategy':'intent_router','runtime':'direct','task_route':'smalltalk','workflow_mode':'local_smalltalk',
        },emit)
        await self._event(run_id,'task.routed','task_router',{
            'task_type':'smalltalk','reason':'greeting does not require an LLM or CRM workflow',
            'workflow_mode':'local_smalltalk',
        },emit)
        await self._event(run_id,'semantic.validated','quality_gate',contract,emit)
        await self._event(run_id,'run.completed','task_router',metrics,emit)
        return {
            'plan':[{'runtime':'direct','task_route':'smalltalk','workflow_mode':'local_smalltalk'}],
            'agent_results':[],
            'final':{
                'brief':answer,
                'policy_verdict':{'allowed':True,'requires_human_approval':False,'sensitive_hits':[],
                                  'unsupported_claims':[],'evidence_count':0,'policy_version':'sales-policy-v3'},
                'generation':generation,'semantic_contract':contract,
            },
            'metrics':metrics,
        }


    @staticmethod
    def _direct_attempt(response,contract,number):
        return {
            'attempt':number,'provider':response.provider,'model':response.model,
            'usage':response.usage,'fallback_used':response.fallback_used,
            'fallback_reason':response.fallback_reason,'finish_reason':response.finish_reason,
            'gateway_upstream':response.gateway_upstream,'gateway_failover_count':response.gateway_failover_count,
            'selection_mode':response.selection_mode,'selection_name':response.selection_name,
            'actual_ai':response.actual_ai,'strict_mode':response.strict_mode,
            'token_budget':response.token_budget or {},'raw_model_output':response.text,
            'structured_output':response.structured_output or {},
            'semantic_contract':contract,
        }

    @staticmethod
    def _direct_contract(response,expected_count=3):
        contract=assess_platform_answer(
            response.text,
            expected_count=expected_count,
            require_structured=bool((response.structured_output or {}).get('requested')),
        )
        if response.finish_reason!='stop':
            contract['reasons'].append(f"finish_reason_{response.finish_reason or 'missing'}")
            contract['valid']=False
        contract['finish_reason']=response.finish_reason
        contract['finish_reason_valid']=response.finish_reason=='stop'
        return contract


    async def _execute_langgraph(self,run_id:str,request:RunRequest,emit,started:float)->dict[str,Any]:
        from .langgraph_runtime import status,build_graph
        runtime_status=status()
        if not runtime_status['available']:
            raise RuntimeError('langgraph_runtime_not_available: install requirements-enterprise.txt')
        await self._event(run_id,'run.started','langgraph',{'strategy':request.strategy,'runtime':'langgraph'},emit)
        async def on_agent_event(typ,name,payload):
            await self._event(run_id,typ,name,payload,emit)
        graph=build_graph(self.agents,on_agent_event)
        state=await graph.ainvoke({'account_id':request.account_id,'goal':request.goal,'strategy':request.strategy,'max_discount_pct':request.max_discount_pct})
        mapping={'research':'account_research','score':'opportunity_scoring','actions':'next_best_action','risk':'risk_guard','proposal':'proposal_composer','final':'sales_manager'}
        results=[]
        for key,name in mapping.items():
            if key in state:
                row=state[key];results.append(row)
        manager=state['final'];duration=(time.perf_counter()-started)*1000
        tool_calls=[c for r in results for c in r.get('tool_calls',[])]
        generations=[r.get('data',{}).get('generation') for r in results if r.get('data',{}).get('generation')]
        llm_prompt_tokens=sum(int((g.get('usage') or {}).get('prompt_tokens',0) or 0) for g in generations);llm_completion_tokens=sum(int((g.get('usage') or {}).get('completion_tokens',0) or 0) for g in generations);llm_total_tokens=sum(int((g.get('usage') or {}).get('total_tokens',0) or 0) for g in generations)
        if not llm_total_tokens:llm_total_tokens=llm_prompt_tokens+llm_completion_tokens
        metrics={'duration_ms':round(duration,3),'agent_count':len(results),'tool_calls':len(tool_calls),'parallel':True,'requires_human_approval':manager['data']['policy_verdict']['requires_human_approval'],'evidence_count':len(manager.get('evidence',[])),'cost_proxy_tokens':llm_total_tokens or sum(len(r.get('summary','').split()) for r in results)*4,'runtime':'langgraph','llm_calls':len(generations),'llm_prompt_tokens_total':llm_prompt_tokens,'llm_completion_tokens_total':llm_completion_tokens,'llm_total_tokens_total':llm_total_tokens,'llm_fallback_count':sum(1 for g in generations if g.get('fallback_used')),'fallback_used':any(g.get('fallback_used') for g in generations),'llm_providers':sorted({g.get('provider','') for g in generations if g.get('provider')}),'llm_models':sorted({g.get('model','') for g in generations if g.get('model')}),'llm_format_valid':all(g.get('format_contract',{}).get('valid',True) for g in generations)}
        return {'plan':[{'runtime':'LangGraph StateGraph','fan_out':['research','score','actions','risk'],'fan_in':'proposal','verification':'sales_manager'}],'agent_results':results,'final':manager['data'],'metrics':metrics}

    async def _event(self,run_id,typ,source,payload,emit):
        event=AgentEvent(new_id('evt'),run_id,typ,source,utc_now(),payload).to_dict();await emit(event);await self.event_bus.publish(event)
