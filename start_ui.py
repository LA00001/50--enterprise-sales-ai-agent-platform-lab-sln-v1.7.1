from __future__ import annotations
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if str(ROOT/'src') not in sys.path:sys.path.insert(0,str(ROOT/'src'))
from enterprise_sales_ai_lab.server import serve
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8144);p.add_argument('--no-browser',action='store_true');a=p.parse_args();serve(ROOT,a.host,a.port)
