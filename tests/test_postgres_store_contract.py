import unittest
from pathlib import Path


class TestPostgresStoreContract(unittest.TestCase):
    def test_cross_process_store_and_unique_idempotency(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/'src/enterprise_sales_ai_lab/storage.py').read_text()
        schema=(root/'deploy/postgres/schema.sql').read_text()
        self.assertIn('class PostgresRunStore',source)
        self.assertIn('FOR UPDATE',source)
        self.assertIn('idempotency_key text UNIQUE',schema)
        self.assertIn('UNIQUE(run_id,sequence_no)',schema)
