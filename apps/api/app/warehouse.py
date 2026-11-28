import json
import logging
from collections.abc import Callable
from datetime import date, timedelta
from os import getenv
from pathlib import Path
from threading import Lock

import pymysql
from pymysql.cursors import DictCursor

from app.operations_source import Dataset, WarehouseScope, unique_rows

logger = logging.getLogger(__name__)
VIP_WAREHOUSE_CODE = "10073743"
STOCK_SOURCE = "聚水潭标准API"

# 经营原表的货号含颜色后缀。以同一条码的聚水潭商品编码关联款号，
# 只采用最新库存分区内唯一的款号映射。
SALES_SQL = """
WITH recent_sales AS (
    SELECT LEFT(log_date, 10) AS business_date,
           TRIM(yuce_cube_shop_id) AS shop_id,
           UPPER(TRIM(item_no)) AS barcode, UPPER(TRIM(goods_code)) AS vendor_code,
           goods_name, goods_acture_amount, goods_cnt, rejected_n_returned_cnt, reject_n_return_acture_amt,
           ROW_NUMBER() OVER (
               PARTITION BY LEFT(log_date, 10), yuce_cube_shop_id, goods_code, item_no
               ORDER BY dt DESC
           ) AS seq
    FROM ods_api_wph_barcode_offline_data_f
    WHERE ({periods})
      AND NULLIF(TRIM(item_no), '') IS NOT NULL
      AND NULLIF(TRIM(goods_code), '') IS NOT NULL
      AND NULLIF(TRIM(yuce_cube_shop_id), '') IS NOT NULL
), barcodes AS (
    SELECT DISTINCT barcode FROM recent_sales
), inventory_day AS (
    SELECT MAX(dt) AS dt
    FROM dwd_inv_stock_info_f
    WHERE warehouse_code = '10073743' AND data_source = '聚水潭标准API'
), verified_styles AS (
    SELECT b.barcode, MIN(UPPER(TRIM(i.product_code))) AS style_no
    FROM dwd_inv_stock_info_f i
    JOIN inventory_day d ON d.dt = i.dt
    JOIN barcodes b ON b.barcode = UPPER(TRIM(i.spec_code))
    WHERE i.data_source = '聚水潭标准API' AND NULLIF(TRIM(i.product_code), '') IS NOT NULL
    GROUP BY b.barcode
    HAVING COUNT(DISTINCT UPPER(TRIM(i.product_code))) = 1
)
SELECT s.business_date, s.shop_id, s.barcode, p.style_no, s.goods_name AS product_name,
       CAST(NULLIF(TRIM(s.goods_acture_amount), '') AS DECIMAL(24, 6)) AS sales_amount,
       CAST(NULLIF(TRIM(s.goods_cnt), '') AS BIGINT) AS sales_units,
       CAST(NULLIF(TRIM(s.rejected_n_returned_cnt), '') AS BIGINT) AS rejection_units,
       CAST(NULLIF(TRIM(s.reject_n_return_acture_amt), '') AS DECIMAL(24, 6)) AS rejection_amount
FROM recent_sales s
LEFT JOIN verified_styles p ON p.barcode = s.barcode
WHERE s.seq = 1{style_filter}
"""

STOCK_SQL = """
WITH snapshot_day AS (
    SELECT MAX(dt) AS dt
    FROM dwd_inv_stock_info_f
    WHERE warehouse_code = %s AND data_source = %s{date_filter}
)
SELECT LEFT(s.dt, 10) AS snapshot_date, s.warehouse_code,
       UPPER(TRIM(s.product_code)) AS style_no, TRIM(s.spec_code) AS barcode,
       s.product_name, s.stock_num AS quantity
FROM dwd_inv_stock_info_f s
JOIN snapshot_day d ON s.dt = d.dt
WHERE s.warehouse_code = %s AND s.data_source = %s
  AND NULLIF(TRIM(s.product_code), '') IS NOT NULL
  AND NULLIF(TRIM(s.spec_code), '') IS NOT NULL{style_filter}
"""

SelectRows = Callable[[str, tuple[str, ...]], list[dict]]


class WarehouseReader:
    def __init__(self, select: SelectRows):
        self.select = select
        self._query_lock = Lock()

    def __call__(self, name: str, scope: WarehouseScope) -> Dataset:
        try:
            if name == "sales" and scope.periods:
                with self._query_lock:
                    result = self._sales(scope)
                linked = [row for row in result if row.get("style_no") is not None]
                return Dataset(
                    "ready", unique_rows(linked, ("business_date", "shop_id", "style_no", "barcode")),
                    unmatched_rows=len(result) - len(linked), scoped=True,
                )
            if name == "stock":
                with self._query_lock:
                    result = self._stock(scope)
                return Dataset("ready", unique_rows(result, ("snapshot_date", "warehouse_code", "style_no", "barcode")))
        except (pymysql.MySQLError, OSError, TypeError, ValueError) as error:
            code = error.args[0] if isinstance(error, pymysql.MySQLError) and error.args else None
            if not isinstance(code, int):
                code = None
            logger.warning("Warehouse read failed for %s (%s, code=%s)", name, type(error).__name__, code)
            return Dataset("unavailable")
        return Dataset("awaiting_source")

    def _sales(self, scope: WarehouseScope) -> list[dict]:
        conditions = []
        params = []
        for start, end in scope.periods:
            if start > end:
                raise ValueError("Invalid period")
            if end < date.max:
                conditions.append("(log_date >= %s AND log_date < %s)")
                params.extend((start.isoformat(), (end + timedelta(days=1)).isoformat()))
            else:
                conditions.append("(log_date >= %s)")
                params.append(start.isoformat())
        if scope.style_no:
            params.append(scope.style_no)
        sql = SALES_SQL.format(
            periods=" OR ".join(conditions), style_filter=" AND p.style_no = %s" if scope.style_no else "",
        )
        return self.select(sql, tuple(params))

    def _stock(self, scope: WarehouseScope) -> list[dict]:
        params = [VIP_WAREHOUSE_CODE, STOCK_SOURCE]
        if scope.as_of:
            params.append(scope.as_of.isoformat())
        params.extend((VIP_WAREHOUSE_CODE, STOCK_SOURCE))
        if scope.style_no:
            params.append(scope.style_no)
        sql = STOCK_SQL.format(
            date_filter=" AND dt <= %s" if scope.as_of else "",
            style_filter=" AND UPPER(TRIM(s.product_code)) = %s" if scope.style_no else "",
        )
        return self.select(sql, tuple(params))


def configured_warehouse() -> WarehouseReader | None:
    config_path = getenv("VIP_WAREHOUSE_CONFIG")
    if not config_path:
        return None
    try:
        config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        options = {key: config[key] for key in ("host", "database", "user", "password")}
        if not all(isinstance(value, str) and value for value in options.values()):
            raise ValueError("Missing connection setting")
        port = int(config.get("port", 9030))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid port")
        tls = {}
        if config.get("ssl_ca"):
            tls = {"ssl_ca": config["ssl_ca"], "ssl_verify_cert": True, "ssl_verify_identity": True}
    except (OSError, KeyError, TypeError, ValueError):
        raise ValueError("Invalid VIP_WAREHOUSE_CONFIG") from None

    def select(sql: str, params: tuple[str, ...]) -> list[dict]:
        with pymysql.connect(
            **options, port=port, charset="utf8mb4", cursorclass=DictCursor, autocommit=True,
            connect_timeout=3, read_timeout=12, write_timeout=3, **tls,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return list(cursor.fetchall())

    return WarehouseReader(select)
