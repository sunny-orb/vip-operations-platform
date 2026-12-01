from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query

from app.inventory_page import approved_total_warehouses, group_skus, merge_skus, snapshot, summarize_style
from app.operations_source import Dataset, ReadDataset, WarehouseScope


SALE_METRICS = ("sales_amount", "sales_units", "rejection_units", "rejection_amount")
UNCLASSIFIED = "未归类"


def decimal(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def numeric_text(value):
    return None if value is None else str(value)


def sum_known(rows: Iterable[dict], key: str):
    values = [decimal(row.get(key)) for row in rows]
    return sum(values, Decimal(0)) if values and all(value is not None for value in values) else None


def divide(numerator, denominator):
    return None if numerator is None or denominator is None or denominator <= 0 else numerator / denominator


def parse_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def preceding_year(value: date):
    if value.year == 1:
        return None
    try:
        return value.replace(year=value.year - 1)
    except ValueError:
        return value.replace(year=value.year - 1, day=28)


def text(row, field):
    value = row.get(field)
    return value.strip() if isinstance(value, str) and value.strip() else None


def http_url(row, field):
    value = text(row, field)
    if not value:
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if url.scheme in {"http", "https"} and url.hostname and not url.username and not url.password:
        return value
    return None


def group_by_style(rows):
    grouped = defaultdict(list)
    for row in rows:
        if style := text(row, "style_no"):
            grouped[style].append(row)
    return grouped


def dimension_rows(dataset: Dataset, fields: tuple[str, ...]):
    result = {}
    for style, rows in group_by_style(dataset.rows).items():
        distinct = {tuple(text(row, column) for column in fields) for row in rows}
        if len(distinct) == 1:
            result[style] = dict(zip(fields, distinct.pop()))
    return result


def display_names(dataset: Dataset):
    return {
        style: row["product_name"]
        for style, row in dimension_rows(dataset, ("product_name",)).items()
        if row["product_name"]
    }


def owner_rows(dataset: Dataset):
    result = {}
    for style, rows in group_by_style(dataset.rows).items():
        distinct = {
            (text(row, "owner"), text(row, "support_owner"), decimal(row.get("target_sales"))) for row in rows
        }
        if len(distinct) == 1:
            owner, support_owner, target = distinct.pop()
            result[style] = {"owner": owner, "support_owner": support_owner, "target_sales": target}
    return result


def sales_in_period(rows, start, end):
    return group_by_style(
        row for row in rows if (day := parse_date(row.get("business_date"))) and start <= day <= end
    )


def new_age(row, end):
    listed = parse_date(row.get("listing_date"))
    return (end - listed).days if listed and listed <= end else None


def ranked_sales(current):
    candidates = [(style, sum_known(rows, "sales_amount")) for style, rows in current.items()]
    known = [(style, sales) for style, sales in candidates if sales is not None]
    return {style for style, _ in sorted(known, key=lambda pair: (-pair[1], pair[0]))[:20]}


def trend_values(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[parse_date(row.get("business_date"))].append(row)
    return [
        {"business_date": day.isoformat(), "sales_amount": numeric_text(sum_known(values, "sales_amount"))}
        for day, values in sorted(groups.items())
    ]


def product_inventory(datasets: dict[str, Dataset], style: str):
    stock, physical = snapshot(datasets["stock"], "snapshot_date", None)
    status, selling = snapshot(datasets["product_status"], "snapshot_date", None)
    replenishment, recent = snapshot(datasets["replenishment"], "batch_at", None)
    snapshot_statuses = {"stock": stock.status, "product_status": status.status, "replenishment": replenishment.status}
    grouped_physical = group_skus(physical)
    groups = (
        {key: rows for key, rows in group.items() if key[0] == style}
        for group in (grouped_physical, group_skus(selling), group_skus(recent))
    )
    rows = merge_skus(*groups, 5, False, approved=approved_total_warehouses(grouped_physical)).get(style, [])
    product = summarize_style(style, None, rows, 5)
    return ({
        "snapshot_date": stock.business_date, "vip_warehouse_units": numeric_text(product.vip_stock),
        "company_stock_units": numeric_text(product.total_stock),
        "on_sale_date": status.business_date, "on_sale_units": numeric_text(product.on_sale_units),
        "replenishment_batch_at": replenishment.batch_at,
        "suggested_quantity": numeric_text(product.suggested_quantity),
    }, snapshot_statuses)


def product_traffic(traffic: Dataset, style, start, end, revenue):
    exact = [
        row for row in traffic.rows if text(row, "style_no") == style
        and parse_date(row.get("start_date")) == start and parse_date(row.get("end_date")) == end
    ]
    values = {(decimal(row.get("page_uv")), decimal(row.get("conversion_rate"))) for row in exact}
    page_uv, conversion = values.pop() if len(values) == 1 else (None, None)
    return {"page_uv": numeric_text(page_uv), "conversion_rate": numeric_text(conversion),
            "uv_value": numeric_text(divide(revenue, page_uv))}


def product_router(read: ReadDataset):
    router = APIRouter(prefix="/api/v1", tags=["商品经营"])

    def collect(start: date, end: date, *, include_owners: bool = True, style_no: str | None = None):
        if start > end:
            raise HTTPException(422, "开始日期不能晚于结束日期")
        periods = ((start, end),)
        previous_start, previous_end = preceding_year(start), preceding_year(end)
        if style_no and previous_start and previous_end:
            periods += ((previous_start, previous_end),)
        datasets = {name: read(name) for name in ("products", "categories")}
        datasets["sales"] = read("sales", WarehouseScope(periods=periods, style_no=style_no))
        if include_owners:
            datasets["owners"] = read("owners")
        statuses = {name: data.status for name, data in datasets.items()}
        categories = dimension_rows(datasets["categories"], ("category_l1", "category_l2"))
        products = dimension_rows(datasets["products"], ("product_name", "product_url", "image_url", "listing_date"))
        owner_source = datasets.get("owners", Dataset("awaiting_source"))
        owners = owner_rows(owner_source)
        metadata_names = {**display_names(owner_source), **display_names(datasets["categories"])}
        current = sales_in_period(datasets["sales"].rows, start, end)
        top = ranked_sales(current)
        ages = {style: new_age(row, end) for style, row in products.items()}
        new = {style for style, age in ages.items() if age is not None and age <= 30}
        known = set(current)
        for name, dataset in datasets.items():
            if name != "sales":
                known.update(group_by_style(dataset.rows))
        date_present = [day for row in datasets["sales"].rows if (day := parse_date(row.get("business_date")))]
        latest_business_date = max((day for day in date_present if start <= day <= end), default=None)

        def row_for(style):
            category = categories.get(style, {})
            product = products.get(style, {})
            owner = owners.get(style, {})
            sales_rows = current.get(style, ())
            amounts = {key: sum_known(sales_rows, key) for key in SALE_METRICS}
            sales_name = next((name for row in reversed(sales_rows) if (name := text(row, "product_name"))), None)
            return {
                "style_no": style, "product_name": product.get("product_name") or metadata_names.get(style) or sales_name,
                "category_l1": category.get("category_l1"), "category_l2": category.get("category_l2"),
                "owner": owner.get("owner"), "support_owner": owner.get("support_owner"),
                "target_sales": numeric_text(owner.get("target_sales")),
                "age": ages.get(style), "listing_date": product.get("listing_date"),
                "top20": (style in top) if statuses["sales"] == "ready" and current and style_no is None else None,
                "new": (style in new) if ages.get(style) is not None else None,
                "rejection_rate": numeric_text(divide(amounts["rejection_units"], amounts["sales_units"])),
                **{key: numeric_text(value) for key, value in amounts.items()},
            }

        return datasets, statuses, current, products, top | new, known, latest_business_date, row_for

    @router.get("/categories")
    def categories(start_date: date, end_date: date):
        datasets, statuses, current, _, scope, _, latest, row_for = collect(start_date, end_date, include_owners=False)
        groups = defaultdict(lambda: defaultdict(list))
        for style in scope:
            row = row_for(style)
            groups[row["category_l1"] or UNCLASSIFIED][row["category_l2"] or UNCLASSIFIED].append(row)
        scoped_rows = [row for child_by_name in groups.values() for rows in child_by_name.values() for row in rows]
        total = sum_known(scoped_rows, "sales_amount")
        # Every visible product remains in the denominator. Coverage gaps keep the share unavailable.
        def group(name, rows):
            revenue = sum_known(rows, "sales_amount")
            top_products = []
            for row in sorted(rows, key=lambda item: (item["sales_amount"] is None,
                                                       -(decimal(item["sales_amount"]) or Decimal(0)), item["style_no"]))[:5]:
                top_products.append({
                    "style_no": row["style_no"], "product_name": row["product_name"],
                    "sales_amount": row["sales_amount"],
                    "share": numeric_text(divide(decimal(row["sales_amount"]), revenue)),
                })
            return {"name": name, "style_count": len(rows), "sales_amount": numeric_text(revenue),
                    "sales_units": numeric_text(sum_known(rows, "sales_units")),
                    "share": numeric_text(divide(revenue, total)), "top_products": top_products}

        result = []
        for name, children in groups.items():
            outer = group(name, [row for rows in children.values() for row in rows])
            outer["children"] = [group(child, rows) for child, rows in children.items()]
            outer["children"].sort(key=lambda item: (-(decimal(item["sales_amount"]) or Decimal(0)), item["name"]))
            result.append(outer)
        result.sort(key=lambda item: (-(decimal(item["sales_amount"]) or Decimal(0)), item["name"]))
        mapping_counts = defaultdict(lambda: defaultdict(int))
        mapped = dimension_rows(datasets["categories"], ("category_l1", "category_l2"))
        for style in group_by_style(datasets["categories"].rows):
            row = mapped.get(style, {})
            mapping_counts[row.get("category_l1") or UNCLASSIFIED][row.get("category_l2") or UNCLASSIFIED] += 1
        mapping = [
            {"name": name, "style_count": sum(counts.values()),
             "children": [{"name": child, "style_count": count} for child, count in sorted(counts.items())]}
            for name, counts in sorted(mapping_counts.items())
        ]
        return {
            "sources": statuses, "latest_business_date": latest, "unmatched_sales_rows": datasets["sales"].unmatched_rows,
            "summary": {"style_count": len(scope) if current else None,
                        "sales_amount": numeric_text(total), "sales_units": numeric_text(sum_known(scoped_rows, "sales_units")),
                        "category_count": len(result) if current else None},
            "categories": result, "mapping": mapping if statuses["sales"] != "ready" else [],
        }

    @router.get("/products")
    def products(
        start_date: date, end_date: date, q: str = Query("", max_length=100),
        owner: str = Query("", max_length=120), kind: str = Query("", pattern="^(|top|new)$"),
        category: str = Query("", max_length=120), subcategory: str = Query("", max_length=120),
        page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=50),
    ):
        datasets, statuses, current, _, scope, known, latest, row_for = collect(start_date, end_date)
        metadata_only = statuses["sales"] != "ready"
        base = [row_for(style) for style in (known if metadata_only else scope)]
        owner_options = sorted({row["owner"] for row in base if row["owner"]})
        key = q.strip().casefold()
        rows = [
            row for row in base
            if (not key or key in row["style_no"].casefold() or key in (row["product_name"] or "").casefold())
            and (not owner or row["owner"] == owner)
            and (not kind or row["top20" if kind == "top" else "new"])
            and (not category or (row["category_l1"] or UNCLASSIFIED) == category)
            and (not subcategory or (row["category_l2"] or UNCLASSIFIED) == subcategory)
        ]
        rows.sort(key=lambda row: (row["sales_amount"] is None, -(decimal(row["sales_amount"]) or Decimal(0)), row["style_no"]))
        offset = (page - 1) * page_size
        return {"sources": statuses, "latest_business_date": latest, "metadata_only": metadata_only, "unmatched_sales_rows": datasets["sales"].unmatched_rows,
                "owners": owner_options, "total": len(rows), "page": page, "page_size": page_size,
                "products": rows[offset:offset + page_size]}

    @router.get("/products/{style_no}")
    def product(style_no: str, start_date: date, end_date: date):
        style_no = style_no.strip().upper()
        datasets, statuses, current, products, _, known, latest, row_for = collect(start_date, end_date, style_no=style_no)
        if style_no not in known:
            raise HTTPException(404, "所选统计期及商品资料未找到该款")
        result = row_for(style_no)
        product_info = products.get(style_no, {})
        result["product_url"] = http_url(product_info, "product_url")
        result["image_url"] = http_url(product_info, "image_url")
        cutoff = min(end_date, latest) if latest else end_date
        previous_start, previous_end = preceding_year(start_date), preceding_year(cutoff)
        previous = ()
        if previous_start and previous_end and start_date <= cutoff and cutoff - start_date == previous_end - previous_start:
            previous = sales_in_period(datasets["sales"].rows, previous_start, previous_end).get(style_no, ())
        sales_ratio = divide(decimal(result["sales_amount"]), sum_known(previous, "sales_amount"))
        result["sales_yoy"] = numeric_text(sales_ratio - 1 if sales_ratio is not None else None)
        detail_scope = WarehouseScope(periods=((start_date, end_date),), style_no=style_no)
        detail_sources = {name: read(name, detail_scope) for name in ("product_traffic", "stock", "product_status", "replenishment")}
        inventory, inventory_statuses = product_inventory(detail_sources, style_no)
        statuses.update(inventory_statuses)
        statuses["product_traffic"] = detail_sources["product_traffic"].status
        return {
            "sources": statuses, "latest_business_date": latest, "product": result,
            "trend": trend_values(current.get(style_no, ())),
            "traffic": product_traffic(detail_sources["product_traffic"], style_no, start_date, end_date, decimal(result["sales_amount"])),
            "inventory": inventory,
        }

    return router
