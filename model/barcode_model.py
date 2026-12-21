"""条码库 SQLdump 模型：解析 Navicat 导出的 INSERT INTO `sys_barcode` VALUES (...) 行。"""
import re

BARCODE_COLUMNS = (
    "code", "name", "spec", "trademark", "addr", "units", "factory_name",
    "trade_price", "retail_price", "update_at", "wholeunit", "wholenum",
    "img", "src",
)

_INSERT_RE = re.compile(r"INSERT\s+INTO\s+`?sys_barcode`?\s+VALUES\s+(.*)", re.IGNORECASE)


def split_mysql_values(payload):
    """解析 MySQL VALUES 列表，支持引号、逗号、转义符和 NULL。"""
    rows = []
    row = []
    buf = []
    in_string = False
    i = 0
    length = len(payload)
    while i < length:
        char = payload[i]
        if in_string:
            if char == "\\" and i + 1 < length:
                buf.append(payload[i + 1])
                i += 2
                continue
            if char == "'":
                if i + 1 < length and payload[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_string = False
                i += 1
                continue
            buf.append(char)
            i += 1
            continue

        if char == "'":
            in_string = True
            i += 1
        elif char == "(":
            row, buf = [], []
            i += 1
        elif char == ")":
            row.append(_typed("".join(buf)))
            rows.append(tuple(row))
            i += 1
        elif char == ",":
            row.append(_typed("".join(buf)))
            buf = []
            i += 1
        elif char in " \t\r\n":
            i += 1
        else:
            buf.append(char)
            i += 1
    return rows


def _typed(value):
    return None if value.strip().lower() == "null" else value


def _number(value, default=0):
    try:
        return round(float(value), 5)
    except (TypeError, ValueError):
        return default


class BarcodeModel:
    def __init__(self, values):
        if len(values) != len(BARCODE_COLUMNS):
            raise ValueError(f"条码行列数不符: 期望 {len(BARCODE_COLUMNS)}，实际 {len(values)}")
        self.data = dict(zip(BARCODE_COLUMNS, values))
        # 条码与名称清理首尾空格，价格转成数值，空值归一
        self.data["code"] = (self.data["code"] or "").strip()
        for key in ("name", "spec", "trademark", "addr", "units", "factory_name",
                    "wholeunit", "img", "src"):
            value = self.data[key]
            self.data[key] = "" if value is None else str(value).strip()
        for key in ("trade_price", "retail_price"):
            self.data[key] = _number(self.data[key])
        if not self.data["code"]:
            raise ValueError("条码为空")

    def to_row(self):
        return tuple(self.data[column] for column in BARCODE_COLUMNS)

    @classmethod
    def parse_sql_line(cls, line):
        """解析一行 INSERT 语句，产出 0~N 个 BarcodeModel。"""
        match = _INSERT_RE.match(line.strip())
        if not match:
            return []
        return [cls(values) for values in split_mysql_values(match.group(1))]
