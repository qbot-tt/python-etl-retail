import os
import shutil
import tempfile
from unittest import TestCase

from util.file_util import read_file


class TestFileUtil(TestCase):
    def setUp(self):
        # 测试目录在运行时自建，不依赖仓库外的 test_dir/，保证克隆后即可运行
        self.root = tempfile.mkdtemp(prefix="etl_file_util_")
        self.test_dir = os.path.join(self.root, "test_dir")
        sub = os.path.join(self.test_dir, "sub")
        os.makedirs(sub)
        for name in ("3", "4"):
            with open(os.path.join(self.test_dir, name), "w", encoding="utf-8") as f:
                f.write(name)
        for name in ("1", "2", "5"):
            with open(os.path.join(sub, name), "w", encoding="utf-8") as f:
                f.write(name)

    def test_read_file(self):
        result1 = read_file(self.test_dir, recursive=False)
        result2 = read_file(self.test_dir, recursive=True)
        result1.sort()
        result2.sort()
        self.assertEqual(result1, ['3', '4'])
        self.assertEqual(result2, ['1', '2', '3', '4', '5'])

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
