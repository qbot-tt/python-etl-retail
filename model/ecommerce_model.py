"""电商数据集模型：fact_订单 / fact_订单明细 / dim_商品 / dim_门店。

四张表通过订单ID、商品ID、门店ID 自关联，商品匹配率 100%。
列定义与 config 中目标表结构严格对应，模型只负责清洗与映射。
"""
from decimal import Decimal, InvalidOperation

# orders 表列（分析层依赖 date_ts / pay_total / store_* / product_count / discount / pay_type）
ECOM_ORDER_COLUMNS = (
    "order_id", "order_date", "order_time", "customer_id", "store_id",
    "store_name", "store_province", "store_city", "sales_channel", "pay_type",
    "order_status", "goods_amount", "discount", "freight", "pay_total",
    "refund_amount", "cost_amount", "gross_margin", "is_new_customer",
    "product_count", "date_ts",
)

# orders_detail 表列；barcode 存商品ID，实现与商品维表自关联
ECOM_DETAIL_COLUMNS = (
    "detail_id", "order_id", "barcode", "name", "count", "price_per", "retail_price",
    "trade_price", "sale_amount", "item_discount", "cost_amount",
    "gross_margin", "category1", "brand",
)

# sys_barcode 表列（商品维表）
ECOM_PRODUCT_COLUMNS = (
    "code", "name", "category1", "category2", "category3", "brand",
    "retail_price", "trade_price", "src",
)

# dim_store 表列（门店维表）
ECOM_STORE_COLUMNS = (
    "store_id", "store_name", "region", "province", "city", "channel_type",
    "open_date", "product_count", "pay_amount",
)

_SENTINELS = (None, "", "None", "null", "NaN", "-", "NULL")
_SOURCE = "CN_Ecommerce_Ops"


def dec(value, default=0.0):
    """安全转 Decimal，空值返回 default。"""
    if value in _SENTINELS:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def num(value, default=0):
    """安全转整数。"""
    if value in _SENTINELS:
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def text(value, default=""):
    if value in _SENTINELS:
        return default
    return str(value).strip()


class ProductModel:
    """dim_商品.csv 一行 -> sys_barcode 行。"""

    def __init__(self, row):
        self.code = text(row.get("商品ID"))
        if not self.code:
            raise ValueError("商品缺少有效 商品ID")
        self.data = {
            "code": self.code,
            "name": text(row.get("商品名称")),
            "category1": text(row.get("一级类目")),
            "category2": text(row.get("二级类目")),
            "category3": text(row.get("三级类目")),
            "brand": text(row.get("品牌")),
            "retail_price": dec(row.get("标价")),
            "trade_price": dec(row.get("成本价")),
            "src": _SOURCE,
        }

    def to_row(self):
        return tuple(self.data[c] for c in ECOM_PRODUCT_COLUMNS)


class StoreModel:
    """dim_门店.csv 一行 -> dim_store 行。"""

    def __init__(self, row):
        self.store_id = text(row.get("门店ID"))
        if not self.store_id:
            raise ValueError("门店缺少有效 门店ID")
        self.data = {
            "store_id": self.store_id,
            "store_name": text(row.get("门店名称")),
            "region": text(row.get("大区")),
            "province": text(row.get("省份")),
            "city": text(row.get("城市")),
            "channel_type": text(row.get("渠道类型")),
            "open_date": text(row.get("开业日期")) or None,
            "product_count": 0,
            "pay_amount": dec(row.get("开业日期"), 0) * 0,  # 占位，采集后回填
        }

    def to_row(self):
        return tuple(self.data[c] for c in ECOM_STORE_COLUMNS)


class OrderModel:
    """fact_订单.csv 一行 -> orders 行；门店信息由 dim_门店 关联补齐。"""

    def __init__(self, row, stores=None, detail_qty=0):
        self.order_id = text(row.get("订单ID"))
        if not self.order_id:
            raise ValueError("订单缺少有效 订单ID")
        stores = stores or {}
        store = stores.get(text(row.get("门店ID"))) or {}
        order_time = text(row.get("订单时间")) or None
        goods_amount = dec(row.get("商品金额"))
        discount = dec(row.get("折扣金额"))
        self.data = {
            "order_id": self.order_id,
            "order_date": text(row.get("订单日期")) or None,
            "order_time": order_time,
            "customer_id": text(row.get("客户ID")),
            "store_id": text(row.get("门店ID")),
            "store_name": store.get("store_name", ""),
            "store_province": store.get("province", ""),
            "store_city": store.get("city", ""),
            "sales_channel": text(row.get("销售渠道")),
            "pay_type": text(row.get("支付方式")),
            "order_status": text(row.get("订单状态")),
            "goods_amount": goods_amount,
            "discount": discount,
            "freight": dec(row.get("运费")),
            "pay_total": dec(row.get("实付金额")),
            "refund_amount": dec(row.get("退款金额")),
            "cost_amount": dec(row.get("成本金额")),
            "gross_margin": dec(row.get("毛利额")),
            "is_new_customer": text(row.get("是否新客首单")),
            "product_count": num(detail_qty),
            "date_ts": order_time,
        }

    def to_row(self):
        return tuple(self.data[c] for c in ECOM_ORDER_COLUMNS)


class OrderDetailModel:
    """fact_订单明细.csv 一行 -> orders_detail 行；商品信息由 dim_商品 关联补齐。"""

    def __init__(self, row, products=None):
        self.order_id = text(row.get("订单ID"))
        self.barcode = text(row.get("商品ID"))
        if not self.order_id or not self.barcode:
            raise ValueError("订单明细缺少有效 订单ID 或 商品ID")
        products = products or {}
        product = products.get(self.barcode) or {}
        qty = num(row.get("数量"), 1) or 1
        cost_amount = dec(row.get("成本金额"))
        sale_amount = dec(row.get("成交金额"))
        self.data = {
            "detail_id": text(row.get("订单明细ID")) or f"{self.order_id}_{self.barcode}",
            "order_id": self.order_id,
            "barcode": self.barcode,
            "name": product.get("name", ""),
            "count": qty,
            "price_per": dec(row.get("成交单价")),
            "retail_price": product.get("retail_price", 0),
            "trade_price": cost_amount / qty if qty else 0,
            "sale_amount": sale_amount,
            "item_discount": dec(row.get("折扣金额")),
            "cost_amount": cost_amount,
            "gross_margin": dec(row.get("毛利额")),
            "category1": product.get("category1", ""),
            "brand": product.get("brand", ""),
        }

    def to_row(self):
        return tuple(self.data[c] for c in ECOM_DETAIL_COLUMNS)
