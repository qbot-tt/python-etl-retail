"""后台服务 log 日志采集：data_log/*.log -> retail.backend_logs + CSV。"""
import os
import traceback

from config import project_config as conf
from model.backend_logs_model import BackendLogsModel, LOG_COLUMNS
from service.base_service import (
    CsvBackup, metadata_util, target_util, new_stats, write_batch,
)
from util.file_util import get_new_by_compare, read_file, read_lines
from util.logging_util import init_logger
from util.mysql_util import (
    ensure_monitor_table, get_processed_file, register_processed_file,
)

logger = init_logger()


def run(dry_run=False, force=False):
    stats = new_stats("backend_logs", dry_run)
    source_dir = conf.backend_logs_data_root_path
    if not os.path.isdir(source_dir):
        logger.warning(f"后台日志目录不存在，跳过日志采集: {source_dir}")
        return stats

    files = read_file(source_dir)
    stats["files_found"] = len(files)
    if not files:
        logger.info("后台日志目录中没有文件，跳过日志采集")
        return stats

    meta = None
    util = None
    try:
        if not dry_run:
            meta = metadata_util()
            ensure_monitor_table(meta, conf.metadata_dbname,
                                 conf.backend_logs_monitor_table_name,
                                 conf.metadata_file_monitor_table_create_cols)
            processed = get_processed_file(meta, conf.metadata_dbname,
                                           conf.backend_logs_monitor_table_name)
            util = target_util()
            util.create_table(conf.target_db, conf.target_logs_table_name,
                              conf.target_logs_table_create_cols)
        else:
            processed = []

        todo = files if force else get_new_by_compare(files, processed)
        stats["files_skipped"] = len(files) - len(todo)
        logger.info(f"日志采集待处理文件 {len(todo)} 个，跳过 {stats['files_skipped']} 个")

        sql = (f"INSERT INTO `{conf.target_logs_table_name}` "
               f"({', '.join(f'`{c}`' for c in LOG_COLUMNS)}) "
               f"VALUES ({', '.join(['%s'] * len(LOG_COLUMNS))})")

        with CsvBackup(conf.logs_output_csv_root_path, "logs", LOG_COLUMNS) as backup:
            for name in todo:
                batch = []
                file_lines = 0
                try:
                    path = os.path.join(source_dir, name)
                    for line in read_lines(path):
                        try:
                            batch.append(BackendLogsModel(line).to_row())
                            file_lines += 1
                        except ValueError as exc:
                            stats["rows_skipped"] += 1
                            logger.warning(f"日志行格式异常，已跳过 [{name}]: {exc}")
                            continue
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
                                                conf.backend_logs_monitor_table_name)
                    stats["files_processed"] += 1
                    logger.info(f"日志文件 {name} 采集完成，有效 {file_lines} 行")
                except Exception as exc:  # noqa: BLE001 - 单文件失败不能中断整批
                    stats["files_failed"] += 1
                    stats["errors"].append(f"{name}: {exc}")
                    logger.error(f"日志文件 {name} 采集失败: {exc}\n{traceback.format_exc()}")

        stats["csv_rows"] = backup.count
    finally:
        if meta:
            meta.close()
        if util:
            util.close()
    return stats
