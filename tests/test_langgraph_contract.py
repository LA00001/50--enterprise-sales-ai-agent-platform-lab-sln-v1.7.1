import unittest
from pathlib import Path


class TestLangGraphContract(unittest.TestCase):
    def test_real_stategraph_api_is_used(self):
        text=(Path(__file__).resolve().parents[1]/'src/enterprise_sales_ai_lab/langgraph_runtime.py').read_text()
        self.assertIn('StateGraph',text);self.assertIn('graph.add_edge(name, "proposal")',text)
        self.assertIn('graph.add_conditional_edges',text)
