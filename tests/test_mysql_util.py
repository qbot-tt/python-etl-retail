"""MySQL 工具测试：需要本地 MySQL（密码见 config/project_config.py），不可用时会跳过。"""
import unittest
from unittest import TestCase

from config import project_config as conf
from util.file_util import get_new_by_compare, get_new_by_compare1
from util.logging_util import init_logger
from util.mysql_util import (
    MYSQL_Util, get_processed_file, register_processed_file, retry_call,
)

logger = init_logger()


def mysql_available():
    try:
        util = MYSQL_Util()
        util.close()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"MySQL 不可用，跳过数据库测试: {exc}")
        return False


class TestMysqlUtil(TestCase):
    @classmethod
    def setUpClass(cls):
        if not mysql_available():
            raise unittest.SkipTest("MySQL 不可用")

    def setUp(self):
        self.db_util = MYSQL_Util()

    def tearDown(self):
        self.db_util.close()

    def test_query_and_execute(self):
        util = self.db_util
        util.select_db("retail")
        if not util.check_table_exists("retail", "for_unittest"):
            util.create_table("retail", "for_unittest", "id int primary key, name varchar(255)")
        self.addCleanup(self._drop_table, "retail", "for_unittest")
        util.execute_with_commit("TRUNCATE TABLE `for_unittest`")
        util.execute_with_commit("INSERT INTO `for_unittest` VALUES (1,'lala'),(2,'小花')")
        result = util.query("SELECT * FROM `for_unittest` ORDER BY id")
        self.assertEqual(result, ((1, "lala"), (2, "小花")))

    def test_executemany_with_commit(self):
        util = self.db_util
        util.select_db("retail")
        if not util.check_table_exists("retail", "for_unittest"):
            util.create_table("retail", "for_unittest", "id int primary key, name varchar(255)")
        self.addCleanup(self._drop_table, "retail", "for_unittest")
        util.execute_with_commit("TRUNCATE TABLE `for_unittest`")
        util.executemany_with_commit(
            "INSERT INTO `for_unittest` VALUES (%s, %s)",
            [(1, "a"), (2, "b")],
        )
        self.assertEqual(util.query("SELECT COUNT(*) FROM `for_unittest`"), ((2,),))

    def test_get_processed_file(self):
        util = self.db_util
        table = "test_file_mirror"
        if not util.check_table_exists("metadata", table):
            util.create_table("metadata", table, conf.metadata_file_monitor_table_create_cols)
        self.addCleanup(self._drop_table, "metadata", table)
        util.execute_with_commit(f"TRUNCATE TABLE `{table}`")
        self.assertEqual(get_processed_file(util, "metadata", table), [])

        register_processed_file(util, "x00", 1024, "metadata", table)
        self.assertEqual(get_processed_file(util, "metadata", table), ["x00"])
        register_processed_file(util, "x00", 2048, "metadata", table)  # 幂等
        self.assertEqual(get_processed_file(util, "metadata", table), ["x00"])
        self.assertEqual(util.query(f"SELECT process_lines FROM `{table}`"), ((2048,),))

    def test_retry_call(self):
        calls = []

        def flaky():
            calls.append(1)
            if len(calls) < 2:
                raise RuntimeError("临时故障")
            return "ok"

        self.assertEqual(retry_call(flaky, retry_times=3, interval=0), "ok")
        self.assertEqual(len(calls), 2)

    def test_get_new_by_compare(self):
        a_list = ["e:1.txt", "e:2.txt", "e:3.txt"]
        b_list = ["e:1.txt"]
        self.assertEqual(get_new_by_compare(a_list, b_list), ["e:2.txt", "e:3.txt"])
        self.assertEqual(get_new_by_compare1(a_list, b_list), ["e:2.txt", "e:3.txt"])

    def _drop_table(self, db_name, table_name):
        util = MYSQL_Util()
        try:
            util.execute_with_commit(f"DROP TABLE IF EXISTS `{table_name}`")
        finally:
            util.close()
