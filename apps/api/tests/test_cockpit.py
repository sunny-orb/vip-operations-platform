import asyncio
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from app.daily_table import DailyRow, SHANGHAI
from app.main import create_app
from app.operations_source import Dataset, OperationsSource
from app.scheduled_operations import ScheduledOperationsSource, SyncRule


@pytest.fixture(autouse=True)
def configure_login(monkeypatch, tmp_path):
    monkeypatch.setenv("VIP_APP_ID", "cli_test")
    monkeypatch.setenv("VIP_APP_SECRET", "test-secret")
    monkeypatch.setenv("VIP_REDIRECT_URI", "http://127.0.0.1:5174/api/v1/auth/feishu/callback")
    monkeypatch.setenv("VIP_AUTH_DB_PATH", str(tmp_path / "auth.sqlite3"))


def login_cookies(app):
    auth = app.state.auth
    token = auth.store.create_session({"open_id": "ou_test", "tenant_key": "test", "name": "测试", "avatar_url": ""}, 259200)
    return {auth.session_cookie: token}


def get(path: str, params: dict[str, str] | None = None, *, app=None) -> httpx.Response:
    if app is None:
        app = create_app()

    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=login_cookies(app)) as client:
            return await client.get(path, params=params)

    return asyncio.run(request())


def test_health_endpoint_is_available():
    response = get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_data_status_lists_each_committed_source_without_reading_upstream():
    def unexpected_read(*args):
        raise AssertionError("Opening data status must not read upstream")

    operations = OperationsSource(base_token="mock", category_table="categories", warehouse=unexpected_read)
    response = get("/api/v1/data-status", app=create_app(unexpected_read, operations))
    assert response.status_code == 200
    sources = response.json()["sources"]
    by_id = {row["id"]: row for row in sources}
    assert len(sources) == len(by_id) == 8
    assert set(by_id) == {"daily", "categories", "owners", "sales", "stock", "product_status", "return_reasons", "replenishment"}
    assert by_id["categories"]["status"] == by_id["sales"]["status"] == "configured"
    assert by_id["replenishment"]["status"] == "awaiting_source"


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
        "next_sync_at": None,
        "product_status": None,
    }


def test_scheduled_cockpit_reuses_the_snapshot_even_when_the_page_refreshes():
    started, release = Event(), Event()
    calls = []

    def source():
        calls.append(1)
        started.set()
        if not release.wait(3):
            raise TimeoutError
        return (DailyRow(business_date=date(2026, 11, 29), sales_amount=Decimal("75")),)

    params = {"start_date": "2026-11-29", "end_date": "2026-11-29"}
    app = create_app(source, daily_sync_at=time(10, 30))
    with TestClient(app, cookies=login_cookies(app)) as client:
        assert started.wait(2)
        try:
            waiting = client.get("/api/v1/cockpit", params=params).json()
            assert waiting["refresh_status"] == "refreshing"
            next_run = datetime.fromisoformat(waiting["next_sync_at"])
            assert next_run.timetz().replace(tzinfo=None) == time(10, 30)
            assert next_run.utcoffset().total_seconds() == 8 * 3600
        finally:
            release.set()

        deadline = monotonic() + 3
        while (result := client.get("/api/v1/cockpit", params=params).json())["refresh_status"] == "refreshing" and monotonic() < deadline:
            sleep(0.01)
        assert result["latest_business_date"] == "2026-11-29"
        assert result["fetched_at"] is not None
        daily = client.get("/api/v1/data-status").json()["sources"][0]
        assert daily["business_date"] == result["latest_business_date"]
        assert daily["fetched_at"] == result["fetched_at"]
        assert daily["next_sync_at"] == result["next_sync_at"]
        assert daily["status"] == "current"
        clicked = client.get("/api/v1/cockpit", params={**params, "refresh": "true"}).json()
        assert clicked["fetched_at"] == result["fetched_at"]
        assert len(calls) == 1


def test_daily_sync_rolls_over_at_beijing_time():
    from app.daily_table import next_daily_sync

    at = time(10, 30)
    before = datetime(2026, 11, 30, 2, 29, tzinfo=timezone.utc)
    after = datetime(2026, 11, 30, 2, 30, tzinfo=timezone.utc)
    assert next_daily_sync(before, at).isoformat() == "2026-11-30T10:30:00+08:00"
    assert next_daily_sync(after, at).isoformat() == "2026-12-01T10:30:00+08:00"


def test_cockpit_reads_product_status_and_counts_each_sku_and_product_once():
    day = date(2026, 11, 28)
    snapshot = {"snapshot_date": day.isoformat(), "style_no": "K01"}
    source = Dataset("ready", (
        {**snapshot, "barcode": "001", "product_id": "10", "product_status": "商品部分上线", "on_sale_units": 3},
        {**snapshot, "barcode": "002", "product_id": "10", "product_status": "商品部分上线", "on_sale_units": 0},
        {**snapshot, "barcode": "003", "product_id": "20", "product_status": "商品下线", "on_sale_units": 0},
    ), business_date=day)
    app = create_app(lambda: (DailyRow(business_date=day),), lambda name, scope=None: source)
    response = get("/api/v1/cockpit", {"start_date": day.isoformat(), "end_date": day.isoformat()}, app=app)
    assert response.json()["product_status"] == {
        "business_date": "2026-11-28", "on_sale_units": 3, "sku_count": 3, "listed_product_count": 1,
    }


def test_rejection_source_exposes_raw_date_and_keeps_unconfirmed_metrics_unpublished():
    raw_date = date(2026, 11, 26)
    read = ScheduledOperationsSource(
        lambda *_: Dataset("awaiting_source", business_date=raw_date),
        {"return_reasons": SyncRule(time(10, 25), afternoon=time(16, 25))},
    )
    read.refresh("return_reasons")
    app = create_app(operations_source=read)
    sources = get("/api/v1/data-status", app=app).json()["sources"]
    status = next(item for item in sources if item["id"] == "return_reasons")
    assert status["status"] == "awaiting_rules"
    assert status["business_date"] == "2026-11-26"
    assert status["fetched_at"]
    assert read("return_reasons").status == "awaiting_source"
    assert datetime.fromisoformat(status["next_sync_at"]).astimezone(SHANGHAI).hour in (10, 16)
    reasons = get("/api/v1/returns/K01/reasons", {"start_date": raw_date.isoformat(), "end_date": raw_date.isoformat()}, app=app).json()
    assert reasons["status"] == "awaiting_rules" and reasons["groups"] == []


def test_data_status_reports_next_retry_for_both_schedulers():
    def failed_daily():
        raise TimeoutError

    regular_time = (datetime.now(SHANGHAI) + timedelta(hours=1)).time()
    read = ScheduledOperationsSource(lambda *_: Dataset("unavailable"), {"categories": SyncRule(regular_time)})
    app = create_app(failed_daily, read, daily_sync_at=regular_time)
    with TestClient(app, cookies=login_cookies(app)) as client:
        deadline = monotonic() + 3
        while True:
            sources = {row["id"]: row for row in client.get("/api/v1/data-status").json()["sources"]}
            now = datetime.now(SHANGHAI)
            waits = [
                (datetime.fromisoformat(sources[name]["next_sync_at"]) - now).total_seconds()
                for name in ("daily", "categories")
            ]
            if all(285 <= delay <= 300 for delay in waits) or monotonic() >= deadline:
                break
            sleep(0.01)

        assert all(285 <= delay <= 300 for delay in waits)
        assert sources["daily"]["status"] == sources["categories"]["status"] == "unavailable"
        cockpit = client.get("/api/v1/cockpit?start_date=2026-11-29&end_date=2026-11-29").json()
        assert cockpit["next_sync_at"] == sources["daily"]["next_sync_at"]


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
