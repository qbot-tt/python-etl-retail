"""日志工具：统一控制台 + 文件输出，避免重复 handler。"""
import logging
from config.project_config import level, log_path, log_filename
from util.file_util import ensure_dir

LOGGER_NAME = "pyetl"


def init_logger():
    """返回全局 ETL logger，多次调用不会重复添加 handler。"""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False
    if logger.handlers:
        return logger

    ensure_dir(log_path)
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(filename)s:[%(lineno)d] - %(message)s"
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(log_path + log_filename, "a", encoding="utf-8")
    file_handler.setFormatter(formatter)

    logger.addHandler(stream_handler)
    logger.addHandler(file_handler)
    return logger
