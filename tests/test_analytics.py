"""业务分析服务测试：验证 SQL 定义、CSV 输出与 ADS 表写入。"""
import csv
import unittest
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from config import project_config as conf
from service import analytics_service
from service.analytics_service import ANALYSES, _summary_select_sql, run
from util.mysql_util import MYSQL_Util


class TestAnalyticsDefinitions(TestCase):
    def test_analysis_definitions(self):
        self.assertEqual(len(ANALYSES), 9)
        for table, cols, sql, prefix, columns in ANALYSES:
            self.assertIn("GROUP BY", sql.upper())
            self.assertTrue(table.startswith("ads_"))
            # 每个 CSV 列名都必须在建表 DDL 中出现
            for column in columns:
                self.assertIn(column, cols)

    def test_summary_sql_columns(self):
        sql = _summary_select_sql()
        self.assertIn("SELECT", sql.upper())
        self.assertIn("FROM orders", sql)
        self.assertIn("SUM(gross_margin)", sql)  # 毛利计算取自数据集字段
        self.assertIn("HOUR(date_ts)", sql)              # 峰值时段


class TestAnalyticsRun(TestCase):
    def setUp(self):
        try:
            util = MYSQL_Util()
            util.close()
        except Exception:
            raise unittest.SkipTest("MySQL 不可用")

    def test_analytics_writes_ads_tables_and_csv(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(conf, "ads_output_csv_root_path", tmp):
                stats = run(dry_run=False)
            self.assertEqual(stats["files_failed"], 0, stats["errors"])
            self.assertGreater(stats["rows_written"], 100)
            files = list(Path(tmp).glob("*.csv"))
            self.assertEqual(len(files), 10)  # 9 类分析 + 1 个汇总

            summary_csv = Path(tmp) / "ads_business_summary.csv"
            with open(summary_csv, encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(int(rows[0]["total_orders"]), 50000)
            self.assertEqual(float(rows[0]["total_amount"]), 105240412.75)

    def test_analytics_dry_run(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(conf, "ads_output_csv_root_path", tmp):
                stats = run(dry_run=True)
            self.assertEqual(stats["files_failed"], 0, stats["errors"])
            self.assertGreater(stats["rows_written"], 100)
