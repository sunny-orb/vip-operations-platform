import asyncio
import json
import logging
import subprocess
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

SHANGHAI = ZoneInfo("Asia/Shanghai")
SYNC_RETRY_DELAY = timedelta(minutes=5)
logger = logging.getLogger(__name__)

COLUMNS = {
    "business_date": "日期",
    "sales_amount": "销售额",
    "sales_units": "销售量",
    "customers": "客户数",
    "conversion_rate": "支付转化率",
    "average_order_value": "客单价",
    "net_sales_amount": "销售额(不含拒退)",
    "net_sales_units": "销售量(不含拒退)",
    "rejection_units": "拒退件数",
    "rejection_rate": "拒退率",
    "otd_spend": "OTD推广花费",
    "otd_output": "OTD推广产出金额",
}


class Metrics(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    sales_amount: Decimal | None = None
    sales_units: int | None = None
    customers: int | None = None
    conversion_rate: Decimal | None = None
    average_order_value: Decimal | None = None
    net_sales_amount: Decimal | None = None
    net_sales_units: int | None = None
    rejection_units: int | None = None
    rejection_rate: Decimal | None = None
    otd_spend: Decimal | None = None
    otd_output: Decimal | None = None


class DailyRow(Metrics):
    business_date: date


def normalize_row(row: dict) -> DailyRow:
    raw_date = row[COLUMNS["business_date"]]
    if not isinstance(raw_date, str):
        raise ValueError("Invalid Feishu date")
    parsed = datetime.fromisoformat(raw_date)
    business_date = parsed.astimezone(SHANGHAI).date() if parsed.tzinfo else parsed.date()
    values = {}
    for name, column in COLUMNS.items():
        if name != "business_date":
            value = row.get(column)
            values[name] = None if value == "" else value
    return DailyRow(business_date=business_date, **values)


def read_feishu_rows(
    base_token: str, table_id: str, identity: str, columns: tuple[str, ...], *, sort: str | None = None,
) -> tuple[dict, ...]:
    args = [
        "lark-cli", "base", "+record-list", "--as", identity,
        "--base-token", base_token, "--table-id", table_id,
        "--format", "ndjson", "--limit", "2000",
    ]
    if sort:
        args.extend(("--sort-json", json.dumps([{"field": sort, "desc": False}], ensure_ascii=False)))
    for column in columns:
        args.extend(("--field-id", column))

    rows = []
    revision = None
    offset = 0
    deadline = monotonic() + 20
    with TemporaryDirectory(prefix="vip-feishu-table-") as temp_dir:
        while True:
            output = f"rows-{offset}.ndjson"
            result = subprocess.run(
                [*args, "--offset", str(offset), "--output", f"./{output}"],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                check=True,
                timeout=max(0.01, deadline - monotonic()),
            )
            manifest = json.loads(result.stdout)
            if not set(columns) <= set(manifest["columns"]):
                raise ValueError("Incomplete Feishu field projection")
            if offset and manifest["rev"] != revision:
                raise ValueError("Feishu table changed during collection")
            revision = manifest["rev"]
            with (Path(temp_dir) / output).open(encoding="utf-8") as records:
                page = [json.loads(line, parse_float=Decimal) for line in records]
            if len(page) != manifest["records_count"]:
                raise ValueError("Incomplete Feishu page")
            rows.extend(page)
            if not manifest["has_more"]:
                return tuple(rows)
            if not page or manifest["next_offset"] != offset + len(page):
                raise ValueError("Invalid Feishu pagination")
            offset = manifest["next_offset"]


class FeishuDailyTable:
    def __init__(self, base_token: str, table_id: str, identity: Literal["user", "bot"]):
        self.base_token = base_token
        self.table_id = table_id
        self.identity = identity

    def __call__(self) -> tuple[DailyRow, ...]:
        rows = read_feishu_rows(self.base_token, self.table_id, self.identity, tuple(COLUMNS.values()), sort="日期")
        return tuple(map(normalize_row, rows))


@dataclass(frozen=True)
class Snapshot:
    rows: tuple[DailyRow, ...]
    fetched_at: datetime


RefreshStatus = Literal["current", "refreshing", "stale", "unavailable"]


@dataclass(frozen=True)
class CacheRead:
    snapshot: Snapshot | None
    status: RefreshStatus
    retry_at: datetime | None = None


class DailyCache:
    def __init__(self, source: Callable[[], tuple[DailyRow, ...]], ttl: float = 900):
        self._source = source
        self._ttl = ttl
        self._lock = Lock()
        self._next_refresh = 0.0
        self._latest = CacheRead(None, "unavailable")
        self._in_flight: Future[CacheRead] | None = None

    def read(self, *, refresh: bool = False) -> CacheRead:
        with self._lock:
            if not refresh and self._in_flight is None and monotonic() < self._next_refresh:
                return self._latest

            job = self._start_refresh_locked()

            if self._latest.snapshot is not None and not refresh:
                return CacheRead(self._latest.snapshot, "refreshing")

        return job.result()

    def peek(self) -> CacheRead:
        with self._lock:
            if self._in_flight is not None:
                return CacheRead(self._latest.snapshot, "refreshing")
            return self._latest

    def start_refresh(self) -> Future[CacheRead]:
        with self._lock:
            return self._start_refresh_locked()

    def _start_refresh_locked(self) -> Future[CacheRead]:
        if self._in_flight is None:
            self._in_flight = Future()
            Thread(target=self._load, args=(self._in_flight,), daemon=True).start()
        return self._in_flight

    def _load(self, job: Future[CacheRead]) -> None:
        try:
            rows = tuple(sorted(self._source(), key=lambda row: row.business_date))
            if not rows or len({row.business_date for row in rows}) != len(rows):
                raise ValueError("Daily source is empty or contains duplicate dates")
            snapshot = Snapshot(rows, datetime.now(SHANGHAI))
        except Exception as error:
            logger.warning("Feishu daily table refresh failed (%s)", type(error).__name__)
            with self._lock:
                previous = self._latest.snapshot
                retry_at = datetime.now(SHANGHAI) + SYNC_RETRY_DELAY
                self._finish(job, CacheRead(previous, "stale" if previous else "unavailable", retry_at), 30)
        else:
            with self._lock:
                self._finish(job, CacheRead(snapshot, "current"), self._ttl)

    def _finish(self, job: Future[CacheRead], result: CacheRead, delay: float) -> None:
        self._latest = result
        self._next_refresh = monotonic() + delay
        self._in_flight = None
        job.set_result(result)


def next_daily_sync(now: datetime, at: time) -> datetime:
    local_now = now.astimezone(SHANGHAI)
    scheduled = datetime.combine(local_now.date(), at, tzinfo=SHANGHAI)
    return scheduled if scheduled > local_now else scheduled + timedelta(days=1)


async def run_daily_sync(cache: DailyCache, at: time) -> None:
    while True:
        result = await asyncio.shield(asyncio.wrap_future(cache.start_refresh()))
        now = datetime.now(SHANGHAI)
        due = result.retry_at or next_daily_sync(now, at)
        await asyncio.sleep(max(0, (due - now).total_seconds()))
