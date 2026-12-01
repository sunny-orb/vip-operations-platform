from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.daily_table import DailyCache, RefreshStatus, SHANGHAI, next_daily_sync
from app.operations_source import OperationsSource, ReadDataset
from app.scheduled_operations import ScheduledOperationsSource

SOURCES = (
    ("daily", "唯品24–26年日数据表", "飞书"),
    ("categories", "唯品在售产品－类目匹配维护", "飞书"),
    ("owners", "唯品分款表", "飞书"),
    ("sales", "商品经营明细", "数仓"),
    ("stock", "聚水潭库存快照", "数仓"),
    ("product_status", "商品常态列表（前台可售）", "数仓 · BWD"),
    ("return_reasons", "商品拒退明细", "数仓 · BWD"),
    ("replenishment", "唯品补货 · 商品总表", "影刀"),
)


class SourceStatus(BaseModel):
    id: str
    label: str
    provider: str
    status: RefreshStatus | Literal["configured", "awaiting_source", "awaiting_rules"]
    business_date: date | None = None
    fetched_at: datetime | None = None
    next_sync_at: datetime | None = None


def source_status_router(cache: DailyCache | None, read: ReadDataset, sync_at: time | None) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/data-status")
    def data_status(response: Response) -> dict[str, list[SourceStatus]]:
        response.headers["Cache-Control"] = "no-store"
        configured = read.configured_source_ids() if isinstance(read, (OperationsSource, ScheduledOperationsSource)) else set()
        operations = read.read if isinstance(read, ScheduledOperationsSource) else read
        sources = []
        for source_id, label, provider in SOURCES:
            if source_id in ("categories", "owners") and isinstance(operations, OperationsSource) and operations.warehouse_dimensions:
                provider = "数仓 · 多维表"
            item = SourceStatus(
                id=source_id, label=label, provider=provider,
                status="configured" if source_id in configured else "awaiting_source",
            )
            if source_id == "daily" and cache is not None:
                result = cache.peek()
                item.status = result.status
                if result.snapshot:
                    item.business_date = result.snapshot.rows[-1].business_date
                    item.fetched_at = result.snapshot.fetched_at
                if sync_at:
                    item.next_sync_at = result.retry_at or next_daily_sync(datetime.now(SHANGHAI), sync_at)
            if isinstance(read, ScheduledOperationsSource) and source_id in read.rules:
                snapshot = read.sync_state(source_id)
                item.status = snapshot.status
                item.business_date = snapshot.dataset.business_date if snapshot.dataset else None
                item.fetched_at = snapshot.fetched_at
                item.next_sync_at = snapshot.retry_at or read.rules[source_id].next_at(datetime.now(SHANGHAI))
                if (source_id == "return_reasons" and snapshot.status == "current"
                        and snapshot.dataset and snapshot.dataset.status == "awaiting_source"):
                    item.status = "awaiting_rules"
            sources.append(item)
        return {"sources": sources}

    return router
