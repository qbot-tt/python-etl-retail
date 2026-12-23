"""ETL 项目统一入口：采集后台日志、订单 JSON、条码库 SQL，写入数仓并备份 CSV。

用法：
    python main.py                          # 三源全量增量采集
    python main.py --source orders_json     # 只采集订单 JSON
    python main.py --dry-run                # 离线演练：只解析与写 CSV，不连数据库
    python main.py --force                  # 忽略增量记录，强制重跑
    python main.py --source analytics       # 只重算业务分析（ADS 层）
"""
import argparse
import sys

from json_service import run as run_orders
from service.analytics_service import run as run_analytics
from service.barcode_service import run as run_barcode
from service.ecommerce_service import run as run_ecommerce
from service.logs_service import run as run_logs
from util.logging_util import init_logger

logger = init_logger()

# 正式数据集采集源（电商数据集为主，旧的 JSON/SQL 源保留兼容）
RUNNERS = {
    "backend_logs": run_logs,
    "ecommerce": run_ecommerce,
    "analytics": run_analytics,
    "orders_json": run_orders,
    "barcode_sql": run_barcode,
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="零售业务 ETL 采集程序")
    parser.add_argument(
        "--source",
        choices=["all", "backend_logs", "ecommerce", "orders_json", "barcode_sql", "analytics"],
        default="all",
        help="选择采集的数据源，默认 all（日志+电商数据集+分析）",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="离线演练：解析数据并写出 CSV，但不连接 MySQL、不登记增量",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="强制重跑已处理过的文件（可能导致目标表重复数据）",
    )
    return parser.parse_args(argv)


def print_summary(stats):
    print("\n" + "=" * 78)
    print(f"{'数据源':<16}{'模式':<10}{'新处理':<8}{'跳过':<8}{'写入行':<10}{'明细行':<10}{'失败':<6}")
    print("-" * 78)
    for source, result in stats.items():
        print(f"{source:<16}{result['mode']:<10}{result['files_processed']:<8}"
              f"{result['files_skipped']:<8}{result['rows_written']:<10}"
              f"{result.get('detail_rows', 0):<10}{result['files_failed']:<6}")
    print("=" * 78)


# all 模式只跑当前有效的数据源；旧 JSON/SQL 源保留供显式选择
DEFAULT_SOURCES = ["backend_logs", "ecommerce", "analytics"]


def main(argv=None):
    args = parse_args(argv)
    selected = DEFAULT_SOURCES if args.source == "all" else [args.source]

    logger.info(f"ETL 开始运行，数据源: {', '.join(selected)}，dry_run={args.dry_run}，force={args.force}")
    stats = {}
    for source in selected:
        logger.info(f"========== 开始采集 {source} ==========")
        try:
            stats[source] = RUNNERS[source](dry_run=args.dry_run, force=args.force)
        except Exception as exc:  # noqa: BLE001 - 顶层兜底，必须留下 ERROR 日志
            logger.error(f"{source} 采集任务异常终止: {exc}", exc_info=True)
            stats[source] = {
                "source": source,
                "mode": "dry-run" if args.dry_run else "mysql",
                "files_found": 0, "files_processed": 0, "files_skipped": 0,
                "files_failed": 1, "rows_written": 0, "rows_skipped": 0,
                "csv_rows": 0, "errors": [str(exc)],
            }

    print_summary(stats)
    failed = sum(item["files_failed"] for item in stats.values())
    if failed:
        logger.error(f"ETL 运行结束，失败文件数: {failed}，请检查日志")
        return 1
    logger.info("ETL 运行结束，全部数据源处理成功")
    return 0


if __name__ == "__main__":
    sys.exit(main())

