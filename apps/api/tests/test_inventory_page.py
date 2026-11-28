from decimal import Decimal
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.inventory_page import inventory_router


def dataset(*rows, status="ready", snapshot_at=None):
    return SimpleNamespace(status=status, rows=rows, snapshot_at=snapshot_at)


def client(**sources):
    app = FastAPI()
    app.include_router(inventory_router(lambda name, _scope=None: sources.get(name, dataset(status="awaiting_source"))))
    return TestClient(app)


def stock(day, barcode, code, quantity, **extra):
    return {
        "snapshot_date": day, "style_no": "TEST01", "barcode": barcode,
        "warehouse_code": code, "quantity": quantity, **extra,
    }


def replenishment(batch, barcode, sales, available, suggested):
    return {
        "batch_at": batch, "style_no": "TEST01", "barcode": barcode,
        "recent_7d_sales": sales, "replenishable_units": available, "suggested_quantity": suggested,
    }


def test_inventory_aligns_latest_snapshots_and_aggregates_barcode_results():
    api = client(
        stock=dataset(
            stock("2026-11-25", "0001", "10073743", 99),
            stock("2026-11-26", "0001", "10073743", 1, include_in_total=True),
            stock("2026-11-26", "0001", "main", 10, include_in_total=True),
            stock("2026-11-26", "0002", "10073743", 0, include_in_total=True),
            stock("2026-11-26", "0002", "main", 6, include_in_total=True),
        ),
        product_status=dataset(
            {"snapshot_date": "2026-11-26", "style_no": "TEST01", "barcode": "0001", "on_sale_units": 3},
            {"snapshot_date": "2026-11-26", "style_no": "TEST01", "barcode": "0002", "on_sale_units": 0},
        ),
        replenishment=dataset(
            replenishment("2026-11-25T09:00:00+08:00", "0001", 21, 9, 99),
            replenishment("2026-11-26T09:00:00+08:00", "0001", 7, 8, 4),
            replenishment("2026-11-26T09:00:00+08:00", "0002", 0, 4, 0),
        ),
    )
    response = api.get("/api/v1/inventory", params={"search": "0002"})
    assert response.status_code == 200
    result = response.json()
    assert result["sources"]["stock"]["business_date"] == "2026-11-26"
    assert result["sources"]["replenishment"]["batch_at"] == "2026-11-26T09:00:00+08:00"
    row = result["rows"][0]
    assert row["style_no"] == "TEST01"
    assert row["sku_count"] == 2
    assert row["total_stock"] == 17
    assert row["vip_stock"] == 1
    assert row["on_sale_units"] == 3
    assert row["replenishable_units"] == 12
    assert row["recent_7d_sales"] == 7
    assert Decimal(row["safety_stock"]) == Decimal(5)
    assert row["suggested_quantity"] == 4
    assert row["transfer_check"] is True
    details = api.get("/api/v1/inventory/TEST01").json()
    assert [row["barcode"] for row in details["rows"]] == ["0001", "0002"]
    assert details["rows"][1]["vip_stock"] == details["rows"][1]["suggested_quantity"] == 0
    last_page = api.get("/api/v1/inventory/TEST01", params={"page": 9, "page_size": 1}).json()
    assert last_page["page"] == 2
    assert last_page["rows"][0]["barcode"] == "0002"


def test_stock_is_available_while_replenishment_unavailable_and_company_scope_is_pending():
    api = client(
        stock=dataset(stock("2026-11-26", "0001", "10073743", 0)),
        replenishment=dataset(status="unavailable"),
    )
    result = api.get("/api/v1/inventory").json()
    assert result["sources"]["stock"]["status"] == "ready"
    assert result["sources"]["replenishment"]["status"] == "unavailable"
    assert result["rows"][0]["vip_stock"] == 0
    assert result["rows"][0]["total_stock"] is None
    for metric in ["recent_7d_sales", "safety_stock", "suggested_quantity", "transfer_check"]:
        assert result["rows"][0][metric] is None


def test_disagreeing_dates_keep_values_and_suppress_joint_transfer_hint():
    api = client(
        stock=dataset(stock("2026-11-25", "0001", "10073743", 1)),
        replenishment=dataset(replenishment("2026-11-26T01:00:00Z", "0001", 14, 9, 2)),
    )
    result = api.get("/api/v1/inventory", params={"safety_days": 7}).json()
    assert result["sources"]["stock"]["business_date"] == "2026-11-25"
    assert result["sources"]["replenishment"]["business_date"] == "2026-11-26"
    assert Decimal(result["rows"][0]["safety_stock"]) == 14
    assert result["rows"][0]["suggested_quantity"] == 2
    assert result["rows"][0]["transfer_check"] is None
    as_of = api.get("/api/v1/inventory", params={"as_of": "2026-11-25"}).json()
    assert as_of["sources"]["replenishment"]["status"] == "empty"
    assert as_of["rows"][0]["vip_stock"] == 1
    assert as_of["rows"][0]["suggested_quantity"] is None
    assert api.get("/api/v1/inventory", params={"safety_days": 0}).status_code == 422


def test_total_requires_every_approved_warehouse_unless_official_total_is_supplied():
    api = client(stock=dataset(
        stock("2026-11-26", "0001", "10073743", 1, include_in_total=True),
        stock("2026-11-26", "0001", "main", 5, include_in_total=True),
        stock("2026-11-26", "0002", "10073743", 2, include_in_total=True),
        stock("2026-11-26", "0003", "company_total", 7),
        stock("2026-11-26", "0003", "10073743", 4, include_in_total=True),
    ))
    result = api.get("/api/v1/inventory/TEST01").json()["rows"]
    assert [row["total_stock"] for row in result] == [6, None, 7]
    assert api.get("/api/v1/inventory").json()["rows"][0]["total_stock"] is None
