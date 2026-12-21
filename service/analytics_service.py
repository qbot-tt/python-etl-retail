"""业务分析服务：从 DWD 层数据计算 ADS 应用层指标。

分析在 MySQL 侧用 SQL 聚合完成，避免把 13 万行数据拉到 Python 内存；
结果写入 retail.ads_* 表，并导出 CSV 供报告引用。
每次运行先清空 ADS 表再全量重算，保证结果可复现。
"""
import csv
import traceback
from pathlib import Path

from config import project_config as conf
from service.base_service import CsvBackup, target_util, new_stats
from util.file_util import ensure_dir
from util.logging_util import init_logger
from util.mysql_util import retry_call

logger = init_logger()

# 每项分析：表名、建表列、聚合 SQL、CSV 文件名、CSV 表头
ANALYSES = [
    (
        conf.ads_daily_sales_table, conf.ads_daily_sales_cols,
        """
        SELECT DATE(date_ts) AS stat_date,
               COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(SUM(pay_total) / COUNT(*), 2) AS avg_order_amount,
               SUM(product_count) AS product_count,
               COUNT(DISTINCT store_id) AS store_count,
               ROUND(SUM(discount), 2) AS discount_amount
        FROM orders GROUP BY DATE(date_ts) ORDER BY stat_date
        """,
        "ads_daily_sales",
        ("stat_date", "order_count", "pay_amount", "avg_order_amount",
         "product_count", "store_count", "discount_amount"),
    ),
    (
        conf.ads_store_sales_table, conf.ads_store_sales_cols,
        """
        SELECT store_id, MAX(store_name) AS store_name,
               MAX(store_province) AS store_province, MAX(store_city) AS store_city,
               COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(SUM(pay_total) / COUNT(*), 2) AS avg_order_amount,
               SUM(product_count) AS product_count
        FROM orders GROUP BY store_id ORDER BY pay_amount DESC
        """,
        "ads_store_sales",
        ("store_id", "store_name", "store_province", "store_city",
         "order_count", "pay_amount", "avg_order_amount", "product_count"),
    ),
    (
        conf.ads_hourly_sales_table, conf.ads_hourly_sales_cols,
        """
        SELECT HOUR(date_ts) AS stat_hour,
               COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(SUM(pay_total) / COUNT(*), 2) AS avg_order_amount
        FROM orders GROUP BY HOUR(date_ts) ORDER BY stat_hour
        """,
        "ads_hourly_sales",
        ("stat_hour", "order_count", "pay_amount", "avg_order_amount"),
    ),
    (
        conf.ads_product_sales_table, conf.ads_product_sales_cols,
        """
        SELECT d.barcode,
               MAX(d.name) AS product_name,
               SUM(d.count) AS sale_qty,
               COUNT(DISTINCT d.order_id) AS order_count,
               ROUND(SUM(d.sale_amount), 2) AS sale_amount,
               ROUND(SUM(d.gross_margin), 2) AS gross_margin,
               ROUND(AVG(d.price_per), 2) AS avg_price
        FROM orders_detail d
        GROUP BY d.barcode ORDER BY sale_qty DESC
        """,
        "ads_product_sales",
        ("barcode", "product_name", "sale_qty", "order_count",
         "sale_amount", "gross_margin", "avg_price"),
    ),
    (
        conf.ads_payment_sales_table, conf.ads_payment_sales_cols,
        """
        SELECT pay_type, COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(SUM(pay_total) / COUNT(*), 2) AS avg_order_amount,
               ROUND(SUM(pay_total) / (SELECT SUM(pay_total) FROM orders), 4) AS amount_ratio
        FROM orders GROUP BY pay_type ORDER BY pay_amount DESC
        """,
        "ads_payment_sales",
        ("pay_type", "order_count", "pay_amount", "avg_order_amount", "amount_ratio"),
    ),
    (
        conf.ads_region_sales_table, conf.ads_region_sales_cols,
        """
        SELECT store_province AS province, store_city AS city,
               COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               COUNT(DISTINCT store_id) AS store_count
        FROM orders GROUP BY store_province, store_city ORDER BY pay_amount DESC
        """,
        "ads_region_sales",
        ("province", "city", "order_count", "pay_amount", "store_count"),
    ),
    (
        conf.ads_channel_sales_table, conf.ads_channel_sales_cols,
        """
        SELECT sales_channel, COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(SUM(pay_total) / COUNT(*), 2) AS avg_order_amount,
               ROUND(SUM(pay_total) / (SELECT SUM(pay_total) FROM orders), 4) AS amount_ratio
        FROM orders GROUP BY sales_channel ORDER BY pay_amount DESC
        """,
        "ads_channel_sales",
        ("sales_channel", "order_count", "pay_amount", "avg_order_amount", "amount_ratio"),
    ),
    (
        conf.ads_customer_value_table, conf.ads_customer_value_cols,
        """
        SELECT c.customer_level AS customer_level,
               COUNT(*) AS customer_count,
               SUM(a.order_count) AS order_count,
               ROUND(SUM(a.pay_amount), 2) AS pay_amount,
               ROUND(SUM(a.pay_amount) / SUM(a.order_count), 2) AS avg_order_amount
        FROM dim_customer c
        JOIN (SELECT customer_id, COUNT(*) AS order_count, SUM(pay_total) AS pay_amount
              FROM orders GROUP BY customer_id) a ON c.customer_id = a.customer_id
        GROUP BY c.customer_level ORDER BY pay_amount DESC
        """,
        "ads_customer_value",
        ("customer_level", "customer_count", "order_count", "pay_amount", "avg_order_amount"),
    ),
    (
        conf.ads_order_status_table, conf.ads_order_status_cols,
        """
        SELECT order_status, COUNT(*) AS order_count,
               ROUND(SUM(pay_total), 2) AS pay_amount,
               ROUND(COUNT(*) / (SELECT COUNT(*) FROM orders), 4) AS order_ratio
        FROM orders GROUP BY order_status ORDER BY order_count DESC
        """,
        "ads_order_status",
        ("order_status", "order_count", "pay_amount", "order_ratio"),
    ),
]


def _summary_select_sql():
    """核心 KPI 一条 SELECT 算出，避免多次扫描大表。"""
    return """
    SELECT
        COUNT(*), ROUND(SUM(pay_total), 2), ROUND(SUM(pay_total)/COUNT(*), 2),
        COUNT(DISTINCT store_id), (SELECT COUNT(DISTINCT barcode) FROM orders_detail),
        SUM(product_count), ROUND(SUM(product_count)/COUNT(*), 2),
        ROUND(SUM(CASE WHEN pay_type='货到付款' THEN pay_total ELSE 0 END), 2),
        ROUND(SUM(CASE WHEN pay_type='微信支付' THEN pay_total ELSE 0 END), 2),
        ROUND(SUM(CASE WHEN pay_type='支付宝' THEN pay_total ELSE 0 END), 2),
        (SELECT ROUND(SUM(gross_margin), 2) FROM orders_detail),
        (SELECT HOUR(date_ts) FROM orders GROUP BY HOUR(date_ts) ORDER BY COUNT(*) DESC LIMIT 1),
        (SELECT t.store_name FROM (SELECT store_id, MAX(store_name) AS store_name,
             SUM(pay_total) AS total FROM orders GROUP BY store_id) t
         ORDER BY t.total DESC LIMIT 1),
        (SELECT COUNT(DISTINCT customer_id) FROM orders),
        ROUND(SUM(refund_amount), 2),
        (SELECT t.sales_channel FROM (SELECT sales_channel, SUM(pay_total) AS total
             FROM orders GROUP BY sales_channel) t ORDER BY t.total DESC LIMIT 1)
    FROM orders
    """


_SUMMARY_COLUMNS = (
    "total_orders", "total_amount", "avg_order_amount", "store_count",
    "product_kinds", "total_items", "avg_basket", "cash_amount",
    "wechat_amount", "alipay_amount", "total_gross_margin",
    "peek_hour", "top_store_name", "customer_count", "refund_amount",
    "top_channel",
)


def run(dry_run=False, force=False):
    """执行全量分析。dry_run 时只计算并输出 CSV，不写 ADS 表。"""
    stats = new_stats("analytics", dry_run)
    util = None
    try:
        if not dry_run:
            util = target_util()
            # 建表 + 清空，保证每次全量重算结果一致
            tables = [item[0] for item in ANALYSES] + [conf.ads_business_summary_table]
            cols = [item[1] for item in ANALYSES] + [conf.ads_business_summary_cols]
            for table, create_cols in zip(tables, cols):
                util.create_table(conf.target_db, table, create_cols)
                util.execute_with_commit(f"TRUNCATE TABLE `{table}`")
                logger.info(f"ADS 表 {table} 已清空准备重算")

        ensure_dir(conf.ads_output_csv_root_path)
        for table, _, sql, prefix, columns in ANALYSES:
            rows = util.query(sql) if util else _dry_run_query(sql)
            if util and rows:
                placeholders = ", ".join(["%s"] * len(columns))
                insert_sql = (f"INSERT INTO `{table}` ({', '.join(f'`{c}`' for c in columns)}) "
                              f"VALUES ({placeholders})")
                retry_call(util.executemany_with_commit, insert_sql, rows)
            _write_csv(prefix, columns, rows)
            stats["rows_written"] += len(rows)
            logger.info(f"分析 {table} 完成，共 {len(rows)} 行")

        # 核心 KPI
        select_sql = _summary_select_sql()
        if util:
            insert_sql = (f"INSERT INTO `{conf.ads_business_summary_table}` "
                          f"({', '.join(_SUMMARY_COLUMNS)}) {select_sql}")
            retry_call(util.execute_with_commit, insert_sql)
            rows = util.query(f"SELECT {', '.join(_SUMMARY_COLUMNS)} "
                              f"FROM `{conf.ads_business_summary_table}`")
        else:
            rows = _dry_run_query(select_sql)
        if rows:
            _write_csv("ads_business_summary", _SUMMARY_COLUMNS, rows)
            stats["rows_written"] += len(rows)
            logger.info("核心 KPI 汇总完成")

        stats["files_processed"] = len(ANALYSES) + 1
    except Exception as exc:  # noqa: BLE001
        stats["files_failed"] = 1
        stats["errors"].append(str(exc))
        logger.error(f"业务分析失败: {exc}\n{traceback.format_exc()}")
    finally:
        if util:
            util.close()
    return stats


def _dry_run_query(sql):
    """离线演练模式：临时连接目标库只做只读查询，不写任何表。"""
    util = target_util()
    try:
        return util.query(sql)
    finally:
        util.close()


def _write_csv(prefix, columns, rows):
    path = Path(conf.ads_output_csv_root_path) / f"{prefix}.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)
