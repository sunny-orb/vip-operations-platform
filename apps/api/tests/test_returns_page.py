import asyncio
from decimal import Decimal

import httpx
from fastapi import FastAPI

from app.operations_source import Dataset
from app.returns_page import returns_router


def Source(status="ready", rows=()):
    return Dataset(status, rows)


def make_client(**sources):
    app = FastAPI()
    app.include_router(returns_router(lambda name, _scope=None: sources.get(name, Source("awaiting_source"))))

    def get(path, *, params):
        async def request():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.get(path, params=params)

        return asyncio.run(request())

    return get


def sale(day, style, barcode, sales, rejected, **other):
    return {
        "business_date": day, "style_no": style, "barcode": barcode, "shop_id": "shop",
        "sales_units": sales, "rejection_units": rejected, **other,
    }


def reason(primary, secondary, units, **other):
    return {
        "style_no": "A", "start_date": "2026-11-03", "end_date": "2026-11-04",
        "reason_l1": primary, "reason_l2": secondary, "units": units, **other,
    }


PERIOD = {"start_date": "2026-11-03", "end_date": "2026-11-04"}


def test_returns_separates_periods_and_uses_source_amount_denominator():
    current = sale("2026-11-03", "A", "sku-1", 10, 4, rejection_amount="30", rejection_sales_amount="90")
    get = make_client(sales=Source(rows=(
        current, current,
        sale("2026-11-04", "A", "sku-2", 10, 3, rejection_amount="20", rejection_sales_amount="110"),
        sale("2026-11-04", "B", "sku-3", 10, 3, rejection_amount=0, sales_amount=200),
        sale("2026-11-02", "A", "sku-1", 10, 1),
    )))

    response = get("/api/v1/returns", params=PERIOD)

    assert response.status_code == 200
    data = response.json()
    assert data["current"]["summary"]["over_threshold_products"] == 1
    assert data["current"]["summary"]["rejection_units"] == 10
    assert Decimal(data["current"]["summary"]["highest_rejection_rate"]) == Decimal("0.35")
    assert data["comparison"]["start_date"] == "2026-11-01"
    assert data["comparison"]["end_date"] == "2026-11-02"
    assert data["comparison"]["summary"]["rejection_units"] == 1
    assert [row["style_no"] for row in data["rows"]] == ["A", "B"]
    first, second = data["rows"]
    assert Decimal(first["current"]["rejection_amount_rate"]) == Decimal("0.25")
    assert Decimal(first["comparison"]["rejection_rate"]) == Decimal("0.1")
    assert first["risk"] == "above_threshold"
    assert second["current"]["rejection_amount_rate"] is None
    assert second["risk"] == "within_threshold"
    assert second["comparison"] is None


def test_missing_comparison_preserves_current_and_reasons_are_read_separately():
    get = make_client(
        sales=Source(rows=(sale("2026-11-04", "A", "sku-1", 10, 4),)),
        return_reasons=Source("unavailable"),
    )
    data = get("/api/v1/returns", params=PERIOD).json()
    assert data["current"]["status"] == "ready"
    assert data["comparison"]["status"] == "empty"
    assert data["rows"][0]["current"]["rejection_units"] == 4
    reasons = get("/api/v1/returns/A/reasons", params=PERIOD).json()
    assert reasons["status"] == "unavailable"
    assert reasons["groups"] == []


def test_reason_subtotals_and_other_windows_do_not_double_count():
    get = make_client(
        sales=Source(rows=(sale("2026-11-04", "A", "sku-1", 20, 5),)),
        return_reasons=Source(rows=(
            reason("尺码", None, 4, amount="23"),
            reason("尺码", "偏小", 3, amount="18"),
            reason("尺码", "偏大", 1, amount="5"),
            reason("尺码", "偏大", 1, amount="5"),
            reason("尺码", "偏小", 98, start_date="2026-11-01"),
        )),
    )
    data = get("/api/v1/returns/A/reasons", params=PERIOD).json()

    assert data["status"] == "ready"
    assert data["coverage"] == "partial"
    assert data["reported_units"] == 4
    assert data["rejection_units"] == 5
    assert len(data["groups"]) == 1
    group = data["groups"][0]
    assert group["units"] == 4
    assert Decimal(group["share"]) == Decimal("0.8")
    assert Decimal(group["rejection_rate"]) == Decimal("0.2")
    assert [row["label"] for row in group["children"]] == ["偏小", "偏大"]


def test_conflicting_comparison_rows_leave_current_usable():
    get = make_client(sales=Source(rows=(
        sale("2026-11-04", "A", "sku-1", 10, 3),
        sale("2026-11-02", "A", "sku-1", 10, 1),
        sale("2026-11-02", "A", "sku-1", 10, 2),
    )))
    data = get("/api/v1/returns", params=PERIOD).json()
    assert data["current"]["status"] == "ready"
    assert data["comparison"]["status"] == "unavailable"
    assert data["rows"][0]["comparison"] is None


def test_bad_comparison_dates_and_threshold_are_rejected():
    get = make_client()
    assert get("/api/v1/returns", params={**PERIOD, "comparison_start_date": "2026-11-01"}).status_code == 422
    assert get("/api/v1/returns", params={**PERIOD, "threshold": "1.5"}).status_code == 422
    assert get("/api/v1/returns/A/reasons", params={
        "start_date": "2026-11-05", "end_date": "2026-11-04",
    }).status_code == 422


def test_zero_rejects_are_visible_and_zero_sales_leave_rate_undefined():
    get = make_client(sales=Source(rows=(
        sale("2026-11-04", "A", "sku-1", 10, 0, rejection_amount=0, rejection_sales_amount=100),
        sale("2026-11-04", "B", "sku-2", 0, 0),
    )))
    first, second = get("/api/v1/returns", params=PERIOD).json()["rows"]

    assert first["current"]["rejection_units"] == 0
    assert Decimal(first["current"]["rejection_rate"]) == 0
    assert Decimal(first["current"]["rejection_amount_rate"]) == 0
    assert second["current"]["sales_units"] == 0
    assert second["current"]["rejection_rate"] is None


def test_reason_details_remain_available_without_sales_summary():
    get = make_client(return_reasons=Source(rows=(reason("尺码", "偏小", 2, amount="7.75"),)))

    data = get("/api/v1/returns/A/reasons", params=PERIOD).json()

    assert data["status"] == "ready" and data["coverage"] == "unknown"
    assert data["rejection_units"] is None
    assert data["groups"][0]["children"] == [{
        "label": "偏小", "units": 2, "amount": "7.75", "share": None, "rejection_rate": None,
    }]


def test_bwd_reasons_use_the_total_from_the_same_window():
    source = Dataset("ready", (
        reason("全部原因", "全部原因", 4, amount="23", sales_units=20, granularity="natural_week"),
        reason("尺码", "偏小", 3, amount="18", granularity="natural_week"),
        reason("其它", None, 1, amount="5", granularity="natural_week"),
    ), scoped=True)
    get = make_client(return_reasons=source, sales=Source(rows=(sale("2026-11-03", "A", "1", 200, 17),)))
    data = get("/api/v1/returns/A/reasons", params=PERIOD).json()
    assert data["status"] == "ready" and data["coverage"] == "complete"
    assert data["rejection_units"] == data["reported_units"] == 4
    assert [item["label"] for item in data["groups"]] == ["尺码", "其它"]
    assert Decimal(data["groups"][0]["share"]) == Decimal("0.75")
    assert Decimal(data["groups"][0]["rejection_rate"]) == Decimal("0.15")
