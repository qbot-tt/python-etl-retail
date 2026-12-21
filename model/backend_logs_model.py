"""后台服务日志模型。

样例行（制表符分隔）：
2023-08-29 17:29:03.476065\t[INFO]\torders_service.py\t响应时间:62ms\t重庆市\t万州区\t这里是日志信息......
"""
import csv
import io
import re

LOG_COLUMNS = (
    "log_time", "log_level", "log_module", "response_time",
    "province", "city", "log_text",
)

_RESPONSE_RE = re.compile(r"(\d+)")


class BackendLogsModel:
    def __init__(self, log_data: str):
        if not isinstance(log_data, str):
            raise ValueError("日志行必须是字符串")
        parts = log_data.rstrip("\n").split("\t")
        if len(parts) < 7:
            raise ValueError(f"日志字段不足 7 列，实际 {len(parts)} 列: {log_data[:80]}")
        self.log_time = parts[0].strip()
        self.log_level = parts[1].strip().strip("[]")
        self.log_module = parts[2].strip()
        match = _RESPONSE_RE.search(parts[3])
        self.response_time = int(match.group(1)) if match else 0
        self.province = parts[4].strip()
        self.city = parts[5].strip()
        self.log_text = "\t".join(parts[6:]).strip()

    def to_row(self):
        return (
            self.log_time, self.log_level, self.log_module, self.response_time,
            self.province, self.city, self.log_text,
        )

    @staticmethod
    def csv_header(sep=","):
        buf = io.StringIO()
        csv.writer(buf, delimiter=sep, lineterminator="\n").writerow(LOG_COLUMNS)
        return buf.getvalue()

    def csv_row(self, sep=","):
        buf = io.StringIO()
        csv.writer(buf, delimiter=sep, lineterminator="\n").writerow(self.to_row())
        return buf.getvalue()

    # 兼容旧版调用方式
    generate_csv_header = csv_header
    generate_csv_str = csv_row

    def generate_insert_sql(self):
        values = [self.log_time, self.log_level, self.log_module,
                  self.response_time, self.province, self.city, self.log_text]
        escaped = [f"'{str(v).replace(chr(39), chr(39) * 2)}'" for v in values]
        return f"INSERT INTO backend_logs ({', '.join(LOG_COLUMNS)}) VALUES ({', '.join(escaped)})"
