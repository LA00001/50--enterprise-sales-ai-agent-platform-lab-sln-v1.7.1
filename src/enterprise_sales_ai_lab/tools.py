from __future__ import annotations
import asyncio, json, time
from pathlib import Path
from typing import Any, Callable, Awaitable
from .retrieval import HybridRetriever

class ToolRegistry:
    def __init__(self,data_dir:Path,retriever:HybridRetriever):
        self.accounts={x['account_id']:x for x in json.loads((data_dir/'accounts.json').read_text(encoding='utf-8'))}
        self.opportunities=json.loads((data_dir/'opportunities.json').read_text(encoding='utf-8')); self.retriever=retriever
        self.allowed={'crm_get_account','crm_list_opportunities','knowledge_search','pricing_simulator','meeting_slot_demo','compliance_rules'}
    async def call(self,name:str,arguments:dict[str,Any])->dict[str,Any]:
        if name not in self.allowed:raise PermissionError(f'tool_not_allowed:{name}')
        started=time.perf_counter(); await asyncio.sleep(.012)
        if name=='crm_get_account': result=self.accounts.get(arguments['account_id']) or {}
        elif name=='crm_list_opportunities': result=[x for x in self.opportunities if x['account_id']==arguments['account_id']]
        elif name=='knowledge_search': result=self.retriever.search(arguments['query'],int(arguments.get('limit',4)))
        elif name=='pricing_simulator':
            amount=float(arguments.get('amount',0)); discount=float(arguments.get('discount_pct',0)); result={'list_amount':amount,'discount_pct':discount,'net_amount':round(amount*(1-discount/100),2),'margin_guard':'review' if discount>10 else 'ok'}
        elif name=='meeting_slot_demo':result={'slots':['2026-08-06T10:00:00+03:00','2026-08-06T15:30:00+03:00'],'mode':'demo_no_external_write'}
        elif name=='compliance_rules':result={'mandatory':['evidence','human approval for material commitments','no secrets in prompts'],'version':'sales-policy-v3'}
        return {'tool':name,'arguments':arguments,'result':result,'latency_ms':round((time.perf_counter()-started)*1000,3)}
