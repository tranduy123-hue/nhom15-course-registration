import os
from typing import Optional
from fastapi import Header, HTTPException, status

from src.services.connection import DatabaseManager
# Nếu dự án bạn đã có hàm giải mã token/session ở auth_service, hãy import vào đây:
# from src.services.auth_service import decode_access_token


def get_db() -> DatabaseManager:
    db_path = os.getenv("DB_PATH", "course_registration.db")
    return DatabaseManager(db_path)


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> dict:
    """
    Lấy thông tin user đang đăng nhập từ Header Authorization: Bearer <token>.
    Khi chạy pytest, dependency này sẽ được override bằng user giả lập (ADMIN / STUDENT).
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Thiếu token xác thực (Bearer token).",
        )
    token = authorization.removeprefix("Bearer ").strip()
    # Nếu nhóm bạn dùng JWT / session token trong auth_service, gọi hàm verify ở đây.
    # Ví dụ mặc định hỗ trợ đọc payload từ auth_service:
    from src.services.auth_service import get_user_from_token  # đổi tên hàm cho khớp auth_service của nhóm

    user = get_user_from_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không hợp lệ hoặc đã hết hạn.",
        )
    return dict(user)