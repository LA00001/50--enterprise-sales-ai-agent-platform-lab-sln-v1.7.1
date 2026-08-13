from __future__ import annotations
import json, threading, time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from .models import utc_now
from .stats import percentile

class MetricsRegistry:
    def __init__(self):
        self._lock=threading.RLock(); self.counters=Counter(); self.latencies=defaultdict(list); self.gauges={}
    def inc(self,name:str,value:float=1,**labels):
        key=(name,tuple(sorted(labels.items())))
        with self._lock:self.counters[key]+=value
    def observe(self,name:str,value:float,**labels):
        key=(name,tuple(sorted(labels.items())))
        with self._lock:self.latencies[key].append(float(value))
    def gauge(self,name:str,value:float,**labels):
        key=(name,tuple(sorted(labels.items())))
        with self._lock:self.gauges[key]=float(value)
    def snapshot(self)->dict[str,Any]:
        with self._lock:
            return {
              'counters':[{'name':k[0],'labels':dict(k[1]),'value':v} for k,v in self.counters.items()],
              'latencies':[{'name':k[0],'labels':dict(k[1]),'count':len(v),'mean':sum(v)/len(v),'p95':percentile(v,.95)} for k,v in self.latencies.items() if v],
              'gauges':[{'name':k[0],'labels':dict(k[1]),'value':v} for k,v in self.gauges.items()],
            }
    def prometheus(self)->str:
        lines=[]
        snap=self.snapshot()
        for row in snap['counters']:
            labels=','.join(f'{k}="{v}"' for k,v in row['labels'].items()); suffix='{'+labels+'}' if labels else ''
            lines.append(f"{row['name']}{suffix} {row['value']}")
        for row in snap['latencies']:
            labels=','.join(f'{k}="{v}"' for k,v in row['labels'].items()); suffix='{'+labels+'}' if labels else ''
            lines += [f"{row['name']}_count{suffix} {row['count']}",f"{row['name']}_mean{suffix} {row['mean']}",f"{row['name']}_p95{suffix} {row['p95']}"]
        for row in snap['gauges']:
            labels=','.join(f'{k}="{v}"' for k,v in row['labels'].items()); suffix='{'+labels+'}' if labels else ''
            lines.append(f"{row['name']}{suffix} {row['value']}")
        return '\n'.join(lines)+'\n'

class JsonLogger:
    def __init__(self,path:Path): self.path=path; path.parent.mkdir(parents=True,exist_ok=True); self._lock=threading.Lock()
    def write(self,event:str,**fields):
        row={'timestamp':utc_now(),'event':event,**fields}
        with self._lock:
            with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
