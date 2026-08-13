import unittest,shutil
from common import make_app
class TestBenchmark(unittest.TestCase):
 def test_benchmark(self):
  app,temp=make_app();r=app.benchmark();self.assertIn('parallelism_gain',r);self.assertEqual(r['cases'],4);self.assertGreaterEqual(r['strategies']['parallel']['task_success_rate'],.75);self.assertGreater(r['parallelism_gain'],1.5);app.executor.shutdown(wait=True);shutil.rmtree(temp,ignore_errors=True)
