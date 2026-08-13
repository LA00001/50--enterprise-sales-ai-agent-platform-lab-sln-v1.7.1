from __future__ import annotations
import asyncio, json, statistics, time
from pathlib import Path
from typing import Any
from .models import RunRequest,new_id
from .stats import percentile

class EvaluationHarness:
    def __init__(self,path:Path,orchestrator):self.cases=json.loads(path.read_text(encoding='utf-8'));self.orchestrator=orchestrator
    async def benchmark(self,strategies:list[str]|None=None)->dict[str,Any]:
        strategies=strategies or ['sequential','parallel','parallel_reflection']; report={'benchmark_id':new_id('bench'),'strategies':{},'cases':len(self.cases)}
        for strategy in strategies:
            rows=[]
            for case in self.cases:
                events=[]
                async def emit(e):events.append(e)
                st=time.perf_counter(); result=await self.orchestrator.execute(new_id('eval'),RunRequest(case['account_id'],case['goal'],strategy,max_discount_pct=case.get('discount_pct',8)),emit);lat=(time.perf_counter()-st)*1000
                tools={c['tool'] for r in result['agent_results'] for c in r.get('tool_calls',[])}; expected=set(case.get('expected_tools',[]))
                success=expected.issubset(tools) and result['metrics']['evidence_count']>=case.get('min_evidence',1)
                approval=result['metrics']['requires_human_approval']==case.get('requires_human_approval',False)
                rows.append({'case_id':case['case_id'],'success':success,'approval_correct':approval,'latency_ms':lat,'tool_accuracy':len(expected&tools)/max(1,len(expected)),'evidence_count':result['metrics']['evidence_count']})
            report['strategies'][strategy]={'task_success_rate':sum(r['success'] for r in rows)/len(rows),'approval_accuracy':sum(r['approval_correct'] for r in rows)/len(rows),'tool_accuracy':statistics.mean(r['tool_accuracy'] for r in rows),'mean_latency_ms':statistics.mean(r['latency_ms'] for r in rows),'p95_latency_ms':percentile([r['latency_ms'] for r in rows],.95),'rows':rows}
        seq=report['strategies'].get('sequential',{}).get('mean_latency_ms',0);par=report['strategies'].get('parallel',{}).get('mean_latency_ms',0);report['parallelism_gain']=round(seq/par,3) if par else None
        return report
