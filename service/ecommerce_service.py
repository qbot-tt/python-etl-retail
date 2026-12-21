"""公开电商数据集采集：data_ecommerce/*.csv -> retail 数仓 + CSV 备份。

六个文件（订单/明细/商品/门店/客户/月度目标）通过 ecommerce_monitor 表
做文件级增量；维度表先加载进内存，供事实表关联补全名称与地区。
"""
import csv
import os
import traceback

from config import project_config as conf
from model.ecommerce_model import (
    ECOM_ORDER_COLUMNS, ECOM_DETAIL_COLUMNS, ECOM_PRODUCT_COLUMNS,
    ECOM_STORE_COLUMNS, OrderModel, OrderDetailModel, ProductModel, StoreModel,
)
from service.base_service import (
    CsvBackup, metadata_util, target_util, new_stats, write_batch, upsert_sql,
)
from util.file_util import get_new_by_compare
from util.logging_util import init_logger
from util.mysql_util import (
    ensure_monitor_table, get_processed_file, register_processed_file,
)

logger = init_logger()

DIMENSIONS = ("products", "stores", "customers")
FACTS = ("orders", "order_items", "targets")

# 客户/目标表目标列
CUSTOMER_COLUMNS = ("customer_id", "customer_level", "gender", "province", "city",
                    "register_date", "is_enterprise", "order_count", "pay_amount")
TARGET_COLUMNS = ("stat_month", "store_id", "sales_target", "margin_target", "order_target")


def _read_csv(path):
    """读取 CSV 为 dict 列表，兼容 UTF-8 BOM。"""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _load_dimensions(source_dir):
    """加载商品/门店维表到内存字典，供事实表关联。"""
    products, stores = {}, {}
    product_path = os.path.join(source_dir, conf.ecommerce_file_names["products"])
    store_path = os.path.join(source_dir, conf.ecommerce_file_names["stores"])
    for row in _read_csv(product_path):
        try:
            model = ProductModel(row)
            products[model.code] = model.data
        except ValueError:
            continue
    for row in _read_csv(store_path):
        try:
            model = StoreModel(row)
            stores[model.store_id] = model.data
        except ValueError:
            continue
    logger.info(f"维度加载完成: 商品 {len(products)} 个, 门店 {len(stores)} 个")
    return products, stores


def _count_details(source_dir):
    """统计每个订单的明细种类数（用于 product_count）。"""
    detail_path = os.path.join(source_dir, conf.ecommerce_file_names["order_items"])
    counts = {}
    for row in _read_csv(detail_path):
        oid = (row.get("订单ID") or "").strip()
        if oid:
            counts[oid] = counts.get(oid, 0) + 1
    return counts


def _create_tables(util):
    ddl = [
        (conf.target_orders_table_name, conf.target_orders_table_create_cols),
        (conf.target_orders_detail_table_name, conf.target_orders_detail_table_create_cols),
        (conf.target_barcode_table_name, conf.target_barcode_table_create_cols),
        (conf.target_store_table_name, conf.target_store_table_create_cols),
        (conf.target_customer_table_name, conf.target_customer_table_create_cols),
        (conf.target_target_table_name, conf.target_target_table_create_cols),
    ]
    for table, cols in ddl:
        util.create_table(conf.target_db, table, cols)


def run(dry_run=False, force=False):
    stats = new_stats("ecommerce", dry_run)
    source_dir = conf.ecommerce_data_path
    if not os.path.isdir(source_dir):
        logger.warning(f"电商数据集目录不存在，跳过采集: {source_dir}")
        return stats

    names = conf.ecommerce_file_names
    files = [names[k] for k in ("products", "stores", "customers", "orders", "order_items", "targets")]
    files = [f for f in files if os.path.isfile(os.path.join(source_dir, f))]
    stats["files_found"] = len(files)
    if not files:
        logger.info("电商数据集目录中没有数据文件，跳过采集")
        return stats

    meta = None
    util = None
    try:
        if not dry_run:
            meta = metadata_util()
            ensure_monitor_table(meta, conf.metadata_dbname,
                                 conf.ecommerce_monitor_table_name,
                                 conf.metadata_file_monitor_table_create_cols)
            processed = get_processed_file(meta, conf.metadata_dbname,
                                           conf.ecommerce_monitor_table_name)
            util = target_util()
            _create_tables(util)
        else:
            processed = []

        todo = files if force else get_new_by_compare(files, processed)
        stats["files_skipped"] = len(files) - len(todo)
        logger.info(f"电商数据集待处理文件 {len(todo)} 个，跳过 {stats['files_skipped']} 个")
        if not todo:
            return stats

        products, stores = _load_dimensions(source_dir)
        need_details = any(f in todo for f in (names["orders"], names["order_items"]))
        detail_counts = _count_details(source_dir) if need_details else {}

        sqls = {
            "orders": upsert_sql(conf.target_orders_table_name, ECOM_ORDER_COLUMNS, ("order_id",)),
            "order_items": upsert_sql(conf.target_orders_detail_table_name,
                                      ECOM_DETAIL_COLUMNS, ("detail_id",)),
            "products": upsert_sql(conf.target_barcode_table_name, ECOM_PRODUCT_COLUMNS, ("code",)),
            "stores": upsert_sql(conf.target_store_table_name, ECOM_STORE_COLUMNS, ("store_id",)),
            "customers": upsert_sql(conf.target_customer_table_name, CUSTOMER_COLUMNS, ("customer_id",)),
            "targets": upsert_sql(conf.target_target_table_name, TARGET_COLUMNS, ("stat_month", "store_id")),
        }
        backups = {
            "orders": CsvBackup(conf.orders_output_csv_root_path, "orders", ECOM_ORDER_COLUMNS),
            "order_items": CsvBackup(conf.orders_detail_output_csv_root_path, "orders-detail", ECOM_DETAIL_COLUMNS),
            "products": CsvBackup(conf.barcode_output_csv_root_path, "products", ECOM_PRODUCT_COLUMNS),
            "stores": CsvBackup(conf.store_output_csv_root_path, "dim_store", ECOM_STORE_COLUMNS),
            "customers": CsvBackup(conf.customer_output_csv_root_path, "dim_customer", CUSTOMER_COLUMNS),
            "targets": CsvBackup(conf.target_output_csv_root_path, "fact_monthly_target", TARGET_COLUMNS),
        }

        file_to_key = {v: k for k, v in names.items()}
        try:
            for name in todo:
                key = file_to_key.get(name)
                if not key:
                    continue
                path = os.path.join(source_dir, name)
                batch, file_lines = [], 0
                try:
                    for row in _read_csv(path):
                        try:
                            if key == "orders":
                                model = OrderModel(row, stores, detail_counts.get(
                                    (row.get("订单ID") or "").strip(), 0))
                                batch.append(model.to_row())
                            elif key == "order_items":
                                batch.append(OrderDetailModel(row, products).to_row())
                            elif key == "products":
                                batch.append(ProductModel(row).to_row())
                            elif key == "stores":
                                batch.append(StoreModel(row).to_row())
                            elif key == "customers":
                                batch.append((
                                    (row.get("客户ID") or "").strip(),
                                    (row.get("客户等级") or "").strip(),
                                    (row.get("性别") or "").strip(),
                                    (row.get("注册省份") or "").strip(),
                                    (row.get("注册城市") or "").strip(),
                                    (row.get("注册日期") or "").strip() or None,
                                    (row.get("是否企业客户") or "").strip(),
                                    0, 0,
                                ))
                            elif key == "targets":
                                batch.append((
                                    (row.get("年月") or "").strip(),
                                    (row.get("门店ID") or "").strip(),
                                    float(row.get("销售目标") or 0),
                                    float(row.get("毛利目标") or 0),
                                    int(float(row.get("订单量目标") or 0)),
                                ))
                            file_lines += 1
                        except (ValueError, TypeError) as exc:
                            stats["rows_skipped"] += 1
                            logger.warning(f"数据行解析异常，已跳过 [{name}]: {exc}")
                            continue

                        if len(batch) >= conf.batch_size:
                            write_batch(util, sqls[key], batch, dry_run, backups[key])
                            stats["rows_written"] += len(batch)
                            batch = []
                    if batch:
                        write_batch(util, sqls[key], batch, dry_run, backups[key])
                        stats["rows_written"] += len(batch)

                    if not dry_run:
                        register_processed_file(meta, name, file_lines,
                                                conf.metadata_dbname,
                                                conf.ecommerce_monitor_table_name)
                    stats["files_processed"] += 1
                    if key == "order_items":
                        stats["detail_rows"] = file_lines
                    logger.info(f"电商文件 {name} 采集完成，有效 {file_lines} 行")
                except Exception as exc:  # noqa: BLE001
                    stats["files_failed"] += 1
                    stats["errors"].append(f"{name}: {exc}")
                    logger.error(f"电商文件 {name} 采集失败: {exc}\n{traceback.format_exc()}")
        finally:
            for backup in backups.values():
                backup.close()
            stats["csv_rows"] = sum(b.count for b in backups.values())
    finally:
        if meta:
            meta.close()
        if util:
            util.close()
    return stats
