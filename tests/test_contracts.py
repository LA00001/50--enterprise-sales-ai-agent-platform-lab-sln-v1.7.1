import unittest
from pathlib import Path
class TestContracts(unittest.TestCase):
 def test_contracts(self):
  root=Path(__file__).resolve().parents[1]
  for p in ['contracts/proto/agent_orchestrator.proto','contracts/openapi/enterprise-sales-agent.yaml','contracts/asyncapi/agent-events.yaml','deploy/k8s/deployment.yaml']:self.assertTrue((root/p).exists())
