import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from os import getenv
from threading import Lock

from app.daily_table import RefreshStatus, SHANGHAI, SYNC_RETRY_DELAY, next_daily_sync
from app.operations_source import Dataset, ReadDataset, WarehouseScope, configured_operations_source

logger = logging.getLogger(__name__)
OPERATIONS_HISTORY_DAYS = 60


@dataclass(frozen=True)
class SyncRule:
    at: time
    afternoon: time | None = None

    def next_at(self, now: datetime) -> datetime:
        first = next_daily_sync(now, self.at)
        return min(first, next_daily_sync(now, self.afternoon)) if self.afternoon else first


@dataclass(frozen=True)
class SyncSnapshot:
    status: RefreshStatus = "unavailable"
    dataset: Dataset | None = None
    fetched_at: datetime | None = None
    coverage: tuple[date, date] | None = None
    retry_at: datetime | None = None


class ScheduledOperationsSource:
    def __init__(self, read: ReadDataset, rules: dict[str, SyncRule]):
        self.read = read
        self.rules = rules
        self._snapshots = {name: SyncSnapshot() for name in rules}
        self._lock = Lock()

    def configured_source_ids(self) -> set[str]:
        return set(self.rules)

    def sync_state(self, name: str) -> SyncSnapshot:
        with self._lock:
            return self._snapshots[name]

    def refresh(self, name: str) -> None:
        with self._lock:
            previous = self._snapshots[name]
            if previous.status == "refreshing":
                return
            self._snapshots[name] = replace(previous, status="refreshing", retry_at=None)

        today = datetime.now(SHANGHAI).date()
        coverage = (today - timedelta(days=OPERATIONS_HISTORY_DAYS - 1), today) if name in ("sales", "return_reasons") else None
        try:
            dataset = self.read(name, WarehouseScope(periods=(coverage,) if coverage else ()))
            needs_date = name in ("sales", "stock", "product_status", "return_reasons")
            waiting_for_rules = name == "return_reasons" and dataset.status == "awaiting_source"
            if (dataset.status != "ready" and not waiting_for_rules) or (needs_date and dataset.business_date is None):
                raise ValueError("No complete source snapshot")
            snapshot = SyncSnapshot("current", dataset, datetime.now(SHANGHAI), coverage)
        except Exception as error:
            logger.warning("Scheduled read failed for %s (%s)", name, type(error).__name__)
            snapshot = replace(
                previous,
                status="stale" if previous.dataset is not None else "unavailable",
                retry_at=datetime.now(SHANGHAI) + SYNC_RETRY_DELAY,
            )

        with self._lock:
            self._snapshots[name] = snapshot

    def __call__(self, name: str, scope: WarehouseScope = WarehouseScope()) -> Dataset:
        if name not in self.rules:
            return self.read(name, scope)
        snapshot = self.sync_state(name)
        dataset = snapshot.dataset
        if dataset is None:
            return Dataset("unavailable")
        if name == "return_reasons" and dataset.status == "ready" and scope.style_no and len(scope.periods) == 1:
            (start, end), = scope.periods
            if snapshot.coverage and end >= snapshot.coverage[0]:
                start_key, end_key = start.isoformat(), end.isoformat()
                rows = tuple(row for row in dataset.rows if row["style_no"] == scope.style_no
                             and row["start_date"] == start_key and row["end_date"] == end_key)
                return replace(dataset, rows=rows, scoped=True)
            return self.read(name, scope)
        if name == "sales":
            return self._covered_sales(snapshot, scope)
        if name in ("stock", "product_status"):
            if scope.as_of and dataset.business_date and scope.as_of < dataset.business_date:
                return self.read(name, scope)
            if scope.style_no:
                return replace(dataset, rows=tuple(row for row in dataset.rows if row["style_no"] == scope.style_no))
        return dataset

    def _covered_sales(self, snapshot: SyncSnapshot, scope: WarehouseScope) -> Dataset:
        dataset, coverage = snapshot.dataset, snapshot.coverage
        assert dataset is not None and coverage is not None
        first, last = coverage
        cutoff = max(last, datetime.now(SHANGHAI).date())
        if not scope.periods or any(not (first <= start <= end <= cutoff) for start, end in scope.periods):
            return self.read("sales", scope)

        periods = [(start.isoformat(), end.isoformat()) for start, end in scope.periods]
        rows = tuple(row for row in dataset.rows if (
            (not scope.style_no or row["style_no"] == scope.style_no)
            and any(start <= row["business_date"] <= end for start, end in periods)
        ))
        unmatched = () if scope.style_no else tuple(
            (day, count) for day, count in dataset.unmatched_by_day
            if any(start <= day <= end for start, end in scope.periods)
        )
        return replace(dataset, rows=rows, unmatched_rows=sum(count for _, count in unmatched), unmatched_by_day=unmatched)

    async def run(self) -> None:
        next_runs = dict.fromkeys(self.rules, datetime.now(SHANGHAI))
        while next_runs:
            name = min(next_runs, key=next_runs.__getitem__)
            delay = (next_runs[name] - datetime.now(SHANGHAI)).total_seconds()
            await asyncio.sleep(max(0, delay))
            await asyncio.to_thread(self.refresh, name)
            snapshot = self.sync_state(name)
            next_runs[name] = snapshot.retry_at or self.rules[name].next_at(datetime.now(SHANGHAI))


def configured_scheduled_operations() -> ReadDataset:
    read = configured_operations_source()
    if getenv("VIP_OPERATIONS_SYNC") != "1":
        return read
    rules = {
        "categories": SyncRule(time(8, 0)),
        "owners": SyncRule(time(8, 5)),
        "return_reasons": SyncRule(time(10, 10), afternoon=time(16, 10)),
        "stock": SyncRule(time.fromisoformat(getenv("VIP_STOCK_SYNC_TIME", "08:20"))),
        "product_status": SyncRule(time(10, 10), afternoon=time(16, 10)),
        "sales": SyncRule(time.fromisoformat(getenv("VIP_SALES_SYNC_TIME", "09:10"))),
    }
    configured = read.configured_source_ids()
    return ScheduledOperationsSource(read, {name: rule for name, rule in rules.items() if name in configured})
