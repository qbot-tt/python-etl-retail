"""文件与目录工具：数据文件发现、增量比对、目录创建。"""
import os
from pathlib import Path


def ensure_dir(path):
    """确保目录存在，存在则原样返回。"""
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


def read_file(dir, recursive=False):
    """列出目录下的文件名（不含子目录路径）。

    :param dir: 目录路径
    :param recursive: 是否递归子目录
    :return: 文件名列表，按名称排序
    """
    if not os.path.isdir(dir):
        raise FileNotFoundError(f"目录不存在: {dir}")
    result = []
    for name in os.listdir(dir):
        path = os.path.join(dir, name)
        if os.path.isfile(path):
            result.append(name)
        elif recursive:
            result += read_file(path, recursive=True)
    return sorted(result)


def get_file_paths(dir, recursive=False, suffixes=None):
    """列出目录下的文件绝对路径。

    :param suffixes: 可选后缀过滤，如 ['.log', '.json']
    """
    paths = []
    for name in read_file(dir, recursive):
        path = str(Path(dir) / name)
        if suffixes and Path(path).suffix.lower() not in suffixes:
            continue
        paths.append(path)
    return paths


def get_new_by_compare(a_list, b_list):
    """返回 a_list 中未被 b_list 处理过的文件名（稳定去重、保持顺序）。"""
    processed = set(b_list)
    result = []
    seen = set()
    for item in a_list:
        if item not in processed and item not in seen:
            result.append(item)
            seen.add(item)
    return result


def get_new_by_compare1(a_list, b_list):
    """逐项比对版本（不做 set 去重），保留旧代码兼容。"""
    result = []
    for a in a_list:
        if a not in b_list:
            result.append(a)
    return result


def read_lines(path, encoding="utf-8", errors="replace"):
    """逐行读取文本文件，自动跳过空行。"""
    with open(path, "r", encoding=encoding, errors=errors) as f:
        for line in f:
            line = line.strip()
            if line:
                yield line
