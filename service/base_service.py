"""服务层公共能力：CSV 备份、UPSERT SQL 生成、结果统计。"""
import csv
import time
from pathlib import Path

from config import project_config as conf
from util.file_util import ensure_dir
from util.logging_util import init_logger
from util.mysql_util import MYSQL_Util, retry_call

logger = init_logger()


class CsvBackup:
    """每个运行批次一个 CSV 文件，utf-8-sig 方便 Excel 直接打开。

    延迟创建：只有真正写入数据行时才建文件，避免增量全跳过时
    生成只有表头的空文件覆盖已有备份；文件名精确到秒防止同分钟覆盖。
    """

    def __init__(self, directory, prefix, columns):
        ensure_dir(directory)
        self.path = Path(directory) / f"{prefix}-{time.strftime('%Y-%m-%d-%H_%M_%S')}.csv"
        self._columns = columns
        self._file = None
        self._writer = None
        self.count = 0

    def _open(self):
        if self._file is None:
            self._file = open(self.path, "w", encoding="utf-8-sig", newline="")
            self._writer = csv.writer(self._file)
            self._writer.writerow(self._columns)

    def write_rows(self, rows):
        if not rows:
            return
        self._open()
        self._writer.writerows(rows)
        self.count += len(rows)

    def close(self):
        if self._file:
            self._file.close()
            self._file = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def target_util():
    return MYSQL_Util(
        host=conf.target_host, user=conf.target_user, port=conf.target_port,
        password=conf.target_password, charset=conf.mysql_charset, database=conf.target_db,
    )


def metadata_util():
    return MYSQL_Util()


def upsert_sql(table, columns, key_columns):
    """生成 MySQL UPSERT 语句，重复键时更新非主键字段。"""
    columns = tuple(columns)
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(f"`{c}` = VALUES(`{c}`)" for c in columns if c not in key_columns)
    if updates:
        return (f"INSERT INTO `{table}` ({', '.join(f'`{c}`' for c in columns)}) "
                f"VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {updates}")
    return (f"INSERT IGNORE INTO `{table}` "
            f"({', '.join(f'`{c}`' for c in columns)}) VALUES ({placeholders})")


def write_batch(util, sql, rows, dry_run, csv_backup=None):
    """一批数据：先写 CSV 备份，再根据模式写 MySQL。"""
    if csv_backup:
        csv_backup.write_rows(rows)
    if not dry_run and rows:
        retry_call(util.executemany_with_commit, sql, rows)


def new_stats(source, dry_run):
    return {
        "source": source,
        "mode": "dry-run" if dry_run else "mysql",
        "files_found": 0,
        "files_processed": 0,
        "files_skipped": 0,
        "files_failed": 0,
        "rows_written": 0,
        "rows_skipped": 0,
        "csv_rows": 0,
        "errors": [],
    }
