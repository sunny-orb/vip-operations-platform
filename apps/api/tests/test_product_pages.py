from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.operations_source import Dataset
from app.product_pages import product_router


PERIOD = {"start_date": "2026-11-01", "end_date": "2026-11-30"}


def client(sources):
    app = FastAPI()
    app.include_router(product_router(lambda name, _scope=None: sources.get(name, Dataset("awaiting_source", ()))))
    return TestClient(app)


def test_category_uses_top20_union_new_styles_once_and_keeps_unclassified():
    sales = [
        {"business_date": "2026-11-20", "style_no": f"A{rank:02d}", "barcode": str(rank),
         "sales_amount": str(30 - rank), "sales_units": 1}
        for rank in range(1, 23)
    ]
    products = (
        {"style_no": "A01", "listing_date": "2026-11-01"},
        {"style_no": "A21", "listing_date": "2026-10-31"},
        {"style_no": "A22", "listing_date": "2026-10-30"},
    )
    categories = ({"style_no": "A01", "category_l1": "童装", "category_l2": "卫衣"},)
    http = client({"sales": Dataset("ready", tuple(sales)), "products": Dataset("ready", products),
                   "categories": Dataset("ready", categories)})
    response = http.get("/api/v1/categories", params=PERIOD)
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["style_count"] == 21
    assert body["summary"]["sales_amount"] == "399"
    outer = next(item for item in body["categories"] if item["name"] == "童装")
    assert outer["style_count"] == 1
    assert outer["children"][0]["name"] == "卫衣"
    assert outer["top_products"][0]["style_no"] == "A01"
    assert any(item["name"] == "未归类" for item in body["categories"])


def test_feishu_metadata_can_display_without_manufactured_sales():
    http = client({
        "categories": Dataset("ready", ({"style_no": "K63066", "category_l1": "童鞋", "category_l2": "运动鞋"},)),
        "owners": Dataset("ready", ({"style_no": "K63066", "owner": "样例负责人"},)),
    })
    body = http.get("/api/v1/products", params={**PERIOD, "q": "k63066"}).json()
    assert body["sources"]["sales"] == "awaiting_source"
    assert body["products"][0]["category_l1"] == "童鞋"
    assert body["products"][0]["owner"] == "样例负责人"
    assert body["products"][0]["sales_amount"] is None
    assert body["products"][0]["top20"] is None


def test_details_aggregate_barcodes_and_join_traffic_only_for_exact_window():
    rows = tuple({
        "style_no": "K63066", "business_date": day, "barcode": barcode,
        "sales_amount": amount, "sales_units": units, "rejection_units": rejected,
    } for day, barcode, amount, units, rejected in (
        ("2026-11-10", "111", "100", 5, 1), ("2026-11-10", "222", "200", 5, 0),
        ("2025-11-10", "111", "150", 7, 0),
    ))
    http = client({
        "sales": Dataset("ready", rows),
        "product_traffic": Dataset("ready", ({"style_no": "K63066", **PERIOD,
            "page_uv": 30, "conversion_rate": "0.06"},)),
        "stock": Dataset("ready", ({"style_no": "K63066", "snapshot_date": "2026-11-29",
            "barcode": "111", "warehouse_code": "10073743", "quantity": 0},)),
    })
    body = http.get("/api/v1/products/K63066", params=PERIOD).json()
    assert body["product"]["sales_amount"] == "300"
    assert body["product"]["sales_yoy"] == "1"
    assert body["product"]["rejection_rate"] == "0.1"
    assert body["traffic"]["page_uv"] == "30"
    assert body["traffic"]["uv_value"] == "10"
    assert body["inventory"]["vip_warehouse_units"] == "0"
    other = http.get("/api/v1/products/K63066", params={**PERIOD, "start_date": "2026-11-09"}).json()
    assert other["traffic"]["page_uv"] is None
