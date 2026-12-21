from unittest import TestCase

from util.time_util import to_db_datetime, ts10_to_date_str, ts13_to_date_str


class TestTimeUtil(TestCase):
    def test_ts10(self):
        self.assertEqual(ts10_to_date_str(1796665150), "2026-12-08 01:39:10")

    def test_ts13(self):
        self.assertEqual(ts13_to_date_str(1796665150223), "2026-12-08 01:39:10")

    def test_to_db_datetime(self):
        self.assertEqual(to_db_datetime(1542436490000), "2018-11-17 14:34:50")
        self.assertEqual(to_db_datetime(1542436490), "2018-11-17 14:34:50")
        self.assertIsNone(to_db_datetime("undefined"))
        self.assertIsNone(to_db_datetime(0))
