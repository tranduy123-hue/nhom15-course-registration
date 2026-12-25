"""Cổng Quản trị (Admin Portal) chạy độc lập trên port riêng (ví dụ 8003)."""

import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.api.admin_routes import router as admin_router
from src.services.auth_service import issue_token, verify_token
from src.services.courses import router as courses_router
from .web_report import router as web_report_router
from .admin_portal_ui import ADMIN_COOKIE_NAME, router as admin_portal_router
from .web_ui import AUTH_COOKIE_NAME, router as web_ui_router

app = FastAPI(title="Cổng Quản trị - ĐKMH Nhóm 15")
app.state.db_path = os.environ.get("CRMS_DB_PATH", "course_registration.db")
app.state.admin_portal = True

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
if WEB_DIR.is_dir():
    for sub in WEB_DIR.iterdir():
        if sub.is_dir():
            app.mount(f"/{sub.name}", StaticFiles(directory=str(sub)), name=f"admin-web-{sub.name}")


@app.middleware("http")
async def admin_portal_middleware(request: Request, call_next):
    # Cho các route xuất CSV/XLSX trong web_report.py đọc được phiên Admin mà KHÔNG gửi set-cookie dkmh_token về trình duyệt
    if request.url.path.startswith("/web/report") or request.url.path.startswith("/api/"):
        adm_tok = request.cookies.get(ADMIN_COOKIE_NAME)
        if adm_tok:
            hdrs = [(k, v) for k, v in request.scope["headers"] if k.lower() != b"cookie"]
            hdrs.append((b"cookie", f"dkmh_token={adm_tok}; {ADMIN_COOKIE_NAME}={adm_tok}".encode("latin-1")))
            request.scope["headers"] = hdrs
            if hasattr(request, "_headers"):
                del request._headers
            if hasattr(request, "_cookies"):
                del request._cookies

    response = await call_next(request)

    # Gia hạn phiên đăng nhập 5 phút (300s) cho mọi thao tác trên cổng Admin (trừ login/logout)
    if request.url.path not in ("/web/login", "/web/logout", "/web/register"):
        token = request.cookies.get(ADMIN_COOKIE_NAME)
        if token:
            try:
                user = verify_token(token)
                fresh = issue_token({**user, "id": user.get("id", user.get("sub"))})
                response.set_cookie(ADMIN_COOKIE_NAME, fresh, max_age=300, httponly=True, samesite="lax")
            except Exception:
                pass
    return response


@app.get("/health")
def health():
    return {"status": "ok", "portal": "admin"}


app.include_router(courses_router)
app.include_router(admin_portal_router)
app.include_router(web_ui_router)
app.include_router(web_report_router)
app.include_router(admin_router)
