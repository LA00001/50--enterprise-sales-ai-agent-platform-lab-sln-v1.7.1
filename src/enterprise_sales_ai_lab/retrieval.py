from __future__ import annotations
import json, math, re
from collections import Counter
from pathlib import Path
from typing import Any
TOKEN=re.compile(r"[a-zа-яё0-9]+",re.I)
def tokens(text:str)->list[str]:return TOKEN.findall(text.lower().replace('ё','е'))

class HybridRetriever:
    def __init__(self,path:Path):
        self.docs=json.loads(path.read_text(encoding='utf-8')); self.doc_tokens=[tokens(d['text']+' '+d.get('title','')) for d in self.docs]
        self.df=Counter(t for doc in self.doc_tokens for t in set(doc)); self.avg=sum(map(len,self.doc_tokens))/max(1,len(self.doc_tokens))
        self.vectors=[Counter(doc) for doc in self.doc_tokens]
    def _bm25(self,q:list[str],idx:int)->float:
        doc=self.doc_tokens[idx]; freq=Counter(doc); n=len(self.docs); score=0.0
        for term in q:
            f=freq[term]
            if not f:continue
            idf=math.log(1+(n-self.df[term]+.5)/(self.df[term]+.5)); norm=1-.75+.75*len(doc)/max(1,self.avg)
            score+=idf*f*2.5/(f+1.5*norm)
        return score
    def _cos(self,q:Counter,idx:int)->float:
        d=self.vectors[idx]; dot=sum(q[k]*d[k] for k in q); a=math.sqrt(sum(v*v for v in q.values())); b=math.sqrt(sum(v*v for v in d.values())); return dot/(a*b) if a and b else 0
    @staticmethod
    def _norm(values:list[float])->list[float]:
        lo,hi=min(values,default=0),max(values,default=0)
        return [0.0 if hi==lo else (v-lo)/(hi-lo) for v in values]
    def search(self,query:str,limit:int=5)->list[dict[str,Any]]:
        q=tokens(query); qc=Counter(q); bm=[self._bm25(q,i) for i in range(len(self.docs))]; vc=[self._cos(qc,i) for i in range(len(self.docs))]
        bn,vn=self._norm(bm),self._norm(vc); scores=[.5*a+.5*b for a,b in zip(bn,vn)]
        order=sorted(range(len(scores)),key=lambda i:scores[i],reverse=True)[:limit]
        return [{**self.docs[i],'score':round(scores[i],4),'bm25':round(bm[i],4),'vector':round(vc[i],4),'rank':r+1} for r,i in enumerate(order)]
