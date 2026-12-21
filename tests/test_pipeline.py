"""三源 dry-run 集成测试：用临时目录验证解析、CSV 备份与统计，不依赖 MySQL。"""
import json
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from config import project_config as conf
from json_service import run as run_orders
from service.barcode_service import run as run_barcode
from service.base_service import CsvBackup
from service.logs_service import run as run_logs

ORDER = {
    "orderID": "integration-001", "storeID": 1, "storeName": "测试店",
    "dateTS": 1542436490000, "payedTotal": 9.9,
    "product": [{"barcode": "123456789", "name": "测试商品", "count": 2,
                 "pricePer": 9.9, "retailPrice": 10, "tradePrice": 8,
                 "categoryID": 1, "unitID": 1}],
}
LOG_LINE = ("2026-12-19 20:01:03.476065\t[INFO]\torders_service.py\t响应时间:62ms\t"
            "湖南省\t长沙市\t这里是日志信息......")
BARCODE_LINE = ("INSERT INTO `sys_barcode` VALUES ('123456789', '测试商品', '', '', '', "
                "'个', '', '8', '10', '2017-07-10 19:09:09', null, null, null, null);")


class TestPipelineDryRun(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sources = {}
        for key in ("json", "log", "sql"):
            path = self.root / f"data_{key}"
            path.mkdir()
            self.sources[key] = str(path)
        (Path(self.sources["json"]) / "x00").write_text(
            json.dumps(ORDER, ensure_ascii=False) + "\n", encoding="utf-8")
        (Path(self.sources["log"]) / "test.log").write_text(
            LOG_LINE + "\n", encoding="utf-8")
        (Path(self.sources["sql"]) / "barcode.sql").write_text(
            BARCODE_LINE + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_sources_dry_run(self):
        output = self.root / "output"
        patches = [
            patch.object(conf, "json_data_path", self.sources["json"]),
            patch.object(conf, "backend_logs_data_root_path", self.sources["log"]),
            patch.object(conf, "barcode_sql_data_path", self.sources["sql"]),
            patch.object(conf, "orders_output_csv_root_path", str(output / "orders")),
            patch.object(conf, "orders_detail_output_csv_root_path", str(output / "detail")),
            patch.object(conf, "logs_output_csv_root_path", str(output / "logs")),
            patch.object(conf, "barcode_output_csv_root_path", str(output / "barcode")),
        ]
        for item in patches:
            item.start()
        try:
            order_stats = run_orders(dry_run=True)
            log_stats = run_logs(dry_run=True)
            barcode_stats = run_barcode(dry_run=True)
        finally:
            for item in reversed(patches):
                item.stop()

        self.assertEqual(order_stats["rows_written"], 1)
        self.assertEqual(order_stats["detail_rows"], 1)
        self.assertEqual(log_stats["rows_written"], 1)
        self.assertEqual(barcode_stats["rows_written"], 1)
        self.assertEqual(order_stats["files_failed"], 0)
        self.assertEqual(log_stats["files_failed"], 0)
        self.assertEqual(barcode_stats["files_failed"], 0)

        for name in ("orders", "detail", "logs", "barcode"):
            files = list((output / name).glob("*.csv"))
            self.assertEqual(len(files), 1, f"{name} 应生成 1 个 CSV 备份")
            self.assertTrue(files[0].read_text(encoding="utf-8-sig").strip())


class TestCsvBackup(TestCase):
    """增量全跳过时不应生成只有表头的空 CSV，避免覆盖历史备份。"""

    def test_no_empty_file_when_no_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup = CsvBackup(tmp, "empty", ("a", "b"))
            backup.close()
            self.assertEqual(list(Path(tmp).glob("*.csv")), [])
            self.assertEqual(backup.count, 0)

    def test_header_and_rows_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            with CsvBackup(tmp, "data", ("a", "b")) as backup:
                backup.write_rows([(1, "x"), (2, "y")])
            files = list(Path(tmp).glob("*.csv"))
            self.assertEqual(len(files), 1)
            lines = files[0].read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0], "a,b")
