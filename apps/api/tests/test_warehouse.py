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
