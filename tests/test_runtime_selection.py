import unittest,shutil
from common import make_app
class TestRuntimeSelection(unittest.TestCase):
 def test_unknown_runtime_blocked(self):
  app,temp=make_app()
  with self.assertRaises(ValueError):app.submit({"account_id":"acc-001","goal":"Подготовить план пилота","runtime":"unknown"})
  app.executor.shutdown(wait=True);shutil.rmtree(temp,ignore_errors=True)
