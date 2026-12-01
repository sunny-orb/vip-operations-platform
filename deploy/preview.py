from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.main import create_app
from app.operations_source import OperationsSource

web_root = Path(__file__).resolve().parent / "web"
pages = {"", "login", "cockpit", "categories", "products", "returns", "inventory"}

app = create_app(operations_source=OperationsSource())
app.mount("/assets", StaticFiles(directory=web_root / "assets"), name="assets")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def frontend(path: str) -> FileResponse:
    if path.rstrip("/") not in pages:
        raise HTTPException(status_code=404)
    return FileResponse(
        web_root / "index.html",
        headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"},
    )
