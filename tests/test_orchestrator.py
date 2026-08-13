import unittest,asyncio,shutil
from common import make_app
from enterprise_sales_ai_lab.models import RunRequest
class TestOrchestrator(unittest.TestCase):
 def test_parallel_run(self):
  app,temp=make_app();events=[]
  async def go():
   async def emit(e):events.append(e)
   return await app.orchestrator.execute('test-run',RunRequest('acc-001','Подготовить план пилота','parallel_reflection'),emit)
  result=app.runtime.run_sync(go());self.assertEqual(len(result['agent_results']),6);self.assertGreater(result['metrics']['tool_calls'],5);self.assertTrue(result['metrics']['llm_format_valid']);self.assertEqual(result['final']['generation']['finish_reason'],'stop');self.assertTrue(events);shutil.rmtree(temp,ignore_errors=True)
