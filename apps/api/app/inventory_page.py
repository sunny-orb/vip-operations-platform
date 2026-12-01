from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.operations_source import Dataset, ReadDataset, WarehouseScope

SHANGHAI = ZoneInfo("Asia/Shanghai")
VIP_WAREHOUSE = "10073743"
Quantity = int | None
SkuKey = tuple[str, str]
RowsBySku = dict[SkuKey, list[dict]]
SafetyDays = Annotated[int, Query(ge=1, le=90)]
PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class InventorySource(BaseModel):
    status: Literal["ready", "empty", "awaiting_source", "unavailable"]
    business_date: date | None = None
    batch_at: datetime | None = None


class InventoryQuantities(BaseModel):
    total_stock: Quantity = None
    vip_stock: Quantity = None
    on_sale_units: Quantity = None
    replenishable_units: Quantity = None
    recent_7d_sales: Quantity = None
    suggested_quantity: Quantity = None
    safety_stock: Decimal | None = None
    transfer_check: bool | None = None


class InventorySku(InventoryQuantities):
    barcode: str


class InventoryStyle(InventoryQuantities):
    style_no: str
    product_name: str | None = None
    sku_count: int


class InventoryCoverage(BaseModel):
    style_count: int
    sku_count: int


class ProductStatusSummary(BaseModel):
    business_date: date
    on_sale_units: Quantity = None
    sku_count: int
    listed_product_count: int


class InventoryContext(BaseModel):
    sources: dict[str, InventorySource]
    safety_days: int
    total: int
    page: int
    page_size: int


class InventoryResponse(InventoryContext):
    coverage: InventoryCoverage | None = None
    on_sale_total: Quantity = None
    top_recent_sales: InventoryStyle | None = None
    rows: list[InventoryStyle]


class InventoryDetail(InventoryContext):
    style_no: str
    rows: list[InventorySku]


def source_timestamp(value: object) -> datetime | None:
    if value is None:
        return None
    try:
        timestamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=SHANGHAI)
    return timestamp.astimezone(SHANGHAI)


def snapshot(
    data: Dataset, field: str, as_of: date | None, *, pin: datetime | None = None,
) -> tuple[InventorySource, tuple[dict, ...]]:
    if data.status != "ready":
        return InventorySource(status=data.status), ()

    batches = defaultdict(list)
    has_timestamp = False
    for row in data.rows:
        timestamp = source_timestamp(row.get(field))
        if timestamp is None:
            continue
        has_timestamp = True
        if as_of is not None and timestamp.date() > as_of:
            continue
        key = timestamp if field == "batch_at" else datetime.combine(timestamp.date(), time.min, SHANGHAI)
        batches[key].append(row)
    if data.rows and not has_timestamp:
        return InventorySource(status="unavailable"), ()
    selected = pin if pin is not None else max(batches, default=None)
    if selected is None or selected not in batches:
        return InventorySource(status="empty"), ()
    return InventorySource(
        status="ready", business_date=selected.date(), batch_at=selected if field == "batch_at" else None,
    ), tuple(batches[selected])


def group_skus(rows: Iterable[dict]) -> RowsBySku:
    result: RowsBySku = defaultdict(list)
    for row in rows:
        style, barcode = (str(row.get(key) or "").strip() for key in ("style_no", "barcode"))
        if style and barcode:
            result[(style, barcode)].append(row)
    return result


def quantity(value: object) -> Quantity:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    return int(number)


def unique_quantity(rows: Iterable[dict], field: str) -> Quantity:
    values = {quantity(row.get(field)) for row in rows}
    return values.pop() if len(values) == 1 else None


def sum_known(values: Iterable[Quantity]) -> Quantity:
    total = 0
    found = False
    for value in values:
        if value is None:
            return None
        total += value
        found = True
    return total if found else None


def summarize_product_status(data: Dataset) -> ProductStatusSummary | None:
    if data.status != "ready" or data.business_date is None:
        return None
    by_barcode = defaultdict(list)
    listed_products = set()
    for row in data.rows:
        by_barcode[row["barcode"]].append(row)
        if row.get("product_status") in ("商品上线", "商品部分上线", "部分上线"):
            listed_products.add(row["product_id"])
    return ProductStatusSummary(
        business_date=data.business_date,
        on_sale_units=sum_known(unique_quantity(group, "on_sale_units") for group in by_barcode.values()),
        sku_count=len(by_barcode), listed_product_count=len(listed_products),
    )


def approved_total_warehouses(physical: RowsBySku) -> set[str]:
    approved: set[str] = set()
    unapproved: set[str] = set()
    for rows in physical.values():
        for row in rows:
            code = str(row.get("warehouse_code") or "")
            if not code or code == "company_total":
                continue
            scope = approved if row.get("include_in_total") is True else unapproved
            scope.add(code)
    return set() if approved & unapproved else approved


def stock_quantities(rows: list[dict], approved: set[str]) -> tuple[Quantity, Quantity]:
    by_warehouse = defaultdict(list)
    for row in rows:
        by_warehouse[str(row.get("warehouse_code") or "")].append(row)
    official = by_warehouse.get("company_total")
    vip = unique_quantity(by_warehouse.get(VIP_WAREHOUSE, ()), "quantity")
    if official:
        return unique_quantity(official, "quantity"), vip
    total = None
    if approved <= by_warehouse.keys():
        total = sum_known(unique_quantity(by_warehouse[code], "quantity") for code in approved)
    return total, vip


def safety_stock(sales: Quantity, days: int) -> Decimal | None:
    return Decimal(sales) * days / 7 if sales is not None else None


def needs_transfer(
    vip_stock: Quantity, available: Quantity, safety: Decimal | None, dates_match: bool,
) -> bool | None:
    if not dates_match or vip_stock is None or available is None or safety is None:
        return None
    return available > 0 and vip_stock < safety


def merge_skus(
    physical: RowsBySku, on_sale: RowsBySku, replenish: RowsBySku, days: int, dates_match: bool,
    *, approved: set[str],
) -> dict[str, list[InventorySku]]:
    result = defaultdict(list)
    listed = {
        key for key, rows in on_sale.items()
        if any(row.get("size_status") != "尺码下线" or quantity(row.get("on_sale_units")) not in (None, 0) for row in rows)
    }
    for style, barcode in sorted(physical.keys() | listed | replenish.keys()):
        key = (style, barcode)
        total, vip = stock_quantities(physical.get(key, []), approved)
        selling = unique_quantity(on_sale.get(key, ()), "on_sale_units")
        batch = replenish.get(key, ())
        sales = unique_quantity(batch, "recent_7d_sales")
        available = unique_quantity(batch, "replenishable_units")
        safety = safety_stock(sales, days)
        result[style].append(InventorySku(
            barcode=barcode, total_stock=total, vip_stock=vip, on_sale_units=selling,
            recent_7d_sales=sales, replenishable_units=available,
            suggested_quantity=unique_quantity(batch, "suggested_quantity"), safety_stock=safety,
            transfer_check=needs_transfer(vip, available, safety, dates_match),
        ))
    return result


def summarize_style(style_no: str, name: str | None, rows: list[InventorySku], days: int) -> InventoryStyle:
    sums = {
        field: sum_known(getattr(row, field) for row in rows)
        for field in ("total_stock", "vip_stock", "on_sale_units", "replenishable_units",
                      "recent_7d_sales", "suggested_quantity")
    }
    transfers = {row.transfer_check for row in rows}
    return InventoryStyle(
        style_no=style_no, product_name=name, sku_count=len(rows), **sums,
        safety_stock=safety_stock(sums["recent_7d_sales"], days),
        transfer_check=True if True in transfers else (None if None in transfers else False),
    )


def product_names(data: Dataset) -> dict[str, str]:
    names = defaultdict(set)
    if data.status == "ready":
        for row in data.rows:
            style = str(row.get("style_no") or "").strip()
            name = str(row.get("product_name") or "").strip()
            if style and name:
                names[style].add(name)
    return {style: values.pop() for style, values in names.items() if len(values) == 1}


def inventory_router(read: ReadDataset) -> APIRouter:
    router = APIRouter(prefix="/api/v1/inventory")

    def load(as_of, stock_date, availability_date, batch_at, style: str | None = None):
        scope = WarehouseScope(style_no=style, as_of=stock_date or as_of)
        stock, physical = snapshot(read("stock", scope), "snapshot_date", as_of, pin=source_timestamp(stock_date))
        availability_scope = WarehouseScope(style_no=style, as_of=availability_date or as_of)
        on_sale, availability = snapshot(
            read("product_status", availability_scope), "snapshot_date", as_of, pin=source_timestamp(availability_date),
        )
        replenishment, batch = snapshot(read("replenishment"), "batch_at", as_of, pin=source_timestamp(batch_at))
        return (
            {"stock": stock, "product_status": on_sale, "replenishment": replenishment},
            group_skus(physical), group_skus(availability), group_skus(batch),
        )

    def dates_match(sources):
        return bool(sources["stock"].business_date and
                    sources["stock"].business_date == sources["replenishment"].business_date)

    @router.get("")
    def inventory(
        as_of: date | None = None, safety_days: SafetyDays = 5,
        search: Annotated[str, Query(max_length=100)] = "",
        page: PageNumber = 1, page_size: PageSize = 50,
    ) -> InventoryResponse:
        sources, physical, availability, batch = load(as_of, None, None, None)
        styles = merge_skus(
            physical, availability, batch, safety_days, dates_match(sources),
            approved=approved_total_warehouses(physical),
        )
        names = {}
        if styles:
            names = {**product_names(Dataset("ready", tuple(row for rows in physical.values() for row in rows))),
                     **product_names(read("categories")), **product_names(read("products"))}
        term = search.strip().casefold()
        rows = [
            summarize_style(style, names.get(style), skus, safety_days)
            for style, skus in styles.items()
            if not term or term in style.casefold() or term in names.get(style, "").casefold()
            or any(term in sku.barcode.casefold() for sku in skus)
        ]
        rows.sort(key=lambda row: (
            row.suggested_quantity is None, -(row.suggested_quantity or 0), row.style_no,
        ))
        coverage = None
        top_recent_sales = None
        if sources["replenishment"].status == "ready":
            coverage = InventoryCoverage(
                style_count=len({style for style, _ in batch}), sku_count=len({barcode for _, barcode in batch}),
            )
            batch_styles = merge_skus({}, {}, batch, safety_days, False, approved=set())
            summaries = (summarize_style(style, names.get(style), skus, safety_days)
                         for style, skus in batch_styles.items())
            top_recent_sales = max(
                (row for row in summaries if row.recent_7d_sales is not None),
                key=lambda row: row.recent_7d_sales, default=None,
            )
        page = min(page, max(1, (len(rows) + page_size - 1) // page_size))
        offset = (page - 1) * page_size
        return InventoryResponse(
            sources=sources, safety_days=safety_days, total=len(rows), page=page, page_size=page_size,
            coverage=coverage, on_sale_total=sum_known(
                unique_quantity(group, "on_sale_units") for group in availability.values()
            ),
            top_recent_sales=top_recent_sales, rows=rows[offset:offset + page_size],
        )

    @router.get("/{style_no}")
    def detail(
        style_no: str, as_of: date | None = None, safety_days: SafetyDays = 5,
        stock_date: date | None = None, availability_date: date | None = None, batch_at: datetime | None = None,
        page: PageNumber = 1, page_size: PageSize = 50,
    ) -> InventoryDetail:
        style = style_no.strip().upper()
        sources, physical, availability, batch = load(as_of, stock_date, availability_date, batch_at, style)
        filters = ({key: rows for key, rows in groups.items() if key[0] == style}
                   for groups in (physical, availability, batch))
        rows = merge_skus(
            *filters, safety_days, dates_match(sources), approved=approved_total_warehouses(physical),
        ).get(style, [])
        page = min(page, max(1, (len(rows) + page_size - 1) // page_size))
        offset = (page - 1) * page_size
        return InventoryDetail(
            style_no=style, sources=sources, safety_days=safety_days, total=len(rows), page=page,
            page_size=page_size, rows=rows[offset:offset + page_size],
        )

    return router
