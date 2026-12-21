from unittest import TestCase
from util.time_util import ts10_to_date_str,ts13_to_date_str

class TestTimeUtil(TestCase):
    def setUp(self) -> None:
        pass
    def test_ts10_to_date_str(self):
        ts = 1796665150
        ts10_str = ts10_to_date_str(ts)
        self.assertEqual(ts10_str,'2026-12-08 01:39:10')

    def test_ts13_to_date_str(self):
        ts = 1796665150223
        ts13_str = ts13_to_date_str(ts)
        self.assertEqual(ts13_str,'2026-12-08 01:39:10')
    def tearDown(self) -> None:
        pass