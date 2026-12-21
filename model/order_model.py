"""聚合订单 JSON 模型：一行一个订单 JSON 对象，product 数组拆成订单明细。"""
import json

from util.time_util import to_db_datetime

# 目标 orders 表列 -> 源 JSON 字段
ORDER_FIELD_MAP = {
    "order_id": "orderID",
    "store_id": "storeID",
    "store_name": "storeName",
    "store_status": "storeStatus",
    "store_own_user_id": "storeOwnUserId",
    "store_own_user_name": "storeOwnUserName",
    "store_own_user_tel": "storeOwnUserTel",
    "store_category": "storeCategory",
    "store_address": "storeAddress",
    "store_shop_no": "storeShopNo",
    "store_province": "storeProvince",
    "store_city": "storeCity",
    "store_district": "storeDistrict",
    "store_gps_name": "storeGPSName",
    "store_gps_address": "storeGPSAddress",
    "store_gps_longitude": "storeGPSLongitude",
    "store_gps_latitude": "storeGPSLatitude",
    "is_signed": "isSigned",
    "operator": "operator",
    "operator_name": "operatorName",
    "face_id": "faceID",
    "member_id": "memberID",
    "store_create_date_ts": "storeCreateDateTS",
    "origin": "origin",
    "day_order_seq": "dayOrderSeq",
    "discount_rate": "discountRate",
    "discount_type": "discountType",
    "discount": "discount",
    "money_before_whole_discount": "moneyBeforeWholeDiscount",
    "receivable": "receivable",
    "erase": "erase",
    "small_change": "smallChange",
    "total_no_discount": "totalNoDiscount",
    "pay_total": "payedTotal",
    "pay_type": "payType",
    "payment_channel": "paymentChannel",
    "payment_scenarios": "paymentScenarios",
    "product_count": "productCount",
    "date_ts": "dateTS",
}
ORDER_COLUMNS = tuple(ORDER_FIELD_MAP)

# 目标 orders_detail 表列 -> 商品字段
DETAIL_FIELD_MAP = {
    "order_id": "orderID",
    "barcode": "barcode",
    "name": "name",
    "count": "count",
    "price_per": "pricePer",
    "retail_price": "retailPrice",
    "trade_price": "tradePrice",
    "category_id": "categoryID",
    "unit_id": "unitID",
}
ORDER_DETAIL_COLUMNS = tuple(DETAIL_FIELD_MAP)

_INT_FIELDS = {
    "store_id", "store_own_user_id", "is_signed", "day_order_seq",
    "discount_type", "product_count", "payment_channel",
    "count", "category_id", "unit_id",
}
_DECIMAL_FIELDS = {
    "discount_rate", "discount", "money_before_whole_discount", "receivable",
    "erase", "small_change", "total_no_discount", "pay_total",
    "price_per", "retail_price", "trade_price",
}
_TIME_FIELDS = {"store_create_date_ts", "date_ts"}
_SENTINELS = (None, "None", "undefined", "null", "NaN")


def _clean(column, value):
    if value in _SENTINELS:
        return None if column in _TIME_FIELDS | _INT_FIELDS | _DECIMAL_FIELDS else ""
    if column in _TIME_FIELDS:
        return to_db_datetime(value)
    if column in _INT_FIELDS:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None
    if column in _DECIMAL_FIELDS:
        try:
            return round(float(value), 5)
        except (TypeError, ValueError):
            return None
    return str(value)


class OrderModel:
    def __init__(self, data):
        raw = json.loads(data) if isinstance(data, str) else dict(data)
        if not isinstance(raw, dict):
            raise ValueError("订单 JSON 必须是对象")
        self.order_id = str(raw.get("orderID") or "").strip()
        if not self.order_id or self.order_id in _SENTINELS:
            raise ValueError("订单缺少有效 orderID")

        self.order = {
            column: _clean(column, raw.get(source))
            for column, source in ORDER_FIELD_MAP.items()
        }
        self.order["order_id"] = self.order_id

        # 同一订单中相同条码合并数量，避免 orders_detail 主键冲突
        merged = {}
        for product in raw.get("product") or []:
            if not isinstance(product, dict):
                continue
            barcode = str(product.get("barcode") or "").strip()
            if not barcode or barcode in _SENTINELS:
                continue
            item = {
                column: _clean(column, product.get(DETAIL_FIELD_MAP[column]))
                for column in ORDER_DETAIL_COLUMNS if column != "order_id"
            }
            item["order_id"] = self.order_id
            item["barcode"] = barcode
            if barcode in merged:
                previous = merged[barcode]
                previous["count"] = (previous["count"] or 0) + (item["count"] or 0)
            else:
                merged[barcode] = item
        self.details = list(merged.values())

    def order_row(self):
        return tuple(self.order[column] for column in ORDER_COLUMNS)

    def detail_rows(self):
        return [tuple(item[column] for column in ORDER_DETAIL_COLUMNS) for item in self.details]
