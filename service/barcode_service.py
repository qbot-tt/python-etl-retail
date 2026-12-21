"""后台数据库采集：data_sql/*条码库.sql -> retail.sys_barcode + CSV。"""
import os
import traceback

from config import project_config as conf
from model.barcode_model import BarcodeModel, BARCODE_COLUMNS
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
    stats = new_stats("barcode_sql", dry_run)
    source_dir = conf.barcode_sql_data_path
    if not os.path.isdir(source_dir):
        logger.warning(f"条码库 SQL 目录不存在，跳过条码采集: {source_dir}")
        return stats

    files = [name for name in read_file(source_dir) if name.lower().endswith(".sql")]
    stats["files_found"] = len(files)
    if not files:
        logger.info("条码库 SQL 目录中没有 .sql 文件，跳过条码采集")
        return stats

    meta = None
    util = None
    try:
        if not dry_run:
            meta = metadata_util()
            ensure_monitor_table(meta, conf.metadata_dbname,
                                 conf.barcode_monitor_table_name,
                                 conf.metadata_file_monitor_table_create_cols)
            processed = get_processed_file(meta, conf.metadata_dbname,
                                           conf.barcode_monitor_table_name)
            util = target_util()
            util.create_table(conf.target_db, conf.target_barcode_table_name,
                              conf.target_barcode_table_create_cols)
        else:
            processed = []

        todo = files if force else get_new_by_compare(files, processed)
        stats["files_skipped"] = len(files) - len(todo)
        logger.info(f"条码库待处理文件 {len(todo)} 个，跳过 {stats['files_skipped']} 个")

        sql = upsert_sql(conf.target_barcode_table_name, BARCODE_COLUMNS, ("code",))

        with CsvBackup(conf.barcode_output_csv_root_path, "barcode", BARCODE_COLUMNS) as backup:
            for name in todo:
                batch = []
                file_lines = 0
                try:
                    path = os.path.join(source_dir, name)
                    for line in read_lines(path, errors="replace"):
                        try:
                            models = BarcodeModel.parse_sql_line(line)
                        except ValueError as exc:
                            stats["rows_skipped"] += 1
                            logger.warning(f"条码行解析异常，已跳过 [{name}]: {exc}")
                            continue
                        for model in models:
                            batch.append(model.to_row())
                            file_lines += 1
                            if len(batch) >= conf.batch_size:
                                write_batch(util, sql, batch, dry_run, backup)
                                stats["rows_written"] += len(batch)
                                batch = []
                    if batch:
                        write_batch(util, sql, batch, dry_run, backup)
                        stats["rows_written"] += len(batch)

                    if not dry_run:
                        register_processed_file(meta, name, file_lines,
                                                conf.metadata_dbname,
                                                conf.barcode_monitor_table_name)
                    stats["files_processed"] += 1
                    logger.info(f"条码库文件 {name} 采集完成，有效 {file_lines} 行")
                except Exception as exc:  # noqa: BLE001
                    stats["files_failed"] += 1
                    stats["errors"].append(f"{name}: {exc}")
                    logger.error(f"条码库文件 {name} 采集失败: {exc}\n{traceback.format_exc()}")

        stats["csv_rows"] = backup.count
    finally:
        if meta:
            meta.close()
        if util:
            util.close()
    return stats
