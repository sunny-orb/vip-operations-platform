import asyncio
from datetime import date
from decimal import Decimal

import httpx

from app.daily_table import DailyRow
from app.main import create_app

def get(path: str, params: dict[str, str] | None = None, *, app=None) -> httpx.Response:
    if app is None:
        app = create_app()

    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, params=params)

    return asyncio.run(request())


def test_health_endpoint_is_available():
    response = get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cockpit_marks_unconnected_data_as_missing():
    response = get(
        "/api/v1/cockpit",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "awaiting_source",
        "start_date": "2026-01-01",
        "end_date": "2026-01-02",
        "summary": None,
        "daily": [],
        "comparison": None,
        "monthly_comparison": [],
        "latest_business_date": None,
        "fetched_at": None,
        "refresh_status": None,
    }


def test_cockpit_rejects_reversed_date_range():
    response = get(
        "/api/v1/cockpit",
        params={"start_date": "2026-01-02", "end_date": "2026-01-01"},
    )

    assert response.status_code == 422


def test_cockpit_returns_single_day_metrics_and_a_matching_trend_point():
    rows = (
        DailyRow(business_date=date(2025, 11, 26), sales_amount=Decimal("40")),
        DailyRow(
            business_date=date(2026, 11, 26), sales_amount=Decimal("60.50"), sales_units=12,
            customers=10, conversion_rate=Decimal("0.0325"), average_order_value=Decimal("6.05"),
            net_sales_amount=Decimal("55.70"), net_sales_units=11, rejection_units=1,
            rejection_rate=Decimal("0.0833"), otd_spend=Decimal("1.25"), otd_output=Decimal("9.40"),
        ),
    )
    app = create_app(lambda: rows)
    response = get("/api/v1/cockpit", {"start_date": "2026-11-26", "end_date": "2026-11-26"}, app=app)

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["summary"] == {
        "sales_amount": "60.50", "sales_units": 12, "customers": 10,
        "conversion_rate": "0.0325", "average_order_value": "6.05",
        "net_sales_amount": "55.70", "net_sales_units": 11, "rejection_units": 1,
        "rejection_rate": "0.0833", "otd_spend": "1.25", "otd_output": "9.40",
    }
    assert data["daily"] == [{"business_date": "2026-11-26", **data["summary"]}]
    assert data["comparison"]["sales_yoy"] == "0.5125"


def test_multi_day_query_keeps_unverified_customer_metrics_empty_and_aligns_yoy():
    rows = (
        DailyRow(business_date=date(2025, 11, 25), sales_amount=Decimal("30")),
        DailyRow(business_date=date(2025, 11, 26), sales_amount=Decimal("20")),
        DailyRow(business_date=date(2025, 11, 27), sales_amount=Decimal("90")),
        DailyRow(business_date=date(2026, 11, 25), sales_amount=Decimal("50"), sales_units=10, rejection_units=2, customers=8),
        DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("25"), sales_units=15, rejection_units=3, customers=10),
    )
    app = create_app(lambda: rows)
    response = get("/api/v1/cockpit", {"start_date": "2026-11-25", "end_date": "2026-11-28"}, app=app)

    data = response.json()
    assert data["summary"]["sales_amount"] == "75"
    assert data["summary"]["rejection_rate"] == "0.2"
    assert data["summary"]["customers"] is None
    assert data["summary"]["conversion_rate"] is None
    assert data["summary"]["average_order_value"] is None
    assert data["comparison"]["end_date"] == "2025-11-26"
    assert data["comparison"]["sales_yoy"] == "0.5"


def test_refresh_failure_preserves_last_good_values_and_empty_range_stays_empty():
    rows = [(DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("60")),)]

    def source():
        return rows.pop()

    app = create_app(source)
    params = {"start_date": "2026-11-26", "end_date": "2026-11-26"}
    first = get("/api/v1/cockpit", params, app=app).json()
    cached = get("/api/v1/cockpit", params, app=app).json()
    fallback = get("/api/v1/cockpit", {**params, "refresh": "true"}, app=app).json()
    empty = get("/api/v1/cockpit", {"start_date": "2026-11-28", "end_date": "2026-11-28"}, app=app).json()

    assert first["refresh_status"] == cached["refresh_status"] == "current"
    assert fallback["refresh_status"] == "stale"
    assert fallback["fetched_at"] == first["fetched_at"]
    assert fallback["summary"]["sales_amount"] == "60"
    assert empty["status"] == "empty" and empty["summary"] is None


def test_monthly_comparison_stops_both_years_at_the_same_business_day():
    rows = (
        DailyRow(business_date=date(2025, 1, 1), sales_amount=Decimal("25")),
        DailyRow(business_date=date(2025, 1, 2), sales_amount=Decimal("15")),
        DailyRow(business_date=date(2025, 1, 3), sales_amount=Decimal("1000")),
        DailyRow(business_date=date(2026, 1, 1), sales_amount=Decimal("30")),
        DailyRow(business_date=date(2026, 1, 2), sales_amount=Decimal("20")),
    )
    app = create_app(lambda: rows)
    data = get("/api/v1/cockpit", {"start_date": "2026-01-02", "end_date": "2026-01-04"}, app=app).json()

    assert data["monthly_comparison"] == [{
        "month": "2026-01", "end_date": "2026-01-02", "sales_amount": "50",
        "previous_sales_amount": "40", "sales_yoy": "0.25",
    }]
