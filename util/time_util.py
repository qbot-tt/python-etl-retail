"""时间戳转换工具：兼容 10 位秒级与 13 位毫秒级时间戳。"""
import time


def ts10_to_date_str(ts, format="%Y-%m-%d %H:%M:%S"):
    return time.strftime(format, time.localtime(int(ts)))


def ts13_to_date_str(ts, format="%Y-%m-%d %H:%M:%S"):
    return time.strftime(format, time.localtime(int(ts) / 1000))


def to_db_datetime(value):
    """把 JSON 中的时间戳转成 MySQL TIMESTAMP 字符串；异常值返回 None。"""
    if value in (None, "", 0, "0", "None", "undefined"):
        return None
    try:
        value = float(value)
        if value <= 0:
            return None
        if value >= 10 ** 12:  # 毫秒级
            return ts13_to_date_str(value)
        return ts10_to_date_str(value)
    except (TypeError, ValueError, OSError, OverflowError):
        return None


if __name__ == "__main__":
    print(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time())))
