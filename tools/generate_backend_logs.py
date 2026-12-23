"""生成后台服务日志：从公开电商数据集采样真实订单/门店/地区/支付方式。

日志与订单数据集同源一致，覆盖订单聚合、条码匹配、店铺上传、支付回调等业务动作。
"""
import csv
import random
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

SEED = 20261219
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data_ecommerce"
OUTPUT_DIR = BASE_DIR / "data_log"

LINES_PER_FILE = 1024
FILE_COUNT = 3
START_TIME = datetime(2025, 12, 20, 8, 0, 0)

MODULES = ["orders_service.py", "barcode_service.py", "shop_manager.py",
           "goods_manager.py", "user_manager.py", "base_network.py", "event.py"]
LEVELS = [("INFO", 84), ("WARN", 12), ("ERROR", 4)]


def _read_csv(name):
    with open(DATA_DIR / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def weighted(options):
    total = sum(weight for _, weight in options)
    value = random.uniform(0, total)
    for item, weight in options:
        value -= weight
        if value <= 0:
            return item
    return options[-1][0]


def make_text(level, module, province, city, shop, barcode, barcode_name, pay_type, order_id):
    """按级别使用不同模板，避免语义矛盾。"""
    if level == "WARN":
        return random.choice({
            "orders_service.py": [f"订单聚合响应超时 orderID={order_id} 已触发重试",
                                  f"订单支付回调延迟 orderID={order_id} 支付方式={pay_type}"],
            "barcode_service.py": [f"商品ID匹配耗时过高 barcode={barcode} 已启用本地缓存"],
            "shop_manager.py": [f"门店数据上传重试 shop={shop} 网络抖动"],
            "goods_manager.py": [f"商品价格更新延迟 barcode={barcode} 重试中"],
            "user_manager.py": [f"店主登录响应缓慢 shop={shop} 地区={province}{city}"],
            "base_network.py": [f"接口请求超时 uri=/api/orders 来源={province}{city}"],
            "event.py": [f"事件上报延迟 event=order_create orderID={order_id}"],
        }[module])
    if level == "ERROR":
        return random.choice({
            "orders_service.py": [f"订单入库失败 orderID={order_id} 原因=数据库连接中断",
                                  f"订单聚合异常 orderID={order_id} 商品明细解析失败"],
            "barcode_service.py": [f"商品维表同步失败 code={barcode} 需人工复核"],
            "shop_manager.py": [f"门店数据上传失败 shop={shop} 地区={province}{city}"],
            "goods_manager.py": [f"商品价格写入失败 barcode={barcode} 名称={barcode_name}"],
            "user_manager.py": [f"店主鉴权失败 shop={shop} 地区={province}{city}"],
            "base_network.py": [f"接口请求失败 uri=/api/orders 来源={province}{city}"],
            "event.py": [f"事件上报失败 event=order_create orderID={order_id}"],
        }[module])
    if module == "orders_service.py":
        return random.choice([
            f"订单聚合完成 orderID={order_id} 支付方式={pay_type} 已写出数据集",
            f"订单入库成功 orderID={order_id} 门店={shop} 地区={province}{city}",
            f"订单数据校验通过 orderID={order_id} 商品明细已拆分",
        ])
    if module == "barcode_service.py":
        return random.choice([
            f"商品ID匹配成功 barcode={barcode} 商品={barcode_name}",
            f"商品维表同步完成 code={barcode} 来源=dim_商品",
        ])
    if module == "shop_manager.py":
        return random.choice([
            f"门店数据上传完成 shop={shop} 地区={province}{city}",
            f"门店状态检查通过 shop={shop} status=open",
        ])
    if module == "goods_manager.py":
        return f"商品价格更新 barcode={barcode} 名称={barcode_name}"
    if module == "user_manager.py":
        return f"店主登录成功 shop={shop} 地区={province}{city}"
    if module == "base_network.py":
        return f"接口请求完成 uri=/api/orders 来源={province}{city}"
    return f"事件上报 event=order_create orderID={order_id}"


def main():
    random.seed(SEED)
    orders = _read_csv("fact_订单.csv")
    products = _read_csv("dim_商品.csv")
    stores = _read_csv("dim_门店.csv")

    pay_counter = Counter(r["支付方式"] for r in orders)
    pay_types = list(pay_counter.items())
    areas = [(r["省份"], r["城市"]) for r in stores]
    shop_names = [r["门店名称"] for r in stores]
    order_ids = [r["订单ID"] for r in orders]
    products_pairs = [(r["商品ID"], r["商品名称"]) for r in products]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUTPUT_DIR.glob("*.log"):
        old.unlink()

    for file_index in range(FILE_COUNT):
        path = OUTPUT_DIR / f"backend-{START_TIME.strftime('%Y%m%d')}-{file_index:02d}.log"
        start = START_TIME + timedelta(hours=file_index * 4)
        with path.open("w", encoding="utf-8") as f:
            for line_index in range(LINES_PER_FILE):
                moment = start + timedelta(seconds=line_index, milliseconds=random.randint(0, 999))
                level = weighted(LEVELS)
                module = weighted([(m, 30 if m == "orders_service.py" else
                                    22 if m == "barcode_service.py" else 12) for m in MODULES])
                province, city = random.choice(areas)
                shop = random.choice(shop_names)
                barcode, barcode_name = random.choice(products_pairs)
                pay_type = weighted(pay_types)
                order_id = random.choice(order_ids)
                response_ms = (random.randint(0, 1000) if level == "INFO"
                               else random.randint(1000, 9999))
                text = make_text(level, module, province, city, shop,
                                 barcode, barcode_name, pay_type, order_id)
                f.write(
                    f"{moment.strftime('%Y-%m-%d %H:%M:%S.%f')}\t[{level}]\t{module}\t"
                    f"响应时间:{response_ms}ms\t{province}\t{city}\t{text}\n"
                )
        print(f"已生成 {path}，{LINES_PER_FILE} 行")
    print(f"共生成 {FILE_COUNT} 个日志文件，{FILE_COUNT * LINES_PER_FILE} 行")


if __name__ == "__main__":
    main()

