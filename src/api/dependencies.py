"""Shared authentication and authorization for the CRMS API."""

import sqlite3
from typing import Optional

from fastapi import Depends, Header, HTTPException

from src.services.auth_service import InvalidTokenError, get_user_from_token
from src.services.dependencies import get_db


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai định dạng Bearer token")
    try:
        return get_user_from_token(token.strip(), conn)
    except InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def require_student_access(
    user: dict, *, student_id: Optional[int] = None, student_code: Optional[str] = None
) -> None:
    if user["role"] == "ADMIN":
        return
    if (
        user["role"] != "STUDENT"
        or user["student_id"] is None
        or (student_id is not None and student_id != user["student_id"])
        or (student_code is not None and student_code != user["student_code"])
    ):
        raise HTTPException(status_code=403, detail="Không có quyền truy cập hồ sơ sinh viên này")


def require_report_access(user: dict = Depends(get_current_user)):
    if user["role"] not in {"ADMIN", "ACADEMIC_AFFAIR"}:
        raise HTTPException(status_code=403, detail="Không có quyền xem hoặc xuất báo cáo")
