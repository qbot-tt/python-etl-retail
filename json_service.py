"""聚合订单 JSON 采集：data_json/* -> retail.orders + retail.orders_detail + CSV。"""
import json
import os
import traceback

from config import project_config as conf
from model.order_model import OrderModel, ORDER_COLUMNS, ORDER_DETAIL_COLUMNS
from service.base_service import (
    CsvBackup, metadata_util, target_util, new_stats, write_batch, upsert_sql,
)
from util.file_util import get_new_by_compare, read_file, read_lines
from util.logging_util import init_logger
from util.mysql_util import (
    ensure_monitor_table, get_processed_file, register_processed_file,
)

logger = init_logger()


def run(dry_run=False, force=False):
    stats = new_stats("orders_json", dry_run)
    stats["detail_rows"] = 0
    source_dir = conf.json_data_path
    if not os.path.isdir(source_dir):
        logger.warning(f"订单 JSON 目录不存在，跳过订单采集: {source_dir}")
        return stats

    files = read_file(source_dir)
    stats["files_found"] = len(files)
    if not files:
        logger.info("订单 JSON 目录中没有文件，跳过订单采集")
        return stats

    meta = None
    util = None
    try:
        if not dry_run:
            meta = metadata_util()
            ensure_monitor_table(meta, conf.metadata_dbname,
                                 conf.metadata_file_monitor_table_name,
                                 conf.metadata_file_monitor_table_create_cols)
            processed = get_processed_file(meta, conf.metadata_dbname,
                                           conf.metadata_file_monitor_table_name)
            util = target_util()
            util.create_table(conf.target_db, conf.target_orders_table_name,
                              conf.target_orders_table_create_cols)
            util.create_table(conf.target_db, conf.target_orders_detail_table_name,
                              conf.target_orders_detail_table_create_cols)
        else:
            processed = []

        todo = files if force else get_new_by_compare(files, processed)
        stats["files_skipped"] = len(files) - len(todo)
        logger.info(f"订单 JSON 待处理文件 {len(todo)} 个，跳过 {stats['files_skipped']} 个")

        order_sql = upsert_sql(conf.target_orders_table_name, ORDER_COLUMNS, ("order_id",))
        detail_sql = upsert_sql(conf.target_orders_detail_table_name,
                                ORDER_DETAIL_COLUMNS, ("order_id", "barcode"))

        with CsvBackup(conf.orders_output_csv_root_path, "orders", ORDER_COLUMNS) as orders_backup, \
                CsvBackup(conf.orders_detail_output_csv_root_path, "orders-detail",
                          ORDER_DETAIL_COLUMNS) as detail_backup:
            for name in todo:
                order_batch, detail_batch = [], []
                file_lines = 0
                try:
                    path = os.path.join(source_dir, name)
                    for line in read_lines(path):
                        try:
                            model = OrderModel(line)
                        except (ValueError, json.JSONDecodeError) as exc:
                            stats["rows_skipped"] += 1
                            logger.warning(f"订单行解析异常，已跳过 [{name}]: {exc}")
                            continue
                        order_batch.append(model.order_row())
                        detail_batch.extend(model.detail_rows())
                        file_lines += 1

                        if len(order_batch) >= conf.batch_size:
                            write_batch(util, order_sql, order_batch, dry_run, orders_backup)
                            write_batch(util, detail_sql, detail_batch, dry_run, detail_backup)
                            stats["rows_written"] += len(order_batch)
                            stats["detail_rows"] += len(detail_batch)
                            order_batch, detail_batch = [], []
                    if order_batch:
                        write_batch(util, order_sql, order_batch, dry_run, orders_backup)
                        write_batch(util, detail_sql, detail_batch, dry_run, detail_backup)
                        stats["rows_written"] += len(order_batch)
                        stats["detail_rows"] += len(detail_batch)

                    if not dry_run:
                        register_processed_file(meta, name, file_lines,
                                                conf.metadata_dbname,
                                                conf.metadata_file_monitor_table_name)
                    stats["files_processed"] += 1
                    logger.info(f"订单文件 {name} 采集完成，有效 {file_lines} 条订单")
                except Exception as exc:  # noqa: BLE001
                    stats["files_failed"] += 1
                    stats["errors"].append(f"{name}: {exc}")
                    logger.error(f"订单文件 {name} 采集失败: {exc}\n{traceback.format_exc()}")

        stats["csv_rows"] = orders_backup.count + detail_backup.count
    finally:
        if meta:
            meta.close()
        if util:
            util.close()
    return stats

