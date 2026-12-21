"""电商数据集模型与采集测试：验证自关联、字段映射与 dry-run 采集。"""
import csv
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from config import project_config as conf
from model.ecommerce_model import (
    OrderModel, OrderDetailModel, ProductModel, StoreModel,
    ECOM_ORDER_COLUMNS, ECOM_DETAIL_COLUMNS,
)
from service.ecommerce_service import run as run_ecommerce


ORDER_ROW = {
    "订单ID": "O000001", "订单日期": "2025-02-22", "订单时间": "2025-02-22 23:37:00",
    "客户ID": "C000561", "门店ID": "S1002", "销售渠道": "企业团购", "支付方式": "货到付款",
    "订单状态": "已完成", "商品金额": "3274.32", "折扣金额": "265.16", "运费": "0",
    "实付金额": "3274.32", "退款金额": "0", "成本金额": "2197.27", "毛利额": "1077.05",
    "是否新客首单": "否",
}
DETAIL_ROW = {
    "订单明细ID": "L000001_1", "订单ID": "O000001", "商品ID": "P00054", "数量": "1",
    "成交单价": "889.93", "成交金额": "889.93", "折扣金额": "46.84",
    "成本金额": "521.36", "毛利额": "368.57",
}
PRODUCT_ROW = {
    "商品ID": "P00054", "商品名称": "米果洗发水轻享版", "一级类目": "个护清洁",
    "二级类目": "洗发护发", "三级类目": "洗发水", "品牌": "米果",
    "标价": "980.00", "成本价": "521.36",
}
STORE_ROW = {
    "门店ID": "S1002", "门店名称": "深圳市体验店", "大区": "华南", "省份": "广东",
    "城市": "深圳市", "渠道类型": "综合", "开业日期": "2019-03-15",
}


class TestEcommerceModels(TestCase):
    def test_product_and_store(self):
        product = ProductModel(PRODUCT_ROW)
        self.assertEqual(product.code, "P00054")
        self.assertEqual(product.data["brand"], "米果")
        store = StoreModel(STORE_ROW)
        self.assertEqual(store.store_id, "S1002")
        self.assertEqual(store.data["province"], "广东")

    def test_order_with_store_join(self):
        stores = {"S1002": StoreModel(STORE_ROW).data}
        order = OrderModel(ORDER_ROW, stores, detail_qty=1)
        row = dict(zip(ECOM_ORDER_COLUMNS, order.to_row()))
        self.assertEqual(row["order_id"], "O000001")
        self.assertEqual(row["store_name"], "深圳市体验店")
        self.assertEqual(row["store_province"], "广东")
        self.assertEqual(row["product_count"], 1)
        self.assertEqual(float(row["pay_total"]), 3274.32)

    def test_detail_self_join_and_detail_id(self):
        products = {"P00054": ProductModel(PRODUCT_ROW).data}
        detail = OrderDetailModel(DETAIL_ROW, products)
        row = dict(zip(ECOM_DETAIL_COLUMNS, detail.to_row()))
        self.assertEqual(row["detail_id"], "L000001_1")
        self.assertEqual(row["barcode"], "P00054")  # 关联商品维表
        self.assertEqual(row["name"], "米果洗发水轻享版")
        self.assertEqual(row["gross_margin"], detail.data["gross_margin"])

    def test_missing_key_raises(self):
        with self.assertRaises(ValueError):
            ProductModel({"商品ID": ""})
        with self.assertRaises(ValueError):
            OrderModel({"订单ID": ""})


class TestEcommerceDryRun(TestCase):
    def test_full_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "data_ecommerce"
            src.mkdir()
            files = {
                "products": ("dim_商品.csv", [PRODUCT_ROW]),
                "stores": ("dim_门店.csv", [STORE_ROW]),
                "customers": ("dim_客户.csv", [{"客户ID": "C000561", "客户等级": "普通",
                                              "性别": "女", "注册省份": "广东", "注册城市": "深圳市",
                                              "注册日期": "2021-01-01", "是否企业客户": "否"}]),
                "orders": ("fact_订单.csv", [ORDER_ROW]),
                "order_items": ("fact_订单明细.csv", [DETAIL_ROW]),
                "targets": ("fact_月度目标.csv", [{"年月": "2025-02", "门店ID": "S1002",
                                                "销售目标": "10000", "毛利目标": "3000",
                                                "订单量目标": "50"}]),
            }
            name_map = {}
            for key, (name, rows) in files.items():
                path = src / name
                with path.open("w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                    writer.writeheader()
                    writer.writerows(rows)
                name_map[key] = name

            output = root / "output"
            patches = [
                patch.object(conf, "ecommerce_data_path", str(src)),
                patch.object(conf, "ecommerce_file_names", name_map),
                patch.object(conf, "orders_output_csv_root_path", str(output / "orders")),
                patch.object(conf, "orders_detail_output_csv_root_path", str(output / "detail")),
                patch.object(conf, "barcode_output_csv_root_path", str(output / "products")),
                patch.object(conf, "store_output_csv_root_path", str(output / "stores")),
                patch.object(conf, "customer_output_csv_root_path", str(output / "customers")),
                patch.object(conf, "target_output_csv_root_path", str(output / "targets")),
            ]
            for item in patches:
                item.start()
            try:
                stats = run_ecommerce(dry_run=True)
            finally:
                for item in reversed(patches):
                    item.stop()

            self.assertEqual(stats["files_failed"], 0, stats["errors"])
            self.assertEqual(stats["files_processed"], 6)
            self.assertEqual(stats["files_skipped"], 0)
            for name in ("orders", "detail", "products", "stores", "customers", "targets"):
                files_found = list((output / name).glob("*.csv"))
                self.assertEqual(len(files_found), 1, f"{name} 应生成 1 个 CSV")
                self.assertTrue(files_found[0].read_text(encoding="utf-8-sig").strip())
