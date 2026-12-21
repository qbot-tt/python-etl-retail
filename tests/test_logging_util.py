from unittest import TestCase
from logging import Logger

from util.logging_util import init_logger


class TestLoggingUtil(TestCase):
    def test_init_logging(self):
        logger = init_logger()
        logger.warning("test")
        self.assertIsInstance(logger, Logger)
        self.assertEqual(logger.name, "pyetl")

    def test_no_duplicate_handlers(self):
        first = init_logger()
        second = init_logger()
        self.assertIs(first, second)
        self.assertEqual(len(first.handlers), 2)
