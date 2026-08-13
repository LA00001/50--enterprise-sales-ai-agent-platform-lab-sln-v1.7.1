import unittest
from pathlib import Path


class TestEnterpriseServices(unittest.TestCase):
    def test_workers_and_grpc_are_implemented(self):
        root=Path(__file__).resolve().parents[1]
        grpc=(root/'services/grpc_service.py').read_text();kafka=(root/'services/kafka_worker.py').read_text();rabbit=(root/'services/rabbitmq_worker.py').read_text()
        self.assertIn('SubmitRun',grpc);self.assertIn('StreamRun',grpc)
        self.assertIn('enable_auto_commit=False',kafka);self.assertIn('.dlq',kafka)
        self.assertIn('x-dead-letter-exchange',rabbit);self.assertIn('prefetch_count',rabbit)
