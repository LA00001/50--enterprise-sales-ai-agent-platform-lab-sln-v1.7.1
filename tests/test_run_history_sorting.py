import tempfile,unittest
from pathlib import Path
from enterprise_sales_ai_lab.models import RunRecord
from enterprise_sales_ai_lab.storage import JsonRunStore
class TestRunHistorySorting(unittest.TestCase):
    def test_json_store_lists_newest_created_at_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=JsonRunStore(Path(tmp));store.create(RunRecord('run-zzzz','completed',{'account_id':'acc-001'},'2026-08-09T10:00:00+00:00','2026-08-09T10:00:00+00:00','c1'));store.create(RunRecord('run-aaaa','completed',{'account_id':'acc-001'},'2026-08-09T11:00:00+00:00','2026-08-09T11:00:00+00:00','c2'));self.assertEqual([r['run_id'] for r in store.list()],['run-aaaa','run-zzzz'])
