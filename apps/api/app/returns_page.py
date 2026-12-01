from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.operations_source import Dataset, ReadDataset, WarehouseScope


logger = logging.getLogger(__name__)
Status = Literal["ready", "empty", "awaiting_source", "unavailable"]
Risk = Literal["above_threshold", "within_threshold", "unknown"]
Coverage = Literal["complete", "partial", "unknown"]
SUBTOTAL_LABELS = {"合计", "小计", "总计", "全部原因"}


class SalesRow(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, str_strip_whitespace=True)
    business_date: date
    style_no: str = Field(min_length=1)
    barcode: str = ""
    shop_id: str = ""
    sales_units: int | None = Field(default=None, ge=0)
    rejection_units: int | None = Field(default=None, ge=0)
    rejection_amount: Decimal | None = None
    rejection_sales_amount: Decimal | None = Field(default=None, ge=0)


class ReasonRow(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, str_strip_whitespace=True)
    reason_l1: str = Field(min_length=1)
    reason_l2: str | None = None
    units: int | None = Field(default=None, ge=0)
    amount: Decimal | None = None


class StyleMetrics(BaseModel):
    sales_units: int | None
    rejection_units: int | None
    rejection_amount: Decimal | None
    rejection_rate: Decimal | None
    rejection_amount_rate: Decimal | None


class PeriodSummary(BaseModel):
    over_threshold_products: int | None
    highest_rejection_rate: Decimal | None
    rejection_units: int | None
    styles_with_rate: int
    style_count: int


class PeriodResult(BaseModel):
    status: Status
    start_date: date
    end_date: date
    data_through: date | None = None
    unmatched_sales_rows: int = 0
    summary: PeriodSummary | None = None


class StyleResult(BaseModel):
    style_no: str
    product_name: str | None
    current: StyleMetrics | None
    comparison: StyleMetrics | None
    risk: Risk
    action: str


class ReturnsResult(BaseModel):
    current: PeriodResult
    comparison: PeriodResult
    threshold: Decimal
    coverage_start: date | None = None
    latest_business_date: date | None = None
    page: int
    page_size: int
    matching_styles: int
    rows: list[StyleResult]


class ReasonMetric(BaseModel):
    label: str
    units: int | None
    amount: Decimal | None
    share: Decimal | None
    rejection_rate: Decimal | None


class ReasonGroup(ReasonMetric):
    children: list[ReasonMetric]


class ReasonsResult(BaseModel):
    status: Status | Literal["awaiting_rules"]
    start_date: date
    end_date: date
    style_no: str
    coverage: Coverage = "unknown"
    reported_units: int | None = None
    rejection_units: int | None = None
    groups: list[ReasonGroup] = Field(default_factory=list)


def complete_sum(values: Sequence[Decimal | int | None]) -> Decimal | int | None:
    present = [value for value in values if value is not None]
    return sum(present) if present and len(present) == len(values) else None


def ratio(part: int | Decimal | None, whole: int | Decimal | None) -> Decimal | None:
    return Decimal(part) / whole if part is not None and whole else None


def iso_date(value: str | date) -> date:
    return date.fromisoformat(str(value))


def check_period(start: date, end: date):
    if start > end:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")


def comparison_period(start: date, end: date, prior_start: date | None, prior_end: date | None) -> tuple[date, date]:
    if prior_start is not None and prior_end is not None:
        check_period(prior_start, prior_end)
        return prior_start, prior_end
    if prior_start is not None or prior_end is not None:
        raise HTTPException(status_code=422, detail="请同时填写对比期起止日期")
    try:
        return start - timedelta(days=(end - start).days + 1), start - timedelta(days=1)
    except OverflowError as exc:
        raise HTTPException(status_code=422, detail="无法生成相邻对比期，请指定对比期") from exc


def style_metrics(rows: list[SalesRow]) -> StyleMetrics:
    sold = complete_sum([row.sales_units for row in rows])
    rejects = complete_sum([row.rejection_units for row in rows])
    amount = complete_sum([row.rejection_amount for row in rows])
    amount_denominator = complete_sum([row.rejection_sales_amount for row in rows])
    return StyleMetrics(
        sales_units=sold, rejection_units=rejects, rejection_amount=amount,
        rejection_rate=ratio(rejects, sold), rejection_amount_rate=ratio(amount, amount_denominator),
    )


def period_data(
    source: Dataset, start: date, end: date, threshold: Decimal, style_no: str | None = None,
) -> tuple[PeriodResult, dict[str, StyleMetrics]]:
    if source.status != "ready":
        return PeriodResult(status=source.status, start_date=start, end_date=end), {}
    entries: dict[tuple[date, str, str, str], SalesRow] = {}
    try:
        for raw in source.rows:
            if style_no is not None and str(raw.get("style_no", "")).strip() != style_no:
                continue
            if not start <= iso_date(raw["business_date"]) <= end:
                continue
            row = SalesRow.model_validate(raw)
            key = row.business_date, row.style_no, row.shop_id, row.barcode
            if key in entries and entries[key] != row:
                raise ValueError("conflicting daily rows at the same sales grain")
            entries[key] = row
        if any(barcode and (day, style, shop, "") in entries for day, style, shop, barcode in entries):
            raise ValueError("mixed style totals and SKU sales rows")
        if any(shop and (day, style, "", barcode) in entries for day, style, shop, barcode in entries):
            raise ValueError("mixed shop totals and per-shop sales rows")
    except (KeyError, TypeError, ValueError):
        logger.warning("无法核对拒退汇总数据的日期、字段或业务主键")
        return PeriodResult(status="unavailable", start_date=start, end_date=end), {}

    if not entries:
        return PeriodResult(status="empty", start_date=start, end_date=end, unmatched_sales_rows=source.unmatched_rows), {}

    by_style: dict[str, list[SalesRow]] = defaultdict(list)
    for row in entries.values():
        by_style[row.style_no].append(row)
    metrics = {style: style_metrics(rows) for style, rows in by_style.items()}
    rates = [item.rejection_rate for item in metrics.values() if item.rejection_rate is not None]
    summary = PeriodSummary(
        over_threshold_products=sum(rate > threshold for rate in rates) if rates else None,
        highest_rejection_rate=max(rates, default=None),
        rejection_units=complete_sum([item.rejection_units for item in metrics.values()]),
        styles_with_rate=len(rates),
        style_count=len(metrics),
    )
    return PeriodResult(
        status="ready", start_date=start, end_date=end, summary=summary,
        data_through=max(row.business_date for row in entries.values()), unmatched_sales_rows=source.unmatched_rows,
    ), metrics


def data_range(source: Dataset) -> tuple[date | None, date | None]:
    if source.status == "ready" and source.rows:
        try:
            dates = [iso_date(row["business_date"]) for row in source.rows]
            return min(dates), max(dates)
        except (KeyError, TypeError, ValueError):
            pass
    return None, None


def product_names(source: Dataset) -> dict[str, str | None]:
    names = {}
    if source.status == "ready":
        for row in source.rows:
            style, name = row.get("style_no"), row.get("product_name")
            if isinstance(style, str) and isinstance(name, str) and name.strip():
                names[style] = name if style not in names or names[style] == name else None
    return names


def risk_action(current: StyleMetrics | None, threshold: Decimal) -> tuple[Risk, str]:
    if current is not None and current.sales_units == 0:
        return "unknown", "统计期销量为 0，无法计算数量拒退率"
    if current is None or current.rejection_rate is None:
        return "unknown", "待核齐统计期销量和拒退件数"
    if current.rejection_rate > threshold:
        return "above_threshold", "优先排查拒退原因，核对尺码与商品说明，谨慎放量"
    return "within_threshold", "持续跟踪拒退件数与主要原因"


def reason_metric(label: str, units: int | None, amount: Decimal | None, sales: StyleMetrics | None) -> ReasonMetric:
    return ReasonMetric(
        label=label, units=units, amount=amount,
        share=ratio(units, sales.rejection_units) if sales else None,
        rejection_rate=ratio(units, sales.sales_units) if sales else None,
    )


def reason_groups(
    rows: tuple[dict, ...], style: str, start: date, end: date, sales: StyleMetrics | None,
) -> tuple[list[ReasonGroup], bool]:
    labels: dict[str, dict[str, ReasonRow]] = defaultdict(dict)
    for raw in rows:
        if str(raw.get("style_no", "")).strip() != style or iso_date(raw["start_date"]) != start or iso_date(raw["end_date"]) != end:
            continue
        row = ReasonRow.model_validate(raw)
        if row.reason_l1 in SUBTOTAL_LABELS:
            continue
        l2 = row.reason_l2 or ""
        l2 = "" if l2 in SUBTOTAL_LABELS else l2
        if l2 in labels[row.reason_l1]:
            previous = labels[row.reason_l1][l2]
            if (row.units, row.amount) != (previous.units, previous.amount):
                raise ValueError("conflicting reason rows at the same window and label")
        labels[row.reason_l1][l2] = row

    groups = []
    incomplete = False
    for label, rows_by_label in labels.items():
        subtotal = rows_by_label.get("")
        leaves = [(l2, row) for l2, row in rows_by_label.items() if l2]
        children = [reason_metric(l2, row.units, row.amount, sales) for l2, row in leaves]
        children.sort(key=lambda row: (-(row.units or 0), row.label))
        units = complete_sum([child.units for child in children])
        amount = complete_sum([child.amount for child in children])
        if subtotal is not None:
            if children and (
                (subtotal.units is not None and subtotal.units != units)
                or (subtotal.amount is not None and amount is not None and subtotal.amount != amount)
            ):
                incomplete = True
            units = subtotal.units if subtotal.units is not None else units
            amount = subtotal.amount if subtotal.amount is not None else amount
        metric = reason_metric(label, units, amount, sales)
        groups.append(ReasonGroup(**metric.model_dump(), children=children))
    groups.sort(key=lambda row: (-(row.units or 0), row.label))
    return groups, incomplete


def returns_router(read: ReadDataset) -> APIRouter:
    router = APIRouter(prefix="/api/v1/returns")

    @router.get("")
    def returns(
        response: Response, start_date: date, end_date: date,
        comparison_start_date: date | None = None, comparison_end_date: date | None = None,
        threshold: Decimal = Query(default=Decimal("0.30"), ge=0, le=1),
        search: str = Query(default="", max_length=120),
        page: int = Query(default=1, ge=1), page_size: int = Query(default=30, ge=1, le=100),
    ) -> ReturnsResult:
        check_period(start_date, end_date)
        prior_start, prior_end = comparison_period(start_date, end_date, comparison_start_date, comparison_end_date)
        response.headers["Cache-Control"] = "no-store"

        source = read("sales", WarehouseScope(periods=((start_date, end_date),)))
        prior_source = read("sales", WarehouseScope(periods=((prior_start, prior_end),)))
        current, by_style = period_data(source, start_date, end_date, threshold)
        comparison, prior_by_style = period_data(prior_source, prior_start, prior_end, threshold)
        coverage_start, latest_day = data_range(source)
        if source.scoped:
            coverage_start = None
        styles = set(by_style) | set(prior_by_style)
        names = {}
        if styles:
            names = {**product_names(source), **product_names(read("categories")), **product_names(read("products"))}
        needle = search.strip().casefold()
        rows = []
        for style in styles:
            name = names.get(style)
            if needle and needle not in style.casefold() and needle not in (name or "").casefold():
                continue
            metrics = by_style.get(style)
            risk, action = risk_action(metrics, threshold)
            rows.append(StyleResult(
                style_no=style, product_name=name, current=metrics, comparison=prior_by_style.get(style),
                risk=risk, action=action,
            ))
        rows.sort(key=lambda row: (
            -row.current.rejection_rate if row.current and row.current.rejection_rate is not None else Decimal(1),
            -(row.current.rejection_units or 0) if row.current else 0,
            row.style_no,
        ))
        offset = (page - 1) * page_size
        return ReturnsResult(
            current=current, comparison=comparison, threshold=threshold, latest_business_date=latest_day,
            coverage_start=coverage_start, page=page, page_size=page_size, matching_styles=len(rows),
            rows=rows[offset:offset + page_size],
        )

    @router.get("/{style_no}/reasons")
    def reasons(response: Response, style_no: str, start_date: date, end_date: date) -> ReasonsResult:
        check_period(start_date, end_date)
        response.headers["Cache-Control"] = "no-store"
        style_no = style_no.strip().upper()
        period = {"start_date": start_date, "end_date": end_date, "style_no": style_no}
        scope = WarehouseScope(periods=((start_date, end_date),), style_no=style_no)
        source = read("return_reasons", scope)
        if source.status == "awaiting_source" and source.business_date is not None:
            return ReasonsResult(status="awaiting_rules", **period)
        if source.status != "ready":
            return ReasonsResult(status=source.status, **period)
        try:
            if source.scoped:
                if not source.rows:
                    return ReasonsResult(status="empty", **period)
                totals = [row for row in source.rows if row["reason_l1"] == row["reason_l2"] == "全部原因"]
                if len(totals) != 1 or len({row["granularity"] for row in source.rows}) != 1:
                    raise ValueError("Expected one total from one BWD period")
                total = totals[0]
                sales = style_metrics([SalesRow(
                    business_date=end_date, style_no=style_no, sales_units=total["sales_units"],
                    rejection_units=total["units"], rejection_amount=total["amount"],
                )])
            else:
                sales = period_data(read("sales", scope), start_date, end_date, Decimal("0.30"), style_no)[1].get(style_no)
            groups, incomplete = reason_groups(source.rows, style_no, start_date, end_date, sales)
        except (KeyError, TypeError, ValueError):
            logger.warning("无法核对拒退原因数据的窗口、字段或业务主键")
            return ReasonsResult(status="unavailable", **period)
        if not groups:
            return ReasonsResult(status="empty", **period)
        total = sales.rejection_units if sales else None
        reported = complete_sum([group.units for group in groups])
        if source.scoped and sales.rejection_amount is not None:
            incomplete = incomplete or complete_sum([group.amount for group in groups]) != sales.rejection_amount
        coverage: Coverage = "unknown"
        if incomplete or (total is not None and reported is not None and total != reported):
            coverage = "partial"
        elif total is not None and reported is not None:
            coverage = "complete"
        return ReasonsResult(
            status="ready", groups=groups, coverage=coverage,
            reported_units=reported, rejection_units=total, **period,
        )

    return router
