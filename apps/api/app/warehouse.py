import json
import logging
from collections import Counter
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

PRODUCT_STATUS_SQL = """
WITH snapshot_day AS (
    SELECT MAX(dt) AS dt
    FROM bwd_rpa_wph_goods_regular_product_detail_f
    WHERE time_granularity = 'day'{date_filter}
), regular_skus AS (
    SELECT LEFT(s.dt, 10) AS snapshot_date, TRIM(s.product_id) AS product_id,
           UPPER(TRIM(s.style_no)) AS source_style, TRIM(s.barcode) AS barcode,
           TRIM(s.product_status) AS product_status, TRIM(s.size_status) AS size_status,
           s.saleable_stock AS on_sale_units
    FROM bwd_rpa_wph_goods_regular_product_detail_f s
    JOIN snapshot_day d ON s.dt = d.dt
    WHERE s.time_granularity = 'day'
), inventory_day AS (
    SELECT MAX(dt) AS dt
    FROM dwd_inv_stock_info_f
    WHERE warehouse_code = '10073743' AND data_source = '聚水潭标准API'
), verified_styles AS (
    SELECT TRIM(s.spec_code) AS barcode, MIN(UPPER(TRIM(s.product_code))) AS style_no
    FROM dwd_inv_stock_info_f s
    JOIN inventory_day d ON s.dt = d.dt
    WHERE s.warehouse_code = '10073743' AND s.data_source = '聚水潭标准API'
      AND NULLIF(TRIM(s.product_code), '') IS NOT NULL AND NULLIF(TRIM(s.spec_code), '') IS NOT NULL
    GROUP BY TRIM(s.spec_code)
    HAVING COUNT(DISTINCT UPPER(TRIM(s.product_code))) = 1
)
SELECT s.snapshot_date, s.product_id, COALESCE(v.style_no, s.source_style) AS style_no,
       s.barcode, s.product_status, s.size_status, s.on_sale_units
FROM regular_skus s
LEFT JOIN verified_styles v ON v.barcode = s.barcode
{style_filter}
"""

REJECTION_LATEST_DATE_SQL = """
SELECT CAST(MAX(dt) AS DATE) AS business_date
FROM bwd_rpa_wph_trd_product_rejection_return_detail_f
WHERE time_granularity = 'day'
"""

REJECTION_ROWS_SQL = """
SELECT UPPER(TRIM(style_no)) AS style_no, LEFT(start_dt, 10) AS start_date, LEFT(dt, 10) AS end_date,
       time_granularity AS granularity, rejection_reason_level_1 AS reason_l1, rejection_reason_level_2 AS reason_l2,
       sales_qty AS sales_units, rejection_qty AS units, CAST(rejection_amount AS DECIMAL(24, 6)) AS amount
FROM bwd_rpa_wph_trd_product_rejection_return_detail_f
WHERE {scope}
  AND time_granularity IN ('day', 'natural_week', 'natural_month')
"""

DIMENSION_SQL = {
    "categories": """
        SELECT UPPER(TRIM(kh)) AS style_no, NULLIF(TRIM(mc), '') AS product_name,
               NULLIF(TRIM(lm), '') AS category_l1, NULLIF(TRIM(fl), '') AS category_l2
        FROM base_wph_goods_product_category_mapping WHERE NULLIF(TRIM(kh), '') IS NOT NULL
    """,
    "owners": """
        SELECT UPPER(TRIM(kh)) AS style_no, NULLIF(TRIM(mc), '') AS product_name,
               NULLIF(TRIM(fzr), '') AS owner
        FROM base_wph_goods_product_owner_mapping WHERE NULLIF(TRIM(kh), '') IS NOT NULL
    """,
}

SelectRows = Callable[[str, tuple[str, ...]], list[dict]]


class WarehouseReader:
    def __init__(self, select: SelectRows, *, wph_rpa: bool = False, dimensions: bool = False):
        self.select = select
        self.wph_rpa = wph_rpa
        self.dimensions = dimensions
        self._query_lock = Lock()

    def __call__(self, name: str, scope: WarehouseScope) -> Dataset:
        try:
            if self.dimensions and name in DIMENSION_SQL:
                with self._query_lock:
                    rows = self.select(DIMENSION_SQL[name], ())
                return Dataset("ready", tuple(rows)) if rows else Dataset("unavailable")
            if name == "sales" and scope.periods:
                with self._query_lock:
                    result = self._sales(scope)
                unmatched = Counter(date.fromisoformat(row["business_date"]) for row in result if row.get("style_no") is None)
                linked = [row for row in result if row.get("style_no") is not None]
                return Dataset(
                    "ready", unique_rows(linked, ("business_date", "shop_id", "style_no", "barcode")),
                    unmatched_rows=len(result) - len(linked), scoped=True,
                    business_date=max((date.fromisoformat(row["business_date"]) for row in result), default=None),
                    unmatched_by_day=tuple(unmatched.items()),
                )
            if name == "stock":
                with self._query_lock:
                    result = self._stock(scope)
                return Dataset(
                    "ready", unique_rows(result, ("snapshot_date", "warehouse_code", "style_no", "barcode")),
                    business_date=max((date.fromisoformat(row["snapshot_date"]) for row in result), default=None),
                )
            if self.wph_rpa and name == "product_status":
                with self._query_lock:
                    result = self._product_status(scope)
                return Dataset(
                    "ready", unique_rows(result, ("snapshot_date", "style_no", "barcode")),
                    business_date=max((date.fromisoformat(row["snapshot_date"]) for row in result), default=None),
                )
            if self.wph_rpa and name == "return_reasons":
                if len(scope.periods) == 1:
                    (start, end), = scope.periods
                    if scope.style_no:
                        sql = REJECTION_ROWS_SQL.format(scope="UPPER(TRIM(style_no)) = %s AND start_dt = %s AND dt = %s")
                        params = (scope.style_no, start.isoformat(), end.isoformat())
                    else:
                        sql = REJECTION_ROWS_SQL.format(scope="dt >= %s AND dt <= %s")
                        params = (start.isoformat(), end.isoformat())
                    with self._query_lock:
                        rows = self.select(sql, params)
                    latest = max((date.fromisoformat(row["end_date"]) for row in rows if row["granularity"] == "day"), default=None)
                    return Dataset("ready", tuple(rows), business_date=latest, scoped=bool(scope.style_no))
                with self._query_lock:
                    result = self.select(REJECTION_LATEST_DATE_SQL, ())
                return Dataset("ready", business_date=result[0]["business_date"])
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

    def _product_status(self, scope: WarehouseScope) -> list[dict]:
        upper_bound = scope.as_of + timedelta(days=1) if scope.as_of and scope.as_of < date.max else None
        sql = PRODUCT_STATUS_SQL.format(
            date_filter=" AND dt < %s" if upper_bound else "",
            style_filter="WHERE COALESCE(v.style_no, s.source_style) = %s" if scope.style_no else "",
        )
        params = ([upper_bound.isoformat()] if upper_bound else []) + ([scope.style_no] if scope.style_no else [])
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

    return WarehouseReader(
        select, wph_rpa=getenv("VIP_WPH_RPA_READ") == "1",
        dimensions=getenv("VIP_WAREHOUSE_DIMENSIONS") == "1",
    )
