from __future__ import annotations
import argparse,json
from pathlib import Path
from .application import EnterpriseSalesApplication
from .server import serve

def main():
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
    s=sp.add_parser('serve');s.add_argument('--host',default='127.0.0.1');s.add_argument('--port',type=int,default=8144)
    sp.add_parser('status');sp.add_parser('benchmark')
    r=sp.add_parser('run');r.add_argument('--account',default='acc-001');r.add_argument('--goal',default='Подготовить план развития отношений и предложение пилота')
    a=p.parse_args();app=EnterpriseSalesApplication()
    if a.cmd=='serve':serve(host=a.host,port=a.port)
    elif a.cmd=='status':print(json.dumps(app.status(),ensure_ascii=False,indent=2))
    elif a.cmd=='benchmark':print(json.dumps(app.benchmark(),ensure_ascii=False,indent=2))
    else:print(json.dumps(app.submit({'account_id':a.account,'goal':a.goal}),ensure_ascii=False,indent=2))
