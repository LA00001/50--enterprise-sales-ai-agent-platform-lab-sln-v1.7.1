import importlib.util
import shutil
import unittest

from common import make_app
from enterprise_sales_ai_lab.models import RunRequest


@unittest.skipUnless(importlib.util.find_spec('langgraph'), 'optional langgraph dependency is not installed')
class TestLangGraphOptional(unittest.TestCase):
    def test_real_langgraph_end_to_end(self):
        app,temp=make_app();events=[]
        async def go():
            async def emit(event): events.append(event)
            return await app.orchestrator.execute('langgraph-test',RunRequest('acc-001','Подготовить план пилота','parallel_reflection','langgraph'),emit)
        result=app.runtime.run_sync(go())
        self.assertEqual(result['metrics']['runtime'],'langgraph')
        self.assertEqual(result['metrics']['agent_count'],6)
        self.assertTrue(any(x['event_type']=='agent.completed' for x in events))
        app.close();shutil.rmtree(temp,ignore_errors=True)
