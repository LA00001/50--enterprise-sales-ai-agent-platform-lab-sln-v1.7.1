import unittest
from pathlib import Path
from enterprise_sales_ai_lab.retrieval import HybridRetriever
class TestRetrieval(unittest.TestCase):
 def test_hybrid(self):
  r=HybridRetriever(Path(__file__).resolve().parents[1]/'data/knowledge_base.json').search('parallel orchestration retry circuit breaker',3)
  self.assertEqual(len(r),3);self.assertIn('production',(r[0]['title']+r[1]['title']+r[2]['title']).lower())
