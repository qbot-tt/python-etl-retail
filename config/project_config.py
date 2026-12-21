"""
ETL 项目统一配置。

所有路径均基于项目根目录计算，迁到别的机器也不需要改绝对路径。
数据源统一放在 data_* 目录下：data_json / data_log / data_sql。
"""
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

############################ 日志配置 ############################
level = 10  # DEBUG
log_path = str(BASE_DIR / "logs") + "/"
log_filename = f"pyetl-{time.strftime('%Y%m%d-%H', time.localtime())}.log"

############################ MySQL 通用 ############################
mysql_charset = "utf8mb4"

############################ 元数据库 metadata ############################
metadata_host = "localhost"
metadata_port = 3306
metadata_user = "root"
metadata_password = "your_password"  # TODO: 改回本机 MySQL 密码后再运行
metadata_database = "metadata"
metadata_dbname = metadata_database  # 兼容旧代码

file_monitor_table_create_cols = """
    id INT PRIMARY KEY AUTO_INCREMENT,
    file_name VARCHAR(255) UNIQUE NOT NULL COMMENT '被处理的文件名称',
    process_lines INT COMMENT '本文件中有多少条数据被处理',
    process_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '处理时间'
"""
# 兼容旧名称
metadata_file_monitor_table_create_cols = file_monitor_table_create_cols

# 订单 JSON 文件增量监控表（沿用已有的 metadata.file_mirror）
metadata_file_monitor_table_name = "file_mirror"
# 后台服务日志增量监控表
backend_logs_monitor_table_name = "backend_logs_monitor"
# 条码库 SQL 文件增量监控表
barcode_monitor_table_name = "barcode_monitor"

############################ 数据源目录 ############################
# 聚合订单 JSON（每行一个订单对象）
json_data_path = str(BASE_DIR / "data_json")
path = json_data_path  # 兼容旧代码
file_path = json_data_path  # 兼容旧代码

# 后台服务 log 日志（制表符分隔的模拟业务日志）
backend_logs_data_root_path = str(BASE_DIR / "data_log")

# 后台数据库导出 SQLdump（barcode 条码库）
barcode_sql_data_path = str(BASE_DIR / "data_sql")

# 公开电商数据集（fact_订单 / fact_订单明细 / dim_商品 / dim_门店 / dim_客户 / fact_月度目标）
ecommerce_data_path = str(BASE_DIR / "data_ecommerce")
ecommerce_file_names = {
    "orders": "fact_订单.csv",
    "order_items": "fact_订单明细.csv",
    "products": "dim_商品.csv",
    "stores": "dim_门店.csv",
    "customers": "dim_客户.csv",
    "targets": "fact_月度目标.csv",
}

############################ 目标数仓（MySQL retail） ############################
target_host = "localhost"
target_port = 3306
target_user = "root"
target_password = "your_password"  # TODO: 改回本机 MySQL 密码后再运行
target_db = "retail"

target_orders_table_name = "orders"
target_orders_table_create_cols = """
    order_id VARCHAR(50) PRIMARY KEY COMMENT '订单ID',
    order_date DATE COMMENT '订单日期',
    order_time DATETIME COMMENT '订单时间',
    customer_id VARCHAR(50) COMMENT '客户ID',
    store_id VARCHAR(50) COMMENT '门店ID',
    store_name VARCHAR(100) COMMENT '门店名称',
    store_province VARCHAR(30) COMMENT '门店省份',
    store_city VARCHAR(30) COMMENT '门店城市',
    sales_channel VARCHAR(50) COMMENT '销售渠道',
    pay_type VARCHAR(30) COMMENT '支付方式',
    order_status VARCHAR(20) COMMENT '订单状态',
    goods_amount DECIMAL(18, 2) COMMENT '商品金额',
    discount DECIMAL(18, 2) COMMENT '折扣金额',
    freight DECIMAL(18, 2) COMMENT '运费',
    pay_total DECIMAL(18, 2) COMMENT '实付金额',
    refund_amount DECIMAL(18, 2) COMMENT '退款金额',
    cost_amount DECIMAL(18, 2) COMMENT '成本金额',
    gross_margin DECIMAL(18, 2) COMMENT '毛利额',
    is_new_customer VARCHAR(10) COMMENT '是否新客首单',
    product_count INT COMMENT '本单商品种类数',
    date_ts TIMESTAMP NULL COMMENT '订单时间(分析字段)',
    INDEX (date_ts), INDEX (pay_total), INDEX (store_id)
"""

target_orders_detail_table_name = "orders_detail"
target_orders_detail_table_create_cols = """
    detail_id VARCHAR(50) NOT NULL COMMENT '订单明细ID(源数据行标识)',
    order_id VARCHAR(50) NOT NULL COMMENT '订单ID',
    barcode VARCHAR(50) NOT NULL COMMENT '商品ID(与商品维表自关联)',
    name VARCHAR(255) COMMENT '商品名称',
    count INT COMMENT '数量',
    price_per DECIMAL(18, 2) COMMENT '成交单价',
    retail_price DECIMAL(18, 2) COMMENT '标价',
    trade_price DECIMAL(18, 2) COMMENT '成本单价',
    sale_amount DECIMAL(18, 2) COMMENT '成交金额',
    item_discount DECIMAL(18, 2) COMMENT '折扣金额',
    cost_amount DECIMAL(18, 2) COMMENT '成本金额',
    gross_margin DECIMAL(18, 2) COMMENT '毛利额',
    category1 VARCHAR(50) COMMENT '一级类目',
    brand VARCHAR(50) COMMENT '品牌',
    PRIMARY KEY (detail_id),
    INDEX (order_id), INDEX (barcode)
"""

target_logs_table_name = "backend_logs"
target_logs_table_create_cols = """
    id INT PRIMARY KEY AUTO_INCREMENT COMMENT '自增ID',
    log_time TIMESTAMP(6) NULL COMMENT '日志时间,精确到6位毫秒值',
    log_level VARCHAR(10) COMMENT '日志级别',
    log_module VARCHAR(100) COMMENT '输出日志的功能模块名',
    response_time INT COMMENT '接口响应时间毫秒',
    province VARCHAR(30) COMMENT '访问者省份',
    city VARCHAR(30) COMMENT '访问者城市',
    log_text VARCHAR(255) COMMENT '日志正文',
    INDEX(log_time)
"""

target_barcode_table_name = "sys_barcode"
target_barcode_table_create_cols = """
    code VARCHAR(50) PRIMARY KEY COMMENT '商品ID(与订单明细自关联)',
    name VARCHAR(200) DEFAULT '' COMMENT '商品名称',
    category1 VARCHAR(50) DEFAULT '' COMMENT '一级类目',
    category2 VARCHAR(50) DEFAULT '' COMMENT '二级类目',
    category3 VARCHAR(50) DEFAULT '' COMMENT '三级类目',
    brand VARCHAR(100) DEFAULT '' COMMENT '品牌',
    retail_price DECIMAL(18, 2) DEFAULT 0 COMMENT '标价',
    trade_price DECIMAL(18, 2) DEFAULT 0 COMMENT '成本价',
    src VARCHAR(30) DEFAULT NULL COMMENT '来源数据集',
    INDEX (category1)
"""

# 门店维表
target_store_table_name = "dim_store"
target_store_table_create_cols = """
    store_id VARCHAR(50) PRIMARY KEY COMMENT '门店ID',
    store_name VARCHAR(100) COMMENT '门店名称',
    region VARCHAR(30) COMMENT '大区',
    province VARCHAR(30) COMMENT '省份',
    city VARCHAR(30) COMMENT '城市',
    channel_type VARCHAR(30) COMMENT '渠道类型',
    open_date DATE COMMENT '开业日期',
    product_count INT DEFAULT 0 COMMENT '累计销售商品件数',
    pay_amount DECIMAL(18, 2) DEFAULT 0 COMMENT '累计销售额',
    INDEX (province)
"""

# 客户维表
target_customer_table_name = "dim_customer"
target_customer_table_create_cols = """
    customer_id VARCHAR(50) PRIMARY KEY COMMENT '客户ID',
    customer_level VARCHAR(30) COMMENT '客户等级',
    gender VARCHAR(10) COMMENT '性别',
    province VARCHAR(30) COMMENT '注册省份',
    city VARCHAR(30) COMMENT '注册城市',
    register_date DATE COMMENT '注册日期',
    is_enterprise VARCHAR(10) COMMENT '是否企业客户',
    order_count INT DEFAULT 0 COMMENT '累计订单数',
    pay_amount DECIMAL(18, 2) DEFAULT 0 COMMENT '累计消费额',
    INDEX (customer_level)
"""

# 月度目标事实表
target_target_table_name = "fact_monthly_target"
target_target_table_create_cols = """
    stat_month VARCHAR(7) NOT NULL COMMENT '年月(YYYY-MM)',
    store_id VARCHAR(50) NOT NULL COMMENT '门店ID',
    sales_target DECIMAL(18, 2) COMMENT '销售目标',
    margin_target DECIMAL(18, 2) COMMENT '毛利目标',
    order_target INT COMMENT '订单量目标',
    PRIMARY KEY (stat_month, store_id)
"""

############################ ADS 应用层分析结果 ############################
# 每日销售汇总
ads_daily_sales_table = "ads_daily_sales"
ads_daily_sales_cols = """
    stat_date DATE PRIMARY KEY COMMENT '统计日期',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '实收金额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价',
    product_count INT COMMENT '销售商品件数',
    store_count INT COMMENT '活跃门店数',
    discount_amount DECIMAL(18, 2) COMMENT '折扣金额',
    INDEX (stat_date)
"""
# 门店销售排行
ads_store_sales_table = "ads_store_sales"
ads_store_sales_cols = """
    store_id VARCHAR(50) PRIMARY KEY COMMENT '门店ID',
    store_name VARCHAR(100) COMMENT '店铺名称',
    store_province VARCHAR(30) COMMENT '省份',
    store_city VARCHAR(30) COMMENT '城市',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '销售额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价',
    product_count INT COMMENT '商品件数',
    INDEX (pay_amount)
"""
# 时段销售分布
ads_hourly_sales_table = "ads_hourly_sales"
ads_hourly_sales_cols = """
    stat_hour TINYINT PRIMARY KEY COMMENT '小时(0-23)',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '销售额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价'
"""
# 商品热销排行
ads_product_sales_table = "ads_product_sales"
ads_product_sales_cols = """
    barcode VARCHAR(255) PRIMARY KEY COMMENT '商品条码',
    product_name VARCHAR(255) COMMENT '商品名称',
    sale_qty INT COMMENT '销售件数',
    order_count INT COMMENT '覆盖订单数',
    sale_amount DECIMAL(18, 2) COMMENT '销售额',
    gross_margin DECIMAL(18, 2) COMMENT '毛利(售价-进价)*件数',
    avg_price DECIMAL(18, 2) COMMENT '平均售价',
    INDEX (sale_qty)
"""
# 支付方式分布
ads_payment_sales_table = "ads_payment_sales"
ads_payment_sales_cols = """
    pay_type VARCHAR(20) PRIMARY KEY COMMENT '支付方式',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '金额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价',
    amount_ratio DECIMAL(10, 4) COMMENT '金额占比'
"""
# 地域销售分布
ads_region_sales_table = "ads_region_sales"
ads_region_sales_cols = """
    province VARCHAR(30) NOT NULL COMMENT '省份',
    city VARCHAR(30) NOT NULL COMMENT '城市',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '销售额',
    store_count INT COMMENT '门店数',
    PRIMARY KEY (province, city),
    INDEX (pay_amount)
"""
# 销售渠道分析
ads_channel_sales_table = "ads_channel_sales"
ads_channel_sales_cols = """
    sales_channel VARCHAR(50) PRIMARY KEY COMMENT '销售渠道',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '销售额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价',
    amount_ratio DECIMAL(10, 4) COMMENT '金额占比',
    INDEX (pay_amount)
"""
# 客户价值分析
ads_customer_value_table = "ads_customer_value"
ads_customer_value_cols = """
    customer_level VARCHAR(30) PRIMARY KEY COMMENT '客户等级',
    customer_count INT COMMENT '客户数',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '消费额',
    avg_order_amount DECIMAL(18, 2) COMMENT '客单价'
"""
# 订单状态分析
ads_order_status_table = "ads_order_status"
ads_order_status_cols = """
    order_status VARCHAR(20) PRIMARY KEY COMMENT '订单状态',
    order_count INT COMMENT '订单数',
    pay_amount DECIMAL(18, 2) COMMENT '金额',
    order_ratio DECIMAL(10, 4) COMMENT '订单占比'
"""
# 业务汇总（单行的核心 KPI）
ads_business_summary_table = "ads_business_summary"
ads_business_summary_cols = """
    stat_id INT PRIMARY KEY AUTO_INCREMENT COMMENT '自增ID',
    stat_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '统计时间',
    total_orders INT COMMENT '总订单数',
    total_amount DECIMAL(18, 2) COMMENT '总销售额',
    avg_order_amount DECIMAL(18, 2) COMMENT '整体客单价',
    store_count INT COMMENT '门店总数',
    product_kinds INT COMMENT '商品种类数',
    total_items INT COMMENT '商品总件数',
    avg_basket DECIMAL(10, 2) COMMENT '平均购物篮件数',
    cash_amount DECIMAL(18, 2) COMMENT '货到付款收入',
    wechat_amount DECIMAL(18, 2) COMMENT '微信支付收入',
    alipay_amount DECIMAL(18, 2) COMMENT '支付宝收入',
    total_gross_margin DECIMAL(18, 2) COMMENT '商品总毛利',
    peek_hour TINYINT COMMENT '销售峰值时段',
    top_store_name VARCHAR(100) COMMENT '销售额最高门店',
    customer_count INT COMMENT '客户总数',
    refund_amount DECIMAL(18, 2) COMMENT '退款总额',
    top_channel VARCHAR(50) COMMENT '销售额最高渠道'
"""

############################ CSV 备份输出 ############################
output_root_path = str(BASE_DIR / "output")
orders_output_csv_root_path = str(BASE_DIR / "output" / "orders")
orders_detail_output_csv_root_path = str(BASE_DIR / "output" / "orders_detail")
logs_output_csv_root_path = str(BASE_DIR / "output" / "backend_logs")
barcode_output_csv_root_path = str(BASE_DIR / "output" / "barcode")
store_output_csv_root_path = str(BASE_DIR / "output" / "dim_store")
customer_output_csv_root_path = str(BASE_DIR / "output" / "dim_customer")
target_output_csv_root_path = str(BASE_DIR / "output" / "fact_monthly_target")
ads_output_csv_root_path = str(BASE_DIR / "output" / "ads")

# 电商数据集增量监控表（订单/明细/商品/门店/客户/目标 六个文件共用一张表）
ecommerce_monitor_table_name = "ecommerce_monitor"

# 每批写入 MySQL 的行数
batch_size = 1000
# 数据库操作失败重试次数与间隔（秒）
db_retry_times = 3
db_retry_interval = 1
