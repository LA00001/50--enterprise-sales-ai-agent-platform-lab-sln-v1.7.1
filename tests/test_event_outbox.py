import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from enterprise_sales_ai_lab.events import EventBus, ReliableEventBus


class FailingBus(EventBus):
    backend='failing'
    async def publish(self,event): raise ConnectionError('broker_down')


class TestEventOutbox(unittest.TestCase):
    def test_failed_publish_goes_to_outbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'outbox.jsonl';bus=ReliableEventBus(FailingBus(),path)
            asyncio.run(bus.publish({'run_id':'run-1','event_type':'run.started'}))
            row=json.loads(path.read_text().strip())
            self.assertEqual(row['event']['run_id'],'run-1');self.assertIn('broker_down',row['error'])
