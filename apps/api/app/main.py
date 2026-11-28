from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="唯品会商品经营看板")


class CockpitResponse(BaseModel):
    status: Literal["awaiting_source"] = "awaiting_source"
    start_date: date
    end_date: date
    summary: None = None
    daily: list[dict[str, object]] = Field(default_factory=list)
    comparison: None = None
    latest_business_date: None = None
    fetched_at: None = None


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/cockpit")
def cockpit(start_date: date, end_date: date) -> CockpitResponse:
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")

    return CockpitResponse(start_date=start_date, end_date=end_date)
