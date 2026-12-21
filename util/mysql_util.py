"""MySQL 访问封装：连接重试、参数化查询、批量写入、元数据登记。"""
import time

import pymysql

from config import project_config as conf
from util.logging_util import init_logger

logger = init_logger()


def retry_call(func, *args, retry_times=None, interval=None, **kwargs):
    """通用重试包装：失败写 WARNING，最终失败向上抛出，绝不静默吞掉。"""
    retry_times = retry_times or conf.db_retry_times
    interval = conf.db_retry_interval if interval is None else interval
    last_error = None
    for attempt in range(1, retry_times + 1):
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 任何数据库异常都值得重试
            last_error = exc
            logger.warning(f"数据库操作失败（第 {attempt}/{retry_times} 次）: {exc}")
            if attempt < retry_times:
                time.sleep(interval)
    raise last_error


class MYSQL_Util:
    def __init__(self,
                 host=conf.metadata_host,
                 user=conf.metadata_user,
                 port=conf.metadata_port,
                 password=conf.metadata_password,
                 charset=conf.mysql_charset,
                 database=conf.metadata_database):
        self.conn = None
        self._connect(host, user, port, password, charset, database)

    def _connect(self, host, user, port, password, charset, database):
        def connect_once():
            return pymysql.connect(
                host=host,
                user=user,
                port=port,
                password=password,
                charset=charset,
                database=database,
                autocommit=False,
            )

        self.conn = retry_call(connect_once)
        logger.info(f"构建完成到 {host}:{port} 的数据库 {database} 连接...")

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def query(self, sql, args=None):
        cursor = self.conn.cursor()
        try:
            cursor.execute(sql, args)
            result = cursor.fetchall()
            logger.debug(f"执行了1条查询语句：{sql}，查询结果有{len(result)}条")
            return result
        finally:
            cursor.close()

    def select_db(self, db_name):
        self.conn.select_db(db_name)
        logger.info(f"切换到数据库 {db_name}...")

    def execute_with_commit(self, sql, args=None):
        cursor = self.conn.cursor()
        try:
            affected = cursor.execute(sql, args)
            self.conn.commit()
            logger.debug(f"执行了1条SQL：{sql}，影响 {affected} 行")
            return affected
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def execute_without_autocommit(self, sql, args=None):
        cursor = self.conn.cursor()
        try:
            affected = cursor.execute(sql, args)
            logger.debug(f"执行了1条SQL（未提交）：{sql}，影响 {affected} 行")
            return affected
        finally:
            cursor.close()

    def executemany_with_commit(self, sql, rows):
        """批量写入，rows 为元组列表；失败时整体回滚。"""
        if not rows:
            return 0
        cursor = self.conn.cursor()
        try:
            affected = cursor.executemany(sql, rows)
            self.conn.commit()
            logger.debug(f"批量写入 {len(rows)} 行到数据库，影响 {affected} 行")
            return affected
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cursor.close()

    def check_table_exists(self, db_name, table_name):
        self.conn.select_db(db_name)
        result = self.query("SHOW TABLES LIKE %s", (table_name,))
        return len(result) > 0

    def create_table(self, db_name, table_name, create_cols):
        if not self.check_table_exists(db_name, table_name):
            sql = f"CREATE TABLE IF NOT EXISTS `{table_name}` ({create_cols}) DEFAULT CHARSET=utf8mb4"
            self.conn.select_db(db_name)
            self.execute_with_commit(sql)
            logger.info(f"在数据库 {db_name} 中创建表 {table_name} 成功")
        else:
            logger.info(f"数据库 {db_name} 中已存在表 {table_name}，跳过建表")


def get_processed_file(db_util,
                       db_name=conf.metadata_dbname,
                       table_name=conf.metadata_file_monitor_table_name,
                       create_cols=conf.metadata_file_monitor_table_create_cols):
    """查询元数据表中已处理过的文件名列表，表不存在时自动创建。"""
    if not db_util.check_table_exists(db_name, table_name):
        db_util.create_table(db_name, table_name, create_cols)
    else:
        logger.debug(f"{table_name} 已存在，跳过建表")

    results = db_util.query(f"SELECT file_name FROM `{table_name}`;")
    return [row[0] for row in results]


def ensure_monitor_table(db_util, db_name, table_name, create_cols):
    """确保某个数据源的增量监控表存在。"""
    if not db_util.check_table_exists(db_name, table_name):
        db_util.create_table(db_name, table_name, create_cols)


def register_processed_file(db_util, file_name, process_lines, db_name, table_name):
    """登记已处理文件；重复登记按文件名更新，保证幂等。"""
    sql = f"""
        INSERT INTO `{table_name}` (file_name, process_lines, process_time)
        VALUES (%s, %s, CURRENT_TIMESTAMP)
        ON DUPLICATE KEY UPDATE process_lines = VALUES(process_lines),
                                process_time = CURRENT_TIMESTAMP
    """
    return retry_call(db_util.execute_with_commit, sql, (file_name, process_lines))
