# 零售业务 Python ETL 项目

按项目架构图实现：多源数据（后台服务日志、电商业务数据集、商品/门店/客户维表）→ Python ETL 采集 → 写入数仓 MySQL + CSV 文件备份 → ADS 业务分析。

## 一、数据源与目标

数据仓库采用 DIM 事实/维度分层：`orders`、`orders_detail`、`fact_monthly_target` 为事实表，`sys_barcode`、`dim_store`、`dim_customer` 为维度表，四张表通过订单 ID、商品 ID、门店 ID、客户 ID 自关联。

| 数据源 | 目录 | 格式 | 目标表 | CSV 备份 |
| --- | --- | --- | --- | --- |
| 后台服务日志 | `data_log/` | 制表符分隔的 `.log` | `retail.backend_logs` | `output/backend_logs/` |
| 电商业务数据集 | `data_ecommerce/` | CSV（事实表 + 维表） | 见下表 | 见下表 |
| 业务分析（ADS） | `retail.orders` 等 | SQL 聚合 | `retail.ads_*`（10 张表） | `output/ads/` |

电商数据集六个文件的落地映射：

| 文件 | 说明 | 目标表 | CSV 备份 |
| --- | --- | --- | --- |
| `fact_订单.csv` | 订单事实（5 万单） | `retail.orders` | `output/orders/` |
| `fact_订单明细.csv` | 订单明细（8.76 万行） | `retail.orders_detail` | `output/orders_detail/` |
| `dim_商品.csv` | 商品维表（108 个） | `retail.sys_barcode` | `output/barcode/` |
| `dim_门店.csv` | 门店维表（38 家） | `retail.dim_store` | `output/dim_store/` |
| `dim_客户.csv` | 客户维表（8000 个） | `retail.dim_customer` | `output/dim_customer/` |
| `fact_月度目标.csv` | 门店月度目标（1368 行） | `retail.fact_monthly_target` | `output/fact_monthly_target/` |

**数据来源**：公开数据集 `CN_Ecommerce_Ops`，出自 GitHub 仓库 `hccccc01333/powerbi-retail-analysis` 的 `LearningData/CN_Ecommerce_Ops` 目录。数据集含订单、订单明细、商品、门店、客户、日期、月度目标七张表，覆盖 2023-01-01 至 2025-12-31。本项目已将其中的事实表与维表复制到 `data_ecommerce/` 目录，使项目自包含、可复现。

元数据记录在 `metadata` 库：

- `ecommerce_monitor`：电商数据集六个文件已处理记录
- `backend_logs_monitor`：日志已处理文件
- `file_mirror`、`barcode_monitor`：订单 JSON / 条码 SQL 兼容源

## 二、环境要求

- Python 3.8+（已验证 3.13）
- 依赖：`pymysql`（唯一第三方库，版本见 `requirements.txt`）；新建虚拟环境后执行 `.venv\Scripts\pip install -r requirements.txt` 安装
- MySQL 8.0，本地 `localhost:3306`，账号 `root`，密码请在 `config/project_config.py` 的 `metadata_password` / `target_password` 中填写为本机实际值（仓库中为占位符 `your_password`）
- 数据库 `metadata`、`retail` 需预先存在（表由程序自动创建）

连接参数集中在 `config/project_config.py`，修改后无需改动业务代码。

## 三、运行方式

**首次运行前准备数据**（仓库按 `.gitignore` 排除数据目录，不含数据文件）：

1. 从公开数据集仓库 https://github.com/hccccc01333/powerbi-retail-analysis 的 `LearningData/CN_Ecommerce_Ops` 目录下载以下 6 个 CSV，放入项目根目录的 `data_ecommerce/`：
   `fact_订单.csv`、`fact_订单明细.csv`、`dim_商品.csv`、`dim_门店.csv`、`dim_客户.csv`、`fact_月度目标.csv`。
2. 生成后台服务日志到 `data_log/`（从上述数据集采样真实维度值，固定随机种子可复现）：

```bash
python tools/generate_backend_logs.py
```

若未准备 `data_ecommerce/`，电商源会因目录为空而跳过，无法得到第七节的实测结果。

在 `.venv` 环境中执行：

```bash
# 安装依赖（首次）
.venv\Scripts\pip install -r requirements.txt

# 全量增量采集（默认：日志 + 电商数据集 + 业务分析）
python main.py

# 只采集某一数据源
python main.py --source backend_logs
python main.py --source ecommerce
python main.py --source analytics

# 离线演练：只解析并写 CSV，不连 MySQL、不登记增量
python main.py --dry-run

# 强制重跑已处理文件（可能重复入库，慎用）
python main.py --force

# 只重算业务分析（ADS 层，先清空再全量重算，可重复运行）
python main.py --source analytics
```

运行日志输出到 `logs/pyetl-YYYY-MM-HH.log`，同时打印到控制台。

### 定时调度（可选）

项目提供 Windows 任务计划配置脚本 `tools/schedule_task.bat`，默认每天 02:00 自动执行 `python main.py`（无需保持终端开启）。双击或在 CMD 中执行：

```bat
tools\schedule_task.bat                 :: 注册每日 02:00 任务
tools\schedule_task.bat /time 03:30     :: 自定义每日执行时间
tools\schedule_task.bat /uninstall      :: 卸载任务
```

- 任务名为 `RetailETL_Daily`，可用 `schtasks /Query /TN "RetailETL_Daily" /V /FO LIST` 查看，或在「任务计划程序」（`taskschd.msc`）中管理。
- 脚本用 `%~dp0..` 自动定位项目根目录，并优先调用 `.venv\Scripts\python.exe`；项目内所有路径基于 `BASE_DIR`，因此不依赖任务计划的工作目录。
- 若提示权限不足，请以管理员身份运行脚本。定时触发与文件级增量、UPSERT 幂等天然兼容，重复执行不会重复入库；运行记录见 `logs/pyetl-*.log`。

## 四、代码结构

```
config/project_config.py   统一配置（路径、连接、表结构、批次大小）
model/                     数据模型层
  ecommerce_model.py       电商数据集模型（订单/明细/商品/门店）
  backend_logs_model.py    日志行解析
  order_model.py / barcode_model.py   JSON/SQL 兼容模型
util/                      基础工具：文件、日志、MySQL、时间戳
service/                   采集服务层
  ecommerce_service.py     电商数据集采集（主源）
  logs_service.py          日志采集
  analytics_service.py     业务分析服务（ADS 层）
  base_service.py          CSV 备份、UPSERT、统计
json_service.py            订单 JSON 采集服务（兼容入口）
tools/generate_backend_logs.py  日志生成器（从数据集采样真实维度值）
tools/schedule_task.bat         Windows 定时调度配置示例（每日触发 main.py）
main.py                    统一调度入口
tests/                     单元测试与 dry-run 集成测试
data_log/ data_ecommerce/  数据源目录
output/                    CSV 备份输出
```

代码分层：数据模型 → 采集服务 → 统一入口；输出统一由 `main.py` 调度，服务之间互不调用。

## 五、业务分析层（ADS）

分析在 MySQL 侧用 SQL 聚合完成（避免把 8 万行明细拉进 Python 内存），结果写入 `retail.ads_*` 表并导出 CSV：

| 分析表 | 说明 | 行数 |
| --- | --- | --- |
| `ads_business_summary` | 核心 KPI：订单量、销售额、客单价、门店数、毛利、峰值时段 | 1 |
| `ads_daily_sales` | 每日销售汇总（1096 天） | 1096 |
| `ads_store_sales` | 门店销售排行（38 家门店） | 38 |
| `ads_hourly_sales` | 时段销售分布（24 小时） | 24 |
| `ads_product_sales` | 商品热销榜与毛利（108 种商品） | 108 |
| `ads_payment_sales` | 支付方式分布与占比（6 种） | 6 |
| `ads_region_sales` | 省市地域销售分布（19 个省市） | 19 |
| `ads_channel_sales` | 销售渠道分布与占比（6 种） | 6 |
| `ads_customer_value` | 客户等级价值分层（4 级） | 4 |
| `ads_order_status` | 订单状态分布（5 种） | 5 |

分析服务每次先清空 ADS 表再全量重算，保证结果可复现；`--source analytics` 可单独运行，不影响采集数据。

## 六、增量与容错机制

1. 每个数据源按文件名与 `metadata` 监控表比对，只处理新增文件。
2. 单文件处理成功后才登记监控表；解析失败、数据库写入失败会记录 ERROR 日志并标记失败文件，不登记该文件，下次运行自动重试。
3. 数据库连接与关键写入带重试（默认 3 次，间隔 1 秒）；批量写入按 1000 行提交，失败整体回滚。
4. 事实表写入使用 UPSERT（重复键更新字段），配合文件级增量实现幂等。
5. 订单明细以源数据 `订单明细ID` 为主键，保留同一订单内同一商品的多次购买记录（源数据有 536 组此类记录），不丢失明细行。
6. 维度表先加载进内存，供事实表关联补全商品名称、门店地区等字段；明细与商品维表商品 ID 匹配率 100%。

## 七、实测结果（2026-12-21）

| 数据源 | 文件数 | 写入行数 |
| --- | --- | --- |
| 后台日志 | 3 | 3072 |
| 电商数据集 | 6 | 50000 订单 + 87635 明细 + 108 商品 + 38 门店 + 8000 客户 + 1368 月度目标 |

- 30 个单元测试与集成测试全部通过。
- CSV 备份按秒级时间戳命名且延迟创建：全跳过时不会生成空文件覆盖历史备份。
- 校验结果：明细与商品维表匹配率 **100%**（87,635 / 87,635），孤儿明细 0 条，事实表与维表同源关联。
- 连续运行两次：第二次全部文件跳过，目标表行数不变，幂等性验证通过。
- `data_log/` 下 3 个日志文件共 3,072 行，从电商数据集采样真实订单 ID、门店、省份城市与支付方式生成，正文覆盖订单聚合、商品匹配、门店上传、支付回调等业务场景；可用 `python tools/generate_backend_logs.py` 重新生成（固定随机种子 20261219，结果可复现）。

## 八、分析结论摘要

从 50,000 笔订单、87,635 条商品明细中得到的业务洞察：

- **整体规模**：销售额 ¥105,240,412.75，客单价 ¥2,104.81，覆盖 38 家门店、108 种商品、7,981 个下单客户，总毛利 ¥38,378,194.72，退款 ¥745,539.14。
- **支付结构**：六种支付方式金额高度均衡（各占 16.4%~16.8%），花呗客单价最高（¥2,125.17），支付宝最低（¥2,086.72）。
- **渠道结构**：线下门店销售额最高（¥17,992,447.69、占 17.1%），京东自营最低（¥17,276,544.04、占 16.4%）；抖音小店客单价最高（¥2,121.20）。
- **地域分布**：杭州市、重庆市、天津市、西安市、深圳市位列销售额前五，各约 ¥560~584 万；头部城市集中度低，业务分布均衡。
- **客户分层**：普通客户 4,427 人贡献 ¥58,529,861.19（占 55.6%），金卡客户客单价最高（¥2,158.82）。
- **订单状态**：已完成 43,459 单（86.9%），已发货 2,071 单，另有已取消 1,400 单（金额 0）、已退款 1,498 单。
- **商品结构**：星澜大米销量最高（1,124 件），北岛洗发水 Pro 毛利贡献最高（¥530,052.71）。
- **时段特征**：全天订单分布均匀，13 时订单最多（2,168 单），无明显峰值，符合多渠全天经营特征。

## 九、常见问题

- **MySQL 连接失败**：检查 `config/project_config.py` 中的账号密码，以及 `metadata`、`retail` 库是否已创建。
- **日志目录不存在**：程序会跳过该数据源并打印 WARNING，不会中断其他源。
- **想重新导入历史文件**：先删除 `metadata` 库对应监控表中的记录，或使用 `--force`。
- **CSV 中文乱码**：备份文件使用 `utf-8-sig` 编码，Excel 可直接打开。
- **表结构变更**：数据集字段调整后需先 `DROP TABLE` 对应目标表，再运行 `python main.py --source ecommerce --force` 重建并全量导入。

