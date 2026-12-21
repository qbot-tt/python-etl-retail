import json
from unittest import TestCase

from model.barcode_model import BarcodeModel, split_mysql_values
from model.backend_logs_model import BackendLogsModel, LOG_COLUMNS
from model.order_model import OrderModel, ORDER_COLUMNS, ORDER_DETAIL_COLUMNS


ORDER_JSON = json.dumps({
    "orderID": "test-001", "storeID": 1766, "storeName": "测试店铺",
    "storeStatus": "open", "storeOwnUserId": 1694, "storeOwnUserTel": 12345678910,
    "dateTS": 1542436490000, "storeCreateDateTS": 1540793134000,
    "payedTotal": 12.5, "receivable": 13, "origin": 0,
    "storeGPSLongitude": "undefined", "storeShopNo": "None",
    "product": [
        {"barcode": "6901028300056", "name": "南京特醇", "count": 1,
         "pricePer": 12, "retailPrice": 12, "tradePrice": 11,
         "categoryID": 1, "unitID": 8},
        {"barcode": "6901028300056", "name": "南京特醇", "count": 2,
         "pricePer": 12, "retailPrice": 12, "tradePrice": 11,
         "categoryID": 1, "unitID": 8},
    ],
}, ensure_ascii=False)


class TestBackendLogsModel(TestCase):
    def test_parse(self):
        line = ("2023-08-29 17:29:03.476065\t[INFO]\torders_service.py\t"
                "响应时间:62ms\t重庆市\t万州区\t这里是日志信息......")
        model = BackendLogsModel(line)
        self.assertEqual(model.to_row(), (
            "2023-08-29 17:29:03.476065", "INFO", "orders_service.py", 62,
            "重庆市", "万州区", "这里是日志信息......",
        ))
        self.assertEqual(len(model.to_row()), len(LOG_COLUMNS))

    def test_bad_line(self):
        with self.assertRaises(ValueError):
            BackendLogsModel("缺少\t字段")


class TestOrderModel(TestCase):
    def test_parse_and_merge_details(self):
        model = OrderModel(ORDER_JSON)
        self.assertEqual(len(model.order_row()), len(ORDER_COLUMNS))
        self.assertEqual(model.order["order_id"], "test-001")
        self.assertEqual(model.order["pay_total"], 12.5)
        self.assertEqual(model.order["date_ts"], "2018-11-17 14:34:50")
        self.assertEqual(model.order["origin"], "0")
        self.assertEqual(model.order["store_gps_longitude"], "")
        # 相同条码合并为一条明细，数量累加
        self.assertEqual(len(model.detail_rows()), 1)
        detail = dict(zip(ORDER_DETAIL_COLUMNS, model.detail_rows()[0]))
        self.assertEqual(detail["count"], 3)
        self.assertEqual(detail["barcode"], "6901028300056")

    def test_missing_order_id(self):
        with self.assertRaises(ValueError):
            OrderModel({"storeID": 1})


class TestBarcodeModel(TestCase):
    def test_split_mysql_values(self):
        values = split_mysql_values("('a,b', 'O\\'Brien'), (NULL, 'x')")
        self.assertEqual(values, [("a,b", "O'Brien"), (None, "x")])

    def test_parse_sql_line(self):
        line = ("INSERT INTO `sys_barcode` VALUES (' 014779000888 ', '日本眉机', "
                "'规格', '商标', '上海', '个', '厂家', '1', '80', "
                "'2017-07-10 19:09:09', null, null, null, null);")
        models = BarcodeModel.parse_sql_line(line)
        self.assertEqual(len(models), 1)
        row = dict(zip(
            ("code", "name", "spec", "trademark", "addr", "units", "factory_name",
             "trade_price", "retail_price", "update_at", "wholeunit", "wholenum", "img", "src"),
            models[0].to_row(),
        ))
        self.assertEqual(row["code"], "014779000888")
        self.assertEqual(row["name"], "日本眉机")
        self.assertEqual(row["trade_price"], 1.0)

    def test_non_insert_line(self):
        self.assertEqual(BarcodeModel.parse_sql_line("CREATE TABLE x (id int);"), [])
