import unittest,threading,urllib.request,urllib.error,json,os,tempfile,shutil,zipfile,io
from pathlib import Path
from enterprise_sales_ai_lab.application import EnterpriseSalesApplication
from enterprise_sales_ai_lab.server import Server,Handler
class TestServer(unittest.TestCase):
 def test_health(self):
  root=Path(__file__).resolve().parents[1];temp=Path(tempfile.mkdtemp());os.environ['ENTERPRISE_SALES_AGENT_HOME']=str(temp/'home');app=EnterpriseSalesApplication(root);server=Server(('127.0.0.1',0),Handler,app);threading.Thread(target=server.serve_forever,daemon=True).start();port=server.server_address[1]
  with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health') as r:data=json.load(r)
  self.assertEqual(data['project'],'47-enterprise-sales-ai-agent-platform-lab');server.shutdown();server.server_close();app.close();shutil.rmtree(temp,ignore_errors=True)
 def test_complete_log_export_is_protected_and_downloadable(self):
  root=Path(__file__).resolve().parents[1];temp=Path(tempfile.mkdtemp());os.environ['ENTERPRISE_SALES_AGENT_HOME']=str(temp/'home');app=EnterpriseSalesApplication(root);server=Server(('127.0.0.1',0),Handler,app);threading.Thread(target=server.serve_forever,daemon=True).start();port=server.server_address[1]
  try:
   with self.assertRaises(urllib.error.HTTPError) as denied:urllib.request.urlopen(f'http://127.0.0.1:{port}/api/control/logs/export')
   self.assertEqual(denied.exception.code,403)
   request=urllib.request.Request(f'http://127.0.0.1:{port}/api/control/logs/export',headers={'X-Control-Token':app.control.token})
   with urllib.request.urlopen(request) as response:data=response.read()
   with zipfile.ZipFile(io.BytesIO(data)) as archive:self.assertIn('LOG_CATALOG.json',archive.namelist())
  finally:
   server.shutdown();server.server_close();app.close();shutil.rmtree(temp,ignore_errors=True)
