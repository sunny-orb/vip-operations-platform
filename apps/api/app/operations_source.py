import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from os import getenv
from threading import Lock
from time import monotonic
from typing import Literal, Protocol

from app.daily_table import SHANGHAI, read_feishu_rows

logger = logging.getLogger(__name__)

DatasetStatus = Literal["ready", "awaiting_source", "unavailable"]
COLUMNS = {
    "categories": {"款号": "style_no", "名称": "product_name", "类目": "category_l1", "分类": "category_l2"},
    "owners": {"款号": "style_no", "名称": "product_name", "负责人": "owner"},
}


@dataclass(frozen=True)
class Dataset:
    status: DatasetStatus
    rows: tuple[dict, ...] = ()
    snapshot_at: str | None = None
    unmatched_rows: int = 0
    scoped: bool = False
    business_date: date | None = None
    unmatched_by_day: tuple[tuple[date, int], ...] = ()


@dataclass(frozen=True)
class WarehouseScope:
    periods: tuple[tuple[date, date], ...] = ()
    style_no: str | None = None
    as_of: date | None = None


class ReadDataset(Protocol):
    def __call__(self, name: str, scope: WarehouseScope = WarehouseScope()) -> Dataset: ...


def unique_rows(rows: Iterable[dict], fields: tuple[str, ...]) -> tuple[dict, ...]:
    unique = {}
    for row in rows:
        key = tuple(row.get(field) for field in fields)
        if any(not isinstance(value, str) or not value.strip() for value in key):
            raise ValueError("Missing business key")
        previous = unique.setdefault(key, row)
        if previous != row:
            raise ValueError("Conflicting business key")
    return tuple(unique.values())


class OperationsSource:
    def __init__(
        self, *, base_token: str | None = None, identity: str = "bot", category_table: str | None = None,
        owner_table: str | None = None, warehouse: Callable[[str, WarehouseScope], Dataset] | None = None,
    ) -> None:
        self.base_token = base_token
        self.identity = identity
        self.tables = {"categories": category_table, "owners": owner_table}
        self.warehouse = warehouse
        self._locks = {name: Lock() for name in COLUMNS}
        self._feishu_cache: dict[str, tuple[float, Dataset]] = {}

    @property
    def warehouse_dimensions(self) -> bool:
        return bool(getattr(self.warehouse, "dimensions", False))

    def configured_source_ids(self) -> set[str]:
        configured = {name for name, table in self.tables.items() if self.base_token and table}
        if self.warehouse is not None:
            configured.update(("sales", "stock"))
            if self.warehouse_dimensions:
                configured.update(COLUMNS)
            if getattr(self.warehouse, "wph_rpa", False):
                configured.update(("product_status", "return_reasons"))
        return configured

    def __call__(self, name: str, scope: WarehouseScope = WarehouseScope()) -> Dataset:
        if self.warehouse is not None and self.warehouse_dimensions and name in COLUMNS:
            return self.warehouse(name, scope)
        table = self.tables.get(name)
        if table and self.base_token:
            with self._locks[name]:
                return self._read_dimension(name, self.base_token, table)
        if self.warehouse is not None:
            return self.warehouse(name, scope)
        return Dataset("awaiting_source")

    def _read_dimension(self, name: str, base: str, table: str) -> Dataset:
        if cached := self._feishu_cache.get(name):
            if cached[0] > monotonic():
                return cached[1]
        try:
            columns = COLUMNS[name]
            result = read_feishu_rows(base, table, self.identity, tuple(columns))
            rows = []
            for row in result:
                key = row.get("款号")
                if not isinstance(key, str) or not key.strip():
                    continue
                record = {
                    code: value.strip() if isinstance(value, str) else None
                    for field, code in columns.items()
                    if (value := row.get(field)) not in (None, "")
                }
                record["style_no"] = key.strip().upper()
                rows.append(record)
            dataset = Dataset("ready", tuple(rows), datetime.now(SHANGHAI).isoformat())
        except Exception as error:
            logger.warning("Feishu dimension %s read failed (%s)", name, type(error).__name__)
            dataset = Dataset("unavailable")
        self._feishu_cache[name] = (monotonic() + (900 if dataset.status == "ready" else 30), dataset)
        return dataset


def configured_operations_source() -> OperationsSource:
    from app.warehouse import configured_warehouse

    return OperationsSource(
        base_token=getenv("VIP_FEISHU_BASE_TOKEN"),
        identity=getenv("VIP_FEISHU_IDENTITY", "bot"),
        category_table=getenv("VIP_FEISHU_CATEGORY_TABLE_ID"),
        owner_table=getenv("VIP_FEISHU_OWNER_TABLE_ID"),
        warehouse=configured_warehouse(),
    )
