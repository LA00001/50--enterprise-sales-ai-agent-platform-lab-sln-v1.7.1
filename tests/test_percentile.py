import unittest
from enterprise_sales_ai_lab.stats import percentile


class TestPercentile(unittest.TestCase):
    def test_small_sample_p95_is_close_to_maximum(self):
        values = [112.84, 79.63, 76.24, 86.69]
        p95 = percentile(values, 0.95)
        self.assertGreater(p95, 108)
        self.assertLessEqual(p95, max(values))

    def test_single_value(self):
        self.assertEqual(percentile([7.0], 0.95), 7.0)
