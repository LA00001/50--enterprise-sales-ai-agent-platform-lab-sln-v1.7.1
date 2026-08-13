from __future__ import annotations
import asyncio, hashlib, json, os, threading, time, zipfile
from pathlib import Path
from typing import Any
from .config import Settings
from .events import EventBus,KafkaEventBus,RabbitEventBus,ReliableEventBus
from .guardrails import PolicyEngine
from .integrations import status as integration_status
from .langgraph_runtime import status as langgraph_status
from .llm import build_llm_provider, DeterministicLLMProvider, OpenAICompatibleLLMProvider, probe_openai_compatible
from .models import RunRecord,RunRequest,new_id,utc_now
from .observability import MetricsRegistry,JsonLogger
from .orchestrator import AsyncAgentOrchestrator
from .retrieval import HybridRetriever
from .storage import build_run_store
from .tools import ToolRegistry
from .evaluation import EvaluationHarness
from .version import __version__
from .control_plane import ControlPlane
from .gateway import LocalAIGateway
from .experiments import CONTROL_QUESTION, create_log_catalog_zip, is_control_question, is_platform_question, log_catalog


class AsyncRuntime:
    """Single long-lived asyncio loop used by all HTTP threads and background runs."""
    def __init__(self):
        self.loop=asyncio.new_event_loop();self.thread=threading.Thread(target=self._serve,name='enterprise-agent-async-runtime',daemon=True);self._lock=threading.Lock();self._futures=set();self._closed=False;self.thread.start()
    def _serve(self):
        asyncio.set_event_loop(self.loop);self.loop.run_forever()
    def submit(self,coro):
        if self._closed:raise RuntimeError('async_runtime_closed')
        future=asyncio.run_coroutine_threadsafe(coro,self.loop)
        with self._lock:self._futures.add(future)
        def done(_):
            with self._lock:self._futures.discard(future)
        future.add_done_callback(done);return future
    def run_sync(self,coro,timeout=180):return self.submit(coro).result(timeout=timeout)
    def shutdown(self,wait=True):
        if self._closed:return
        self._closed=True
        if wait:
            with self._lock:pending=list(self._futures)
            for future in pending:
                try:future.result(timeout=30)
                except Exception:pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        if wait:self.thread.join(timeout=10)
        if not self.loop.is_running():self.loop.close()

class EnterpriseSalesApplication:
    def __init__(self,root:Path|None=None):
        self.settings=Settings.load(root);self.metrics=MetricsRegistry();self.store=build_run_store(
            self.settings.runs_dir,
            legacy_runs_dir=self.settings.legacy_runs_dir,
            idempotency_path=self.settings.idempotency_path,
        )
        self.retriever=HybridRetriever(self.settings.data_dir/'knowledge_base.json');self.tools=ToolRegistry(self.settings.data_dir,self.retriever);self.policy=PolicyEngine();self.llm=build_llm_provider();self.event_bus=self._build_event_bus();self.orchestrator=AsyncAgentOrchestrator(self.tools,self.policy,self.event_bus,self.metrics,self.llm)
        self.evaluator=EvaluationHarness(self.settings.data_dir/'eval_cases.json',self.orchestrator);self.runtime=AsyncRuntime();self.executor=self.runtime;self.started=time.time();self._latest_benchmark=self.settings.eval_dir/'latest.json'
        self.accounts=json.loads((self.settings.data_dir/'accounts.json').read_text(encoding='utf-8'));self.prompts=json.loads((self.settings.data_dir/'prompt_registry.json').read_text(encoding='utf-8'));self.policies=json.loads((self.settings.data_dir/'policies.json').read_text(encoding='utf-8'))
        self.platform_eval_suite=json.loads((self.settings.data_dir/'platform_qa_eval_v2.json').read_text(encoding='utf-8'))
        self.platform_eval_cases={str(case['id']):case for case in self.platform_eval_suite.get('cases',[]) if isinstance(case,dict) and case.get('id')}
        run_id=os.getenv('ENTERPRISE_SALES_RUN_ID',new_id('launch'));log_dir=Path(os.getenv('ENTERPRISE_SALES_RUN_LOG_DIR',str(self.settings.logs_dir/run_id)));self.logger=JsonLogger(log_dir/'application.jsonl');self.run_id=run_id
        self.experiment_logger=JsonLogger(self.settings.version_logs_dir/'experiments.jsonl')
        self.matrix_root=self.settings.version_logs_dir/'matrices';self.matrix_root.mkdir(parents=True,exist_ok=True)
        self._matrix_lock=threading.RLock();self._active_matrix_run_id='';self._matrix_cancel_requested=set()
        self._configuration_lock=threading.RLock();self._experiment_submission_lock=threading.Lock();self._active_experiment_run_id='';self.gateway=LocalAIGateway();self.control=ControlPlane(self)

    def _build_event_bus(self):
        backend=os.getenv('EVENT_BUS_BACKEND','in_memory').lower()
        if backend=='kafka':inner=KafkaEventBus(os.getenv('KAFKA_BOOTSTRAP_SERVERS','127.0.0.1:9092'))
        elif backend=='rabbitmq':inner=RabbitEventBus(os.getenv('RABBITMQ_URL','amqp://guest:guest@127.0.0.1/'))
        else:inner=EventBus()
        return ReliableEventBus(inner,self.settings.state_dir/'event_outbox.jsonl')

    def health(self):return {'status':'ok','project':'47-enterprise-sales-ai-agent-platform-lab','version':__version__,'process_id':os.getpid(),'run_id':self.run_id}
    def status(self):return {'project':'47-enterprise-sales-ai-agent-platform-lab','version':__version__,'uptime_seconds':round(time.time()-self.started,2),'accounts':len(self.accounts),'runs':len(self.store.list(500)),'runtime':{'core':'custom_async','langgraph':langgraph_status()},'llm':self.llm.status(),'event_bus':self.event_bus.status(),'run_store':self.store.status(),'integrations':integration_status(),'local_storage':str(self.settings.home_dir),'one_click_control':True,'local_gateway':self.gateway.status()}
    def list_accounts(self):return self.accounts
    def list_opportunities(self,account_id=''):return [x for x in self.tools.opportunities if not account_id or x['account_id']==account_id]
    def submit(self,payload:dict[str,Any]):
        history=[]
        for row in list(payload.get('chat_history') or [])[-12:]:
            if not isinstance(row,dict):continue
            role=str(row.get('role','')).strip().lower();content=str(row.get('content','')).strip()
            if role in {'user','assistant'} and content:history.append({'role':role,'content':content[:4000]})
        req=RunRequest(
            account_id=str(payload.get('account_id','')),goal=str(payload.get('goal','')).strip(),
            strategy=str(payload.get('strategy','parallel_reflection')),runtime=str(payload.get('runtime','custom_async')),
            idempotency_key=str(payload.get('idempotency_key','')).strip(),max_discount_pct=float(payload.get('max_discount_pct',8)),
            simulate_failure=str(payload.get('simulate_failure','')).strip(),workflow_mode=str(payload.get('workflow_mode','auto')).strip().lower(),
            experiment_variant=str(payload.get('experiment_variant','')).strip().upper(),d_provider=str(payload.get('d_provider','')).strip().lower(),
            eval_case_id=str(payload.get('eval_case_id','')).strip(),experience_mode=str(payload.get('experience_mode','auto')).strip().lower(),
            chat_history=history,system_prompt=str(payload.get('system_prompt','')).strip()[:4000],
            temperature=max(0.0,min(float(payload.get('temperature',0.2)),2.0)),
            top_p=max(0.01,min(float(payload.get('top_p',0.9)),1.0)),
            max_tokens=max(16,min(int(payload.get('max_tokens',512)),2048)),
            matrix_provider=str(payload.get('matrix_provider','')).strip().lower(),
            matrix_run_id=str(payload.get('matrix_run_id','')).strip(),
            matrix_cell_id=str(payload.get('matrix_cell_id','')).strip(),
        )
        if req.account_id and req.account_id not in self.tools.accounts:raise ValueError('unknown_account_id')
        if len(req.goal)<5:raise ValueError('goal_is_too_short')
        if req.strategy not in {'sequential','parallel','parallel_reflection'}:raise ValueError('unsupported_strategy')
        if req.runtime not in {'custom_async','langgraph'}:raise ValueError('unsupported_runtime')
        if req.workflow_mode not in {'auto','full_sales_workflow'}:raise ValueError('unsupported_workflow_mode')
        if req.experience_mode not in {'auto','direct_chat','grounded_qa','sales_agents'}:raise ValueError('unsupported_experience_mode')
        if req.experience_mode=='sales_agents' and not (req.workflow_mode=='auto' and is_platform_question(req.goal)) and req.account_id not in self.tools.accounts:raise ValueError('sales_agents_require_account')
        if req.experience_mode=='grounded_qa' and not is_platform_question(req.goal):raise ValueError('grounded_qa_supports_platform_questions_only')
        if req.experiment_variant not in {'','A','B','C','D'}:raise ValueError('unsupported_experiment_variant')
        if req.experiment_variant in {'A','B'}:raise ValueError(f'experiment_variant_archived:{req.experiment_variant}')
        if req.experiment_variant=='D' and not req.d_provider:req.d_provider='ollama'  # benchmark D keeps its historical explicit default
        if req.experiment_variant=='D' and req.d_provider not in {'ollama','lmstudio'}:raise ValueError('unsupported_d_provider')
        if not req.experiment_variant:req.d_provider=''  # legacy benchmark-only selector must not pollute product/matrix trace
        if req.matrix_provider not in {'','vllm_cpu','ollama','lmstudio'}:raise ValueError('unsupported_matrix_provider')
        if req.eval_case_id and not req.experiment_variant:raise ValueError('eval_case_requires_experiment_variant')
        if req.experiment_variant and req.eval_case_id:
            case=self.platform_eval_cases.get(req.eval_case_id)
            if not case:raise ValueError(f'unknown_platform_eval_case:{req.eval_case_id}')
            if req.goal != str(case.get('prompt','')):raise ValueError(f'eval_case_prompt_mismatch:{req.eval_case_id}')
            req.eval_expected_items=int(case.get('expected_items',3) or 3)
        elif req.experiment_variant and not is_control_question(req.goal):
            raise ValueError(f'experiment_question_is_fixed:{CONTROL_QUESTION}')
        if req.experiment_variant:
            with self._experiment_submission_lock:return self._enqueue(req,enforce_experiment_serial=True)
        return self._enqueue(req,enforce_experiment_serial=False)

    def _enqueue(self,req:RunRequest,*,enforce_experiment_serial:bool):
        existing=self.store.idempotent_run(req.idempotency_key)
        if existing:
            record=self.store.get(existing);record['idempotent_replay']=True;return record
        if enforce_experiment_serial:
            if self._active_experiment_run_id:raise ValueError(f"experiment_already_running:{self._active_experiment_run_id}")
        run_id=new_id('run');record=RunRecord(run_id,'queued',req.__dict__,utc_now(),utc_now(),new_id('corr'));self.store.create(record);self.metrics.inc('sales_agent_submissions_total',strategy=req.strategy)
        if enforce_experiment_serial:self._active_experiment_run_id=run_id
        try:self.runtime.submit(self._execute_async(run_id,req))
        except Exception:
            if enforce_experiment_serial:self._active_experiment_run_id=''
            raise
        return self.store.get(run_id)
    async def _execute_async(self,run_id,req):
        self.store.update(run_id,status='running');self.logger.write('run_started',run_id=run_id,request=req.__dict__)
        if req.experiment_variant:self.experiment_logger.write('experiment_started',run_id=run_id,request=req.__dict__)
        async def emit(event):self.store.append_event(run_id,event)
        try:
            if req.experiment_variant in {'C','D'}:
                override=self._build_experiment_provider(req)
                orchestrator=self.orchestrator
            elif req.matrix_provider:
                override=self._build_matrix_provider(req.matrix_provider)
                orchestrator=AsyncAgentOrchestrator(self.tools,self.policy,self.event_bus,self.metrics,override)
            else:
                override=None
                orchestrator=self.orchestrator
            result=await orchestrator.execute(run_id,req,emit,llm_override=override)
            contract=(result.get('final') or {}).get('semantic_contract') or {}
            generation=(result.get('final') or {}).get('generation') or {}
            raw_direct=req.experience_mode=='direct_chat' and generation.get('transport_success') is True
            valid=raw_direct or contract.get('valid') is True
            status='completed' if valid else 'invalid_output'
            error=None if valid else 'invalid_output:semantic_contract_failed:' + ','.join(contract.get('reasons') or ['unknown_reason'])
            self.store.update(run_id,status=status,error=error,**result)
            self.metrics.inc('sales_agent_quality_total',status=status,variant=req.experiment_variant or 'chat')
            self.logger.write('run_completed' if valid else 'run_invalid_output',run_id=run_id,status=status,request=req.__dict__,result=result,error=error)
            if req.experiment_variant:
                record={'run_id':run_id,'status':status,'request':req.__dict__,'result':result,'error':error,'recorded_at':utc_now()}
                self.experiment_logger.write('experiment_completed',**record)
                self._write_experiment_report(run_id,record)
        except Exception as exc:
            self.metrics.inc('sales_agent_runs_total',strategy=req.strategy,status='failed')
            changes: dict[str, Any] = {'status':'failed','error':f'{type(exc).__name__}: {exc}'}
            generation = getattr(exc, 'generation', None)
            if isinstance(generation, dict):
                changes['final'] = {'generation': generation}
            self.store.update(run_id, **changes)
            self.store.append_event(run_id,{
                'event_id':new_id('evt'),'run_id':run_id,'event_type':'run.failed','source':'application',
                'timestamp':utc_now(),'payload':{'error':changes['error'],'generation':generation or {}},
            })
            self.logger.write('run_failed',run_id=run_id,error=str(exc),generation=generation or {})
            if req.experiment_variant:
                record={'run_id':run_id,'status':'failed','request':req.__dict__,'generation':generation or {},'error':changes['error'],'recorded_at':utc_now()}
                self.experiment_logger.write('experiment_failed',**record);self._write_experiment_report(run_id,record)
        finally:
            if req.experiment_variant:
                with self._experiment_submission_lock:
                    if self._active_experiment_run_id==run_id:self._active_experiment_run_id=''

    def _build_experiment_provider(self,req:RunRequest):
        if req.experiment_variant=='C':
            return OpenAICompatibleLLMProvider(
                'http://127.0.0.1:8000/v1','vllm-local','HuggingFaceTB/SmolLM2-135M-Instruct',900,
                strict_errors=True,selection_mode='strict_direct',selection_name='C · Local vLLM CPU 135M',
            )
        if req.d_provider=='lmstudio':
            return OpenAICompatibleLLMProvider(
                'http://127.0.0.1:1234/v1','', 'qwen2.5-1.5b-instruct',900,
                strict_errors=True,selection_mode='strict_direct',selection_name='D · LM Studio Qwen 1.5B',
            )
        return OpenAICompatibleLLMProvider(
            'http://127.0.0.1:11434/v1','ollama','qwen2.5:1.5b',900,
            strict_errors=True,selection_mode='strict_direct',selection_name='D · Ollama Qwen 1.5B',
        )

    def _build_matrix_provider(self,key:str):
        key=str(key or '').strip().lower()
        if key=='vllm_cpu':
            return OpenAICompatibleLLMProvider(
                'http://127.0.0.1:8000/v1','vllm-local','HuggingFaceTB/SmolLM2-135M-Instruct',240,
                strict_errors=True,selection_mode='strict_direct',selection_name='Local vLLM CPU',
            )
        if key=='ollama':
            return OpenAICompatibleLLMProvider(
                'http://127.0.0.1:11434/v1','ollama','qwen2.5:1.5b',240,
                strict_errors=True,selection_mode='strict_direct',selection_name='Ollama',
            )
        if key=='lmstudio':
            return OpenAICompatibleLLMProvider(
                'http://127.0.0.1:1234/v1','','qwen2.5-1.5b-instruct',240,
                strict_errors=True,selection_mode='strict_direct',selection_name='LM Studio',
            )
        raise ValueError(f'unsupported_matrix_provider:{key}')

    @staticmethod
    def _atomic_json(path:Path,payload:dict[str,Any]):
        path.parent.mkdir(parents=True,exist_ok=True)
        temporary=path.with_suffix(path.suffix+'.tmp')
        temporary.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        temporary.replace(path)

    def _matrix_path(self,matrix_run_id:str)->Path:
        return self.matrix_root/matrix_run_id/'matrix.json'

    def _matrix_event(self,matrix_run_id:str,event_type:str,**payload):
        row={'event_type':event_type,'timestamp':utc_now(),**payload}
        path=self.matrix_root/matrix_run_id/'events.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        return row

    def _read_matrix(self,matrix_run_id:str):
        try:return json.loads(self._matrix_path(matrix_run_id).read_text(encoding='utf-8'))
        except (OSError,json.JSONDecodeError):return None

    def get_matrix(self,matrix_run_id:str):
        row=self._read_matrix(matrix_run_id)
        if not row:raise KeyError(matrix_run_id)
        return row

    def latest_matrix(self):
        rows=[]
        for path in self.matrix_root.glob('matrix-*/matrix.json'):
            try:rows.append(json.loads(path.read_text(encoding='utf-8')))
            except (OSError,json.JSONDecodeError):continue
        if not rows:return {'status':'not_run'}
        return sorted(rows,key=lambda row:str(row.get('started_at') or ''),reverse=True)[0]

    def start_matrix(self,payload:dict[str,Any]):
        question=str(payload.get('question') or CONTROL_QUESTION).strip()
        if not is_platform_question(question):raise ValueError(f'matrix_question_is_fixed:{CONTROL_QUESTION}')
        account_id=str(payload.get('account_id') or '').strip()
        # The fixed matrix question is about the platform itself. AI Agents must
        # route it through platform_qa_agents and therefore CRM/account context is
        # intentionally not required or injected. Keep the selected demo account
        # only as metadata for a future sales-workflow matrix question.
        if account_id and account_id not in self.tools.accounts:raise ValueError('unknown_account_id')
        with self._matrix_lock:
            if self._active_matrix_run_id:
                active=self._read_matrix(self._active_matrix_run_id)
                if active and active.get('status') in {'queued','running','stopping'}:
                    raise ValueError(f'matrix_already_running:{self._active_matrix_run_id}')
            matrix_run_id=new_id('matrix');self._active_matrix_run_id=matrix_run_id
        cells=[];ordinal=0
        for provider_key,provider_label in (
            ('vllm_cpu','Local vLLM CPU · SmolLM2-135M'),
            ('ollama','Ollama · Qwen 1.5B'),
            ('lmstudio','LM Studio · Qwen 1.5B'),
        ):
            for mode,mode_label in (
                ('direct_chat','Direct AI Chat'),('grounded_qa','Grounded Answer'),('sales_agents','AI Agents'),
            ):
                ordinal+=1
                cells.append({
                    'ordinal':ordinal,'cell_id':f'{provider_key}-{mode}','provider_key':provider_key,
                    'provider':provider_label,'mode':mode,'mode_label':mode_label,'status':'pending','run_id':'',
                    'started_at':'','completed_at':'','duration_ms':0,'failure_class':'','error':'','metrics':{},
                })
        record={
            'matrix_run_id':matrix_run_id,'version':__version__,'status':'queued','progress':0,'completed_cells':0,
            'total_cells':9,'current_cell':'','question':question,
            'question_sha256':hashlib.sha256(question.encode('utf-8')).hexdigest(),
            'account_id_for_agents':account_id,'started_at':utc_now(),'completed_at':'','sequential':True,
            'stop_after_current':False,'cells':cells,
            'logging':{
                'matrix_json':str(self.matrix_root/matrix_run_id/'matrix.json'),
                'events_jsonl':str(self.matrix_root/matrix_run_id/'events.jsonl'),
                'cell_dir':str(self.matrix_root/matrix_run_id/'cells'),
                'trace_root':str(self.settings.runs_dir),
            },
        }
        self._atomic_json(self._matrix_path(matrix_run_id),record)
        self._matrix_event(matrix_run_id,'matrix.queued',question_sha256=record['question_sha256'],total_cells=9)
        threading.Thread(target=self._run_matrix,args=(matrix_run_id,),name=f'matrix-{matrix_run_id}',daemon=True).start()
        return record

    def stop_matrix(self,matrix_run_id:str):
        with self._matrix_lock:self._matrix_cancel_requested.add(matrix_run_id)
        row=self.get_matrix(matrix_run_id)
        if row.get('status') in {'queued','running'}:
            row['status']='stopping';row['stop_after_current']=True;self._atomic_json(self._matrix_path(matrix_run_id),row)
            self._matrix_event(matrix_run_id,'matrix.stop_requested')
        return row

    def _matrix_failure_class(self,run:dict[str,Any])->str:
        contract=((run.get('final') or {}).get('semantic_contract') or {})
        reasons=list(contract.get('reasons') or [])
        if 'model_capability_below_grounded_generation_floor' in reasons:return 'capability_blocked'
        if run.get('status')=='failed':return 'transport_failure'
        if contract.get('failure_class'):return str(contract.get('failure_class'))
        if run.get('status')=='invalid_output':return 'semantic_failure'
        return ''

    @staticmethod
    def _matrix_cell_result(run:dict[str,Any],mode:str,failure_class:str)->str:
        if failure_class=='capability_blocked':return 'capability_blocked'
        if run.get('status')=='failed':return 'transport_failure'
        if mode=='direct_chat':
            generation=((run.get('final') or {}).get('generation') or {})
            if str(generation.get('finish_reason') or '').lower()!='stop':return 'raw_degraded'
            return 'raw_completed_unvalidated'
        if run.get('status')=='completed':return 'pass'
        return failure_class or 'semantic_failure'

    @staticmethod
    def _matrix_token_summary(run:dict[str,Any])->dict[str,int]:
        metrics=run.get('metrics') or {};generation=((run.get('final') or {}).get('generation') or {})
        usage=generation.get('usage') or {}
        prompt=int(metrics.get('llm_prompt_tokens_total') or usage.get('prompt_tokens') or 0)
        completion=int(metrics.get('llm_completion_tokens_total') or usage.get('completion_tokens') or 0)
        total=int(metrics.get('llm_total_tokens_total') or usage.get('total_tokens') or (prompt+completion))
        return {'prompt_tokens':prompt,'completion_tokens':completion,'total_tokens':total,'llm_calls':int(metrics.get('llm_calls') or 0)}

    def _run_matrix(self,matrix_run_id:str):
        matrix=self.get_matrix(matrix_run_id);matrix['status']='running';self._atomic_json(self._matrix_path(matrix_run_id),matrix)
        self._matrix_event(matrix_run_id,'matrix.started',question=matrix['question'],account_id=matrix['account_id_for_agents'])
        try:
            for index,cell in enumerate(matrix['cells']):
                with self._matrix_lock:cancelled=matrix_run_id in self._matrix_cancel_requested
                if cancelled:
                    break
                cell['status']='running';cell['started_at']=utc_now();matrix['current_cell']=cell['cell_id']
                self._atomic_json(self._matrix_path(matrix_run_id),matrix)
                self._matrix_event(matrix_run_id,'matrix.cell.started',ordinal=cell['ordinal'],cell_id=cell['cell_id'],provider=cell['provider'],mode=cell['mode'])
                experience=cell['mode'];is_agents=experience=='sales_agents'
                req=RunRequest(
                    account_id='',goal=matrix['question'],
                    strategy='parallel_reflection',runtime='custom_async',
                    idempotency_key=f"{matrix_run_id}:{cell['cell_id']}",max_discount_pct=8,
                    workflow_mode='auto',experience_mode=experience,
                    system_prompt='Всегда отвечай на русском языке, естественно и по существу. Технические названия можно оставлять на английском.',
                    temperature=0.2,top_p=0.9,max_tokens=(160 if cell['provider_key']=='vllm_cpu' and experience=='direct_chat' else 512),
                    matrix_provider=cell['provider_key'],matrix_run_id=matrix_run_id,matrix_cell_id=cell['cell_id'],
                )
                queued=self._enqueue(req,enforce_experiment_serial=False);run_id=str(queued['run_id']);cell['run_id']=run_id
                deadline=time.time()+1800
                while time.time()<deadline:
                    run=self.store.get(run_id) or {}
                    if run.get('status') in {'completed','failed','invalid_output'}:break
                    time.sleep(.35)
                else:
                    run=self.store.get(run_id) or {};cell['error']='matrix_cell_timeout';cell['status']='failed'
                if not cell.get('error'):
                    cell['run_status']=str(run.get('status') or 'failed');cell['error']=str(run.get('error') or '')
                else:
                    cell['run_status']='failed'
                cell['failure_class']=self._matrix_failure_class(run)
                cell['status']=self._matrix_cell_result(run,cell['mode'],cell['failure_class'])
                cell['completed_at']=utc_now();cell['metrics']=dict(run.get('metrics') or {})
                cell['duration_ms']=float(cell['metrics'].get('duration_ms') or 0)
                cell['trace_path']=str(self.settings.runs_dir/run_id/'trace.json')
                token_summary=self._matrix_token_summary(run)
                generation=((run.get('final') or {}).get('generation') or {})
                contract=((run.get('final') or {}).get('semantic_contract') or {})
                gates=contract.get('gates') or {}
                gate_summary={}
                for gate_name,gate in gates.items():
                    if not isinstance(gate,dict):continue
                    if gate.get('evaluated') is False or gate.get('valid') is None:gate_summary[gate_name]='NOT_EVALUATED'
                    elif gate.get('valid') is True:gate_summary[gate_name]='PASS'
                    else:gate_summary[gate_name]='FAIL'
                presentation_contract=(contract.get('presentation_contract') or generation.get('presentation_contract') or {})
                cell['summary']={
                    'actual_ai':str(generation.get('actual_ai') or ''),'model':str(generation.get('model') or ''),
                    **token_summary,'semantic_valid':cell['metrics'].get('semantic_valid'),
                    'task_route':str(generation.get('task_route') or cell['metrics'].get('task_route') or ''),
                    'workflow_mode':str(generation.get('workflow_mode') or cell['metrics'].get('workflow_mode') or ''),
                    'selected_evidence_ids':list(generation.get('presentation_primary_evidence_ids') or []),
                    'context_window':int((generation.get('token_budget') or {}).get('context_window') or 0),
                    'context_window_source':str((generation.get('token_budget') or {}).get('context_window_source') or ''),
                    'contract':str(contract.get('contract') or ''),'gates':gate_summary,
                    'presentation_parser_strategy':str(presentation_contract.get('parser_strategy') or ''),
                }
                cell_file=self.matrix_root/matrix_run_id/'cells'/f"{cell['ordinal']:02d}-{cell['cell_id']}.json"
                self._atomic_json(cell_file,{'matrix_run_id':matrix_run_id,'cell':cell,'run':run})
                matrix['completed_cells']=index+1;matrix['progress']=round((index+1)/len(matrix['cells'])*100,1)
                matrix['current_cell']='';self._atomic_json(self._matrix_path(matrix_run_id),matrix)
                self._matrix_event(matrix_run_id,'matrix.cell.completed',ordinal=cell['ordinal'],cell_id=cell['cell_id'],status=cell['status'],failure_class=cell['failure_class'],run_id=run_id,duration_ms=cell['duration_ms'])
            with self._matrix_lock:cancelled=matrix_run_id in self._matrix_cancel_requested
            matrix=self.get_matrix(matrix_run_id)
            matrix['completed_at']=utc_now();matrix['current_cell']=''
            matrix['status']='stopped' if cancelled else 'completed'
            matrix['progress']=round(matrix.get('completed_cells',0)/matrix.get('total_cells',9)*100,1)
            counts={}
            for cell in matrix['cells']:counts[cell['status']]=counts.get(cell['status'],0)+1
            validated_pass=counts.get('pass',0);raw_completed=counts.get('raw_completed_unvalidated',0)+counts.get('raw_degraded',0);blocked=counts.get('capability_blocked',0)
            failed_validation=sum(value for key,value in counts.items() if key not in {'pass','raw_completed_unvalidated','raw_degraded','capability_blocked','pending','running'})
            rc_target=4
            acceptance_ready=(matrix.get('completed_cells',0)==matrix.get('total_cells',9) and validated_pass==rc_target and raw_completed==3 and blocked==2 and failed_validation==0)
            matrix['summary']={'status_counts':counts,'completed_cells':matrix['completed_cells'],'total_cells':matrix['total_cells'],
                'validated_pass':validated_pass,'validated_pass_target':rc_target,'raw_completed':raw_completed,'expected_blocked':blocked,
                'failed_validation':failed_validation,'acceptance_ready':acceptance_ready}
            self._atomic_json(self._matrix_path(matrix_run_id),matrix);self._write_matrix_report(matrix)
            self._matrix_event(matrix_run_id,'matrix.completed' if not cancelled else 'matrix.stopped',summary=matrix['summary'])
        except Exception as exc:
            matrix=self._read_matrix(matrix_run_id) or {'matrix_run_id':matrix_run_id}
            matrix['status']='failed';matrix['error']=f'{type(exc).__name__}: {exc}';matrix['completed_at']=utc_now()
            self._atomic_json(self._matrix_path(matrix_run_id),matrix);self._matrix_event(matrix_run_id,'matrix.failed',error=matrix['error'])
        finally:
            with self._matrix_lock:
                self._matrix_cancel_requested.discard(matrix_run_id)
                if self._active_matrix_run_id==matrix_run_id:self._active_matrix_run_id=''

    def _write_matrix_report(self,matrix:dict[str,Any]):
        summary=matrix.get('summary') or {}
        lines=[
            f"# Matrix 3×3 · {matrix.get('matrix_run_id','')}",'',
            f"Version: {matrix.get('version','')}",f"Question SHA-256: {matrix.get('question_sha256','')}",
            f"Started: {matrix.get('started_at','')}",f"Completed: {matrix.get('completed_at','')}",
            f"Execution: {matrix.get('completed_cells',0)}/{matrix.get('total_cells',9)} ({matrix.get('progress',0)}%)",
            f"Validated PASS: {summary.get('validated_pass',0)}/{summary.get('validated_pass_target',4)} RC target",
            f"GitHub-RC acceptance ready: {'YES' if summary.get('acceptance_ready') else 'NO'}",
            f"RAW completed/unvalidated: {summary.get('raw_completed',0)}",
            f"Expected capability blocked: {summary.get('expected_blocked',0)}",
            f"Validation failures: {summary.get('failed_validation',0)}",'',
            '> 9/9 means every matrix cell was processed. It does not mean 9 validated PASS results.','',
            '| AI | Direct AI Chat | Grounded Answer | AI Agents |','|---|---|---|---|',
        ]
        by={(cell['provider_key'],cell['mode']):cell for cell in matrix.get('cells',[])}
        for key,label in (('vllm_cpu','Local vLLM CPU'),('ollama','Ollama'),('lmstudio','LM Studio')):
            values=[]
            for mode in ('direct_chat','grounded_qa','sales_agents'):
                cell=by.get((key,mode),{});status=cell.get('status','pending')
                values.append(status+(f" · {cell.get('run_id')}" if cell.get('run_id') else ''))
            lines.append(f"| {label} | {' | '.join(values)} |")
        lines.extend(['','## Per-cell evidence',''])
        for cell in matrix.get('cells',[]):
            meta=cell.get('summary') or {}
            lines.extend([
                f"### {cell.get('ordinal','?')}/9 · {cell.get('provider','')} · {cell.get('mode_label','')}",'',
                f"- Result: `{cell.get('status','')}`",
                f"- Run status: `{cell.get('run_status','')}`",
                f"- Failure class: `{cell.get('failure_class','') or 'none'}`",
                f"- Run ID: `{cell.get('run_id','')}`",
                f"- Actual AI/model: `{meta.get('actual_ai','')}` / `{meta.get('model','')}`",
                f"- Task route/workflow: `{meta.get('task_route','')}` / `{meta.get('workflow_mode','')}`",
                f"- Contract: `{meta.get('contract','')}`",
                f"- Gates: `{', '.join(f'{name}={value}' for name,value in (meta.get('gates') or {}).items()) or 'not_applicable'}`",
                f"- Presentation parser: `{meta.get('presentation_parser_strategy','') or 'not_applicable'}`",
                f"- Selected evidence IDs: `{', '.join(meta.get('selected_evidence_ids') or []) or 'none'}`",
                f"- LLM calls: {meta.get('llm_calls',0)}",
                f"- Tokens prompt/completion/total: {meta.get('prompt_tokens',0)} / {meta.get('completion_tokens',0)} / {meta.get('total_tokens',0)}",
                f"- Context window: {meta.get('context_window',0)} (`{meta.get('context_window_source','unknown') or 'unknown'}`)",
                f"- Duration: {round(float(cell.get('duration_ms') or 0)/1000,3)} s",
                f"- Trace: `{cell.get('trace_path','')}`",''
            ])
        lines.extend(['## Logging','',f"Matrix JSON: {matrix.get('logging',{}).get('matrix_json','')}",f"Matrix events: {matrix.get('logging',{}).get('events_jsonl','')}",'','Каждая выполненная ячейка имеет отдельный run trace.json/events.jsonl. Полные traces включаются в matrix ZIP.'])
        (self.matrix_root/matrix['matrix_run_id']/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

    def export_matrix(self,matrix_run_id:str):
        matrix=self.get_matrix(matrix_run_id);matrix_dir=self.matrix_root/matrix_run_id
        export_dir=self.settings.home_dir/'exports';export_dir.mkdir(parents=True,exist_ok=True)
        output=export_dir/f'EnterpriseSalesAI-matrix-3x3-{matrix_run_id}.zip';temporary=output.with_suffix('.zip.partial')
        with zipfile.ZipFile(temporary,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
            for path in sorted(matrix_dir.rglob('*')):
                if path.is_file():archive.write(path,Path('matrix')/path.relative_to(matrix_dir))
            for cell in matrix.get('cells',[]):
                run_id=str(cell.get('run_id') or '')
                trace_dir=self.settings.runs_dir/run_id
                if run_id and trace_dir.exists():
                    for path in sorted(trace_dir.rglob('*')):
                        if path.is_file():archive.write(path,Path('traces')/run_id/path.relative_to(trace_dir))
        temporary.replace(output);return output

    def _write_experiment_report(self,run_id:str,record:dict[str,Any]):
        text=json.dumps(record,ensure_ascii=False,indent=2)
        trace_dir=self.settings.runs_dir/run_id
        trace_dir.mkdir(parents=True,exist_ok=True)
        (trace_dir/'experiment.json').write_text(text,encoding='utf-8')

    def logs_catalog(self):
        return log_catalog(self.settings.home_dir/'logs')

    def export_all_logs(self):
        output,catalog=create_log_catalog_zip(self.settings.home_dir/'logs',self.settings.home_dir/'exports')
        self.logger.write('full_log_catalog_exported',archive=str(output),catalog=catalog)
        return output
    def benchmark(self):
        report=self.runtime.run_sync(self.evaluator.benchmark());self._latest_benchmark.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');return report

    def _rebuild_orchestration(self):
        with self._configuration_lock:
            self.orchestrator=AsyncAgentOrchestrator(self.tools,self.policy,self.event_bus,self.metrics,self.llm)
            self.evaluator=EvaluationHarness(self.settings.data_dir/'eval_cases.json',self.orchestrator)

    def probe_llm(self,*,base_url:str,api_key:str,model:str,timeout_seconds:float=300.0):
        return probe_openai_compatible(base_url=base_url,api_key=api_key,model=model,timeout_seconds=timeout_seconds)

    def activate_llm(
        self,
        *,
        base_url:str,
        api_key:str,
        model:str,
        timeout_seconds:float=300.0,
        strict_errors:bool=False,
        selection_mode:str='gateway',
        selection_name:str='',
    ):
        with self._configuration_lock:
            self.llm=OpenAICompatibleLLMProvider(
                base_url,api_key,model,timeout_seconds,
                strict_errors=strict_errors,
                selection_mode=selection_mode,
                selection_name=selection_name or model,
            )
            self._rebuild_orchestration()
        self.logger.write(
            'llm_provider_activated',provider='openai_compatible',model=model,base_url=base_url,
            strict_errors=strict_errors,selection_mode=selection_mode,selection_name=selection_name or model,
        )
        return self.llm.status()

    def reset_llm(self):
        with self._configuration_lock:
            self.llm=DeterministicLLMProvider()
            self._rebuild_orchestration()
        self.logger.write('llm_provider_reset',provider='deterministic')
        return self.llm.status()

    def prepare_shutdown(self, *, release_ai: bool=True):
        """Stop project UI resources while optionally preserving persistent inference runtimes.

        Automatic launcher restart / switching release folders uses ``release_ai=False`` so a
        healthy Local vLLM CPU process, Ollama and LM Studio survive the UI process restart.
        The explicit red Stop-all path uses ``release_ai=True`` and keeps the previous low-RAM
        behavior: unload providers and terminate the selected WSL distribution.
        """
        messages=[]
        def log(message):
            messages.append(str(message))
            self.logger.write('shutdown_cleanup',message=str(message))
        if not release_ai:
            self.reset_llm()
            gateway=self.control.stop_gateway()
            log('persistent_ai_runtimes_preserved=true vllm_cpu=keep ollama=keep lmstudio=keep')
            return {
                'status':'ui_stopped_ai_preserved',
                'release_ai':False,
                'gateway':gateway,
                'preserved':['vllm_cpu','ollama','lmstudio'],
                'log_tail':messages[-40:],
            }
        result=self.control._release_ai_memory({
            'terminate_wsl':True,
            'stop_lmstudio_daemon':True,
            'force_lmstudio_runtime':False,
        },log)
        return {'status':'resources_released','release_ai':True,'result':result,'log_tail':messages[-40:]}

    def close(self):
        try:self.gateway.close()
        except Exception:pass
        try:self.control.close()
        except Exception:pass
        try:self.runtime.run_sync(self.event_bus.close(),timeout=15)
        except Exception:pass
        try:self.store.close()
        except Exception:pass
        self.runtime.shutdown(wait=True)
    def latest_benchmark(self):
        try:return json.loads(self._latest_benchmark.read_text(encoding='utf-8'))
        except (OSError,json.JSONDecodeError):return None
