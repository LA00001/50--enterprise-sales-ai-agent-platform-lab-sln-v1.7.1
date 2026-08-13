from pathlib import Path
import shutil,tempfile
from enterprise_sales_ai_lab.application import EnterpriseSalesApplication

def make_app():
    root=Path(__file__).resolve().parents[1];temp=Path(tempfile.mkdtemp(prefix='sales-agent-test-'));import os;os.environ['ENTERPRISE_SALES_AGENT_HOME']=str(temp/'home');return EnterpriseSalesApplication(root),temp
