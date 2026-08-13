import unittest,time,shutil
from common import make_app
class TestIdempotency(unittest.TestCase):
 def test_replay(self):
  app,temp=make_app();p={'account_id':'acc-001','goal':'Подготовить план пилота','idempotency_key':'same'};a=app.submit(p);b=app.submit(p);self.assertEqual(a['run_id'],b['run_id']);self.assertTrue(b['idempotent_replay']);app.executor.shutdown(wait=True);shutil.rmtree(temp,ignore_errors=True)
