from unittest import TestCase
from util.file_util import read_file
import os

class TestFileUtil(TestCase):
    def setUp(self):
        self.test_dir = os.getcwd()

    def test_read_file(self):
        result1 = read_file(self.test_dir + "/test_dir",recursive=False)
        result2 = read_file(self.test_dir + "/test_dir",recursive=True)
        result1.sort()
        result2.sort()
        self.assertEqual(result1, ['3','4'])
        self.assertEqual(result2, ['1','2','3','4','5'])
    def tearDown(self):
        pass
