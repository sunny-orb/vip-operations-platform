import asyncio
from datetime import datetime, time, timedelta

import pytest

from app import scheduled_operations
from app.daily_table import SHANGHAI
from app.operations_source import Dataset, OperationsSource, WarehouseScope
from app.scheduled_operations import ScheduledOperationsSource, SyncRule


def test_scheduled_dimensions_only_read_during_sync_and_keep_last_success():
    attempts = []

    def source(name, scope):
        attempts.append(name)
        if len(attempts) == 1:
            return Dataset("ready", ({"style_no": "TEST01"},))
        return Dataset("unavailable")

    read = ScheduledOperationsSource(source, {"categories": SyncRule(time(8, 0))})
    assert read("categories").status == "unavailable"
    assert not attempts
    read.refresh("categories")
    original = read.sync_state("categories")
    assert original.status == "current"
    assert original.dataset.business_date is None
    read.refresh("categories")
    failed = read.sync_state("categories")
    assert failed.status == "stale" and failed.fetched_at == original.fetched_at
    assert read("categories").rows == original.dataset.rows
    assert len(attempts) == 2


def test_sales_and_stock_reuse_scheduled_data_for_covered_queries():
    today = datetime.now(SHANGHAI).date()
    yesterday = today - timedelta(days=1)
    calls = []
    rows = ({"business_date": yesterday.isoformat(), "style_no": "A"}, {"business_date": today.isoformat(), "style_no": "B"})
    stock_rows = ({"snapshot_date": yesterday.isoformat(), "style_no": "A"}, {"snapshot_date": yesterday.isoformat(), "style_no": "B"})

    def warehouse(name, scope):
        calls.append((name, scope))
        if name == "stock":
            return Dataset("ready", stock_rows, business_date=yesterday)
        return Dataset("ready", rows, unmatched_rows=3, scoped=True,
                       business_date=today, unmatched_by_day=((yesterday, 1), (today, 2)))

    read = ScheduledOperationsSource(OperationsSource(warehouse=warehouse), {
        "sales": SyncRule(time(10, 40)), "stock": SyncRule(time(10, 50)),
    })
    read.refresh("sales")
    read.refresh("stock")
    recent = read("sales", WarehouseScope(periods=((yesterday, yesterday),)))
    assert recent.rows == rows[:1]
    assert recent.unmatched_rows == 1
    detail = read("sales", WarehouseScope(periods=((today, today),), style_no="B"))
    assert detail.rows == rows[1:] and detail.unmatched_rows == 0
    assert read("stock", WarehouseScope(as_of=yesterday, style_no="A")).rows == stock_rows[:1]
    assert len(calls) == 2
    older = today - timedelta(days=100)
    read("sales", WarehouseScope(periods=((older, older),)))
    read("stock", WarehouseScope(as_of=older))
    assert len(calls) == 4


def test_second_daily_sync_rolls_over_after_afternoon_run():
    rule = SyncRule(time(10, 10), afternoon=time(16, 10))
    morning = datetime(2026, 11, 30, 10, 10, tzinfo=SHANGHAI)
    afternoon = morning.replace(hour=16)
    assert rule.next_at(morning).isoformat() == "2026-11-30T16:10:00+08:00"
    assert rule.next_at(afternoon).isoformat() == "2026-12-01T10:10:00+08:00"


def test_recent_rejection_windows_are_served_from_the_scheduled_read():
    today = datetime.now(SHANGHAI).date()
    day = today - timedelta(days=1)
    rows = (
        {"style_no": "A", "start_date": day.isoformat(), "end_date": day.isoformat()},
        {"style_no": "B", "start_date": day.isoformat(), "end_date": day.isoformat()},
    )
    calls = []

    def source(name, scope):
        calls.append(scope)
        return Dataset("ready", rows, business_date=day)

    read = ScheduledOperationsSource(source, {"return_reasons": SyncRule(time(10, 10))})
    read.refresh("return_reasons")
    result = read("return_reasons", WarehouseScope(periods=((day, day),), style_no="A"))
    assert result.scoped and result.rows == rows[:1]
    assert len(calls) == 1 and calls[0].periods


def test_operating_schedule_is_daily_with_upstream_delay(monkeypatch):
    source_ids = {"categories", "owners", "stock", "sales", "product_status", "return_reasons"}
    source = OperationsSource()
    monkeypatch.setattr(source, "configured_source_ids", lambda: source_ids)
    monkeypatch.setattr(scheduled_operations, "configured_operations_source", lambda: source)
    monkeypatch.setenv("VIP_OPERATIONS_SYNC", "1")
    monkeypatch.delenv("VIP_STOCK_SYNC_TIME", raising=False)
    monkeypatch.delenv("VIP_SALES_SYNC_TIME", raising=False)
    read = scheduled_operations.configured_scheduled_operations()
    now = datetime(2026, 11, 30, 8, 30, tzinfo=SHANGHAI)
    assert {name: rule.next_at(now).strftime("%d %H:%M") for name, rule in read.rules.items()} == {
        "categories": "01 08:00",
        "owners": "01 08:05",
        "stock": "01 08:20",
        "sales": "30 09:10",
        "product_status": "30 10:10",
        "return_reasons": "30 10:10",
    }
    noon = now.replace(hour=12)
    assert read.rules["product_status"].next_at(noon).time() == time(16, 10)
    assert read.rules["return_reasons"].next_at(noon).time() == time(16, 10)


def test_failed_source_retries_without_postponing_the_healthy_source(monkeypatch):
    now = datetime(2026, 11, 30, 8, 0, tzinfo=SHANGHAI)
    attempts = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return now.astimezone(tz)

    def source(name, scope):
        attempts.append((name, now.strftime("%d %H:%M")))
        category_attempts = sum(name == "categories" for name, _ in attempts)
        if name == "categories" and category_attempts != 3:
            return Dataset("unavailable")
        return Dataset("ready")

    async def wait(seconds):
        nonlocal now
        if len(attempts) == 6:
            raise asyncio.CancelledError
        now += timedelta(seconds=seconds)

    monkeypatch.setattr(scheduled_operations, "datetime", Clock)
    monkeypatch.setattr(scheduled_operations.asyncio, "sleep", wait)
    read = ScheduledOperationsSource(source, {"categories": SyncRule(time(8)), "owners": SyncRule(time(8, 3))})
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(read.run())

    assert attempts == [
        ("categories", "30 08:00"), ("owners", "30 08:00"),
        ("owners", "30 08:03"), ("categories", "30 08:05"),
        ("categories", "30 08:10"), ("categories", "01 08:00"),
    ]
