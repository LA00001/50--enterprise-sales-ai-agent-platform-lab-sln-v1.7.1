import asyncio,unittest
from enterprise_sales_ai_lab.resilience import retry_async,CircuitBreaker
class TestResilience(unittest.TestCase):
 def test_retry(self):
  state={"n":0}
  async def op():
   state["n"]+=1
   if state["n"]<2:raise RuntimeError("transient")
   return "ok"
  value,retries=asyncio.run(retry_async(op,attempts=3));self.assertEqual(value,"ok");self.assertEqual(retries,1)
 def test_circuit(self):
  c=CircuitBreaker(threshold=2,reset_seconds=99);c.failure();self.assertTrue(c.allow());c.failure();self.assertFalse(c.allow())
