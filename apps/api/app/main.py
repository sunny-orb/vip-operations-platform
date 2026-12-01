import asyncio
from calendar import monthrange
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, time
from decimal import Decimal
from os import getenv
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from app.auth import AuthService, install_auth

from app.daily_table import DailyCache, DailyRow, FeishuDailyTable, Metrics, RefreshStatus, SHANGHAI, next_daily_sync, run_daily_sync
from app.inventory_page import ProductStatusSummary, inventory_router, summarize_product_status
from app.operations_source import ReadDataset
from app.product_pages import product_router
from app.returns_page import returns_router
from app.scheduled_operations import ScheduledOperationsSource, configured_scheduled_operations
from app.source_status import source_status_router

TOTAL_FIELDS = (
    "sales_amount", "sales_units", "net_sales_amount", "net_sales_units",
    "rejection_units", "otd_spend", "otd_output",
)


class Comparison(BaseModel):
    start_date: date
    end_date: date
    sales_amount: Decimal | None
    net_sales_amount: Decimal | None
    sales_yoy: Decimal | None
    net_sales_yoy: Decimal | None
    conversion_rate: Decimal | None = None
    average_order_value: Decimal | None = None


class MonthlyComparison(BaseModel):
    month: str
    end_date: date
    sales_amount: Decimal | None
    previous_sales_amount: Decimal | None
    sales_yoy: Decimal | None


class CockpitResponse(BaseModel):
    status: Literal["awaiting_source", "ready", "empty", "unavailable"]
    start_date: date
    end_date: date
    summary: Metrics | None = None
    daily: list[DailyRow] = Field(default_factory=list)
    comparison: Comparison | None = None
    monthly_comparison: list[MonthlyComparison] = Field(default_factory=list)
    latest_business_date: date | None = None
    fetched_at: datetime | None = None
    refresh_status: RefreshStatus | None = None
    next_sync_at: datetime | None = None
    product_status: ProductStatusSummary | None = None


def total(rows: list[DailyRow], field: str) -> Decimal | int | None:
    values = [getattr(row, field) for row in rows]
    return sum(values) if values and all(value is not None for value in values) else None


def summarize(rows: list[DailyRow], single_day: bool) -> Metrics:
    if single_day:
        return Metrics(**rows[0].model_dump(exclude={"business_date"}))
    values = {field: total(rows, field) for field in TOTAL_FIELDS}
    units, rejections = values["sales_units"], values["rejection_units"]
    if units and rejections is not None:
        values["rejection_rate"] = Decimal(rejections) / units
    return Metrics(**values)


def previous_year(day: date) -> date:
    if day.month == 2 and day.day == 29:
        return day.replace(year=day.year - 1, day=28)
    return day.replace(year=day.year - 1)


def yoy(current: Decimal | None, previous: Decimal | int | None) -> Decimal | None:
    return current / previous - 1 if current is not None and previous else None


def compare(
    rows: tuple[DailyRow, ...], daily: list[DailyRow], start: date, end: date, summary: Metrics,
) -> Comparison | None:
    if start.year == 1 or len(daily) != (end - start).days + 1:
        return None
    last_start, last_end = previous_year(start), previous_year(end)
    prior = [row for row in rows if last_start <= row.business_date <= last_end]
    if len(prior) != (last_end - last_start).days + 1:
        return None
    sales = total(prior, "sales_amount")
    net_sales = total(prior, "net_sales_amount")
    return Comparison(
        start_date=last_start, end_date=last_end, sales_amount=sales, net_sales_amount=net_sales,
        sales_yoy=yoy(summary.sales_amount, sales), net_sales_yoy=yoy(summary.net_sales_amount, net_sales),
        conversion_rate=prior[0].conversion_rate if len(prior) == 1 else None,
        average_order_value=prior[0].average_order_value if len(prior) == 1 else None,
    )


def monthly_comparisons(rows: tuple[DailyRow, ...], end: date) -> list[MonthlyComparison]:
    if end.year == 1:
        return []
    result = []
    for month in range(max(1, end.month - 4), end.month + 1):
        start = date(end.year, month, 1)
        stop = end if month == end.month else date(end.year, month, monthrange(end.year, month)[1])
        current = [row for row in rows if start <= row.business_date <= stop]
        if not current:
            continue
        prior_start, prior_stop = previous_year(start), previous_year(stop)
        if stop.day == monthrange(end.year, month)[1]:
            prior_stop = prior_stop.replace(day=monthrange(prior_stop.year, month)[1])
        prior = [row for row in rows if prior_start <= row.business_date <= prior_stop]
        sales = total(current, "sales_amount") if len(current) == stop.day else None
        previous_sales = total(prior, "sales_amount") if len(prior) == prior_stop.day else None
        result.append(MonthlyComparison(
            month=start.isoformat()[:7], end_date=stop, sales_amount=sales,
            previous_sales_amount=previous_sales, sales_yoy=yoy(sales, previous_sales),
        ))
    return result


def create_app(
    source: Callable[[], tuple[DailyRow, ...]] | None = None,
    operations_source: ReadDataset | None = None,
    *, daily_sync_at: time | None = None, auth: AuthService | None = None,
) -> FastAPI:
    cache = DailyCache(source) if source is not None else None
    read = operations_source if operations_source is not None else configured_scheduled_operations()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        tasks = []
        if cache is not None and daily_sync_at is not None:
            tasks.append(asyncio.create_task(run_daily_sync(cache, daily_sync_at)))
        if isinstance(read, ScheduledOperationsSource):
            tasks.append(asyncio.create_task(read.run()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="唯品会商品经营看板", lifespan=lifespan)
    install_auth(app, auth)
    app.include_router(product_router(read))
    app.include_router(returns_router(read))
    app.include_router(inventory_router(read))
    app.include_router(source_status_router(cache, read, daily_sync_at))

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/cockpit")
    def cockpit(start_date: date, end_date: date, response: Response, refresh: bool = False) -> CockpitResponse:
        if start_date > end_date:
            raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")
        response.headers["Cache-Control"] = "no-store"
        dates = {"start_date": start_date, "end_date": end_date}
        if cache is None:
            return CockpitResponse(status="awaiting_source", **dates)

        result = cache.peek() if daily_sync_at else cache.read(refresh=refresh)
        next_sync_at = (result.retry_at or next_daily_sync(datetime.now(SHANGHAI), daily_sync_at)) if daily_sync_at else None
        if result.snapshot is None:
            return CockpitResponse(status="unavailable", refresh_status=result.status, next_sync_at=next_sync_at, **dates)

        rows = result.snapshot.rows
        latest_day = rows[-1].business_date
        daily = [row for row in rows if start_date <= row.business_date <= end_date]
        summary = summarize(daily, start_date == end_date) if daily else None
        covered_end = min(end_date, latest_day)
        comparison = compare(rows, daily, start_date, covered_end, summary) if summary else None
        return CockpitResponse(
            status="ready" if daily else "empty", daily=daily, summary=summary, comparison=comparison,
            monthly_comparison=monthly_comparisons(rows, covered_end) if daily else [],
            latest_business_date=latest_day, fetched_at=result.snapshot.fetched_at, refresh_status=result.status,
            next_sync_at=next_sync_at, product_status=summarize_product_status(read("product_status")),
            **dates,
        )

    return app


def configured_source() -> FeishuDailyTable | None:
    base_token = getenv("VIP_FEISHU_BASE_TOKEN")
    table_id = getenv("VIP_FEISHU_TABLE_ID")
    if not base_token and not table_id:
        return None
    if not base_token or not table_id:
        raise ValueError("VIP_FEISHU_BASE_TOKEN and VIP_FEISHU_TABLE_ID must be configured together")
    identity = getenv("VIP_FEISHU_IDENTITY", "bot")
    if identity not in ("user", "bot"):
        raise ValueError("VIP_FEISHU_IDENTITY must be user or bot")
    return FeishuDailyTable(base_token, table_id, identity)


def configured_daily_sync_at() -> time | None:
    value = getenv("VIP_FEISHU_SYNC_TIME")
    if not value:
        return None
    if len(value) != 5 or value[2] != ":":
        raise ValueError("VIP_FEISHU_SYNC_TIME must be HH:MM")
    return time.fromisoformat(value)


app = create_app(configured_source(), daily_sync_at=configured_daily_sync_at())
