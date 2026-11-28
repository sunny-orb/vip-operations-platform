import asyncio

import httpx

from app.main import app

def get(path: str, params: dict[str, str] | None = None) -> httpx.Response:
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, params=params)

    return asyncio.run(request())


def test_health_endpoint_is_available():
    response = get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cockpit_marks_unconnected_data_as_missing():
    response = get(
        "/api/v1/cockpit",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "awaiting_source",
        "start_date": "2026-01-01",
        "end_date": "2026-01-02",
        "summary": None,
        "daily": [],
        "comparison": None,
        "latest_business_date": None,
        "fetched_at": None,
    }


def test_cockpit_rejects_reversed_date_range():
    response = get(
        "/api/v1/cockpit",
        params={"start_date": "2026-01-02", "end_date": "2026-01-01"},
    )

    assert response.status_code == 422
