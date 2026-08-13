import unittest
from pathlib import Path
class TestTraceHistoryUI(unittest.TestCase):
    def test_trace_history_contract(self):
        root=Path(__file__).resolve().parents[1];html=(root/'web/index.html').read_text(encoding='utf-8');js=(root/'web/app.js').read_text(encoding='utf-8');css=(root/'web/styles.css').read_text(encoding='utf-8')
        for identifier in ('runHistoryList','traceLastSuccessful','traceLastClient','traceProviderFilter','traceModelFilter','traceFallbackFilter','traceContractFilter','traceReferenceOnly'): self.assertIn(identifier,html)
        self.assertIn('isStrictSuccessfulRun',js);self.assertIn('formatRunDate',js);self.assertIn('gateway_upstream',js);self.assertIn('Открыть trace этого ответа',js);self.assertIn('run-history-item',css)
    def test_client_first_navigation_is_preserved(self):
        root=Path(__file__).resolve().parents[1];html=(root/'web/index.html').read_text(encoding='utf-8');js=(root/'web/app.js').read_text(encoding='utf-8')
        self.assertIn('id="tab-client" class="tab active"',html);self.assertIn('id="engineerNav" class="engineer-nav" hidden',html);self.assertIn('setEngineerConsole(false)',js)
