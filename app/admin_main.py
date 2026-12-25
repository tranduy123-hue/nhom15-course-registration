"""Cổng Quản trị (Admin Portal) chạy độc lập trên port riêng (ví dụ 8003)."""

import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.api.admin_routes import router as admin_router
from src.services.courses import router as courses_router
from .web_report import router as web_report_router
from .web_ui import router as web_ui_router

app = FastAPI(title="Cổng Quản trị - ĐKMH Nhóm 15")
app.state.db_path = os.environ.get("CRMS_DB_PATH", "course_registration.db")
app.state.admin_portal = True

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
if WEB_DIR.is_dir():
    for sub in WEB_DIR.iterdir():
        if sub.is_dir():
            app.mount(f"/{sub.name}", StaticFiles(directory=str(sub)), name=f"admin-web-{sub.name}")


@app.middleware("http")
async def force_admin_default_tab(request: Request, call_next):
    # Trên cổng Admin, mặc định vào thẳng tab=admin (nếu không phải đang gọi tab=report hoặc /web/...)
    if request.url.path == "/" and "tab" not in request.query_params and request.cookies.get("dkmh_token"):
        return RedirectResponse("/?tab=admin", status_code=307)
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok", "portal": "admin"}


app.include_router(courses_router)
app.include_router(web_ui_router)
app.include_router(web_report_router)
app.include_router(admin_router)
