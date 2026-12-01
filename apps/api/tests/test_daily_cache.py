import asyncio
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from threading import Event
from time import monotonic, sleep

import pytest

from app.daily_table import DailyCache, DailyRow, SHANGHAI, run_daily_sync


def test_expired_snapshot_stays_available_and_concurrent_reads_share_the_refresh(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.daily_table.monotonic", lambda: clock[0])
    rows = [
        (DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("10")),),
        (DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("25")),),
    ]
    started, release = Event(), Event()
    calls = []

    def source():
        calls.append(1)
        if len(calls) == 2:
            started.set()
            if not release.wait(3):
                raise TimeoutError
        return rows[len(calls) - 1]

    cache = DailyCache(source)
    initial = cache.read()
    assert cache.read() == initial
    assert len(calls) == 1

    clock[0] += 901
    try:
        assert cache.read().status == "refreshing"
        assert started.wait(3)
        overlapping = cache.read()
        assert overlapping.status == "refreshing"
        assert overlapping.snapshot == initial.snapshot
        assert len(calls) == 2
    finally:
        release.set()

    deadline = monotonic() + 3
    while (updated := cache.read()).status == "refreshing" and monotonic() < deadline:
        sleep(0.01)
    assert updated.status == "current"
    assert updated.snapshot.rows[0].sales_amount == Decimal("25")
    assert len(calls) == 2


def test_duplicate_business_days_do_not_replace_the_good_snapshot():
    valid = DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("10"))
    inconsistent = DailyRow(business_date=date(2026, 11, 26), sales_amount=Decimal("999"))
    results = iter(((valid,), (valid, inconsistent)))
    cache = DailyCache(lambda: next(results))

    original = cache.read()
    updated = cache.read(refresh=True)

    assert updated.status == "stale"
    assert updated.snapshot == original.snapshot


def test_daily_timer_retries_until_success_and_retries_again_next_day(monkeypatch):
    now = datetime(2026, 11, 30, 8, 10, tzinfo=SHANGHAI)
    attempts = []
    waits = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return now.astimezone(tz)

    def source():
        attempts.append(now.strftime("%d %H:%M"))
        if len(attempts) != 3:
            raise TimeoutError
        return (DailyRow(business_date=date(2026, 11, 29)),)

    async def wait(seconds):
        nonlocal now
        waits.append(seconds)
        if len(waits) == 4:
            raise asyncio.CancelledError
        now += timedelta(seconds=seconds)

    monkeypatch.setattr("app.daily_table.datetime", Clock)
    monkeypatch.setattr("app.daily_table.asyncio.sleep", wait)
    cache = DailyCache(source)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run_daily_sync(cache, time(8, 10)))

    assert attempts == ["30 08:10", "30 08:15", "30 08:20", "01 08:10"]
    assert waits == [300, 300, 85800, 300]
    assert cache.peek().status == "stale"
    assert cache.peek().snapshot.rows[0].business_date == date(2026, 11, 29)
