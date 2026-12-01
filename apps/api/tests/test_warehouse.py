from datetime import date

from app.warehouse import WarehouseReader, WarehouseScope


def test_sales_reader_binds_only_requested_dates_and_reports_unmatched_codes():
    calls = []

    def select(sql, params):
        calls.append((sql, params))
        return [
            {"business_date": "2026-11-26", "shop_id": "1", "style_no": "K63066", "barcode": "001", "sales_units": 0},
            {"business_date": "2026-11-26", "shop_id": "1", "style_no": None, "barcode": "002", "sales_units": 28},
        ]

    reader = WarehouseReader(select)
    result = reader("sales", WarehouseScope(periods=((date(2026, 11, 26), date(2026, 11, 26)),)))
    assert result.status == "ready"
    assert result.rows[0]["sales_units"] == 0
    assert len(result.rows) == 1
    assert result.unmatched_rows == 1
    assert calls[0][1] == ("2026-11-26", "2026-11-27")
    assert "wph_barcode_offline_data_f" in calls[0][0]


def test_stock_reader_binds_warehouse_and_pinned_snapshot_and_style():
    calls = []
    reader = WarehouseReader(lambda sql, params: calls.append((sql, params)) or [])
    result = reader("stock", WarehouseScope(as_of=date(2026, 11, 26), style_no="K'63066"))
    assert result.status == "ready"
    sql, params = calls[0]
    assert "K'63066" not in sql
    assert params == ("10073743", "聚水潭标准API", "2026-11-26", "10073743", "聚水潭标准API", "K'63066")
    assert "dwd_inv_stock_info_f" in sql


def test_reader_never_requests_unscoped_sales_or_unconfigured_rpa():
    reader = WarehouseReader(lambda *_: (_ for _ in ()).throw(AssertionError("unexpected query")))
    assert reader("sales", WarehouseScope()).status == "awaiting_source"
    assert reader("return_reasons", WarehouseScope()).status == "awaiting_source"


def test_warehouse_dimensions_keep_conflicts_for_unique_style_resolution():
    from app.operations_source import OperationsSource
    from app.product_pages import dimension_rows

    rows = [
        {"style_no": "KQ24109", "category_l1": "帽子", "category_l2": "滑雪"},
        {"style_no": "KQ24109", "category_l1": "手套", "category_l2": "滑雪"},
        {"style_no": "A", "category_l1": "鞋", "category_l2": "童鞋"},
    ]
    warehouse = WarehouseReader(lambda *_: rows, dimensions=True)
    read = OperationsSource(base_token="mock", category_table="still-configured", warehouse=warehouse)
    data = read("categories")
    assert read.warehouse_dimensions
    assert {"categories", "owners"} <= read.configured_source_ids()
    assert data.rows == tuple(rows)
    assert dimension_rows(data, ("category_l1", "category_l2")) == {"A": {"category_l1": "鞋", "category_l2": "童鞋"}}


def test_product_status_reads_one_day_snapshot_and_preserves_source_quantities():
    calls = []
    rows = [{
        "snapshot_date": "2026-11-28", "style_no": "A", "barcode": "001",
        "product_id": "9", "product_status": "商品上线", "size_status": "尺码上线",
        "on_sale_units": -2.0,
    }]
    reader = WarehouseReader(lambda sql, params: calls.append((sql, params)) or rows, wph_rpa=True)
    result = reader("product_status", WarehouseScope(as_of=date(2026, 11, 28), style_no="A"))
    assert result.status == "ready"
    assert result.business_date == date(2026, 11, 28)
    assert result.rows == tuple(rows)
    sql, params = calls[0]
    assert "bwd_rpa_wph_goods_regular_product_detail_f" in sql
    assert "s.saleable_stock AS on_sale_units" in sql
    assert "json_data" not in sql
    assert "COALESCE(v.style_no, s.source_style)" in sql
    assert params == ("2026-11-29", "A")
