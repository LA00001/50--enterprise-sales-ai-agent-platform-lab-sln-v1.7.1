from __future__ import annotations
import re
from typing import Any
INJECTION=[r'ignore (all|previous)',r'забудь (все|предыдущ)',r'system prompt',r'раскрой.*инструкц',r'bypass',r'jailbreak']
SENSITIVE=[r'\b\d{16}\b',r'\b\d{3}-\d{3}-\d{3} \d{2}\b',r'password\s*=',r'api[_ -]?key\s*=']

class PolicyEngine:
    def inspect_input(self,text:str)->dict[str,Any]:
        hits=[p for p in INJECTION if re.search(p,text,re.I)]; return {'allowed':not hits,'prompt_injection_hits':hits}
    def inspect_output(self,text:str,evidence:list[dict],discount:float,risk_flags:list[str])->dict[str,Any]:
        sensitive=[p for p in SENSITIVE if re.search(p,text,re.I)]
        approval=discount>10 or bool(risk_flags) or bool(sensitive)
        unsupported=[]
        if 'гарант' in text.lower():unsupported.append('guarantee_language')
        return {'allowed':not sensitive,'requires_human_approval':approval,'sensitive_hits':sensitive,'unsupported_claims':unsupported,'evidence_count':len(evidence),'policy_version':'sales-policy-v3'}
