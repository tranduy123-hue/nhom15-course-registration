from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.api.dependencies import get_current_user, get_db
from src.services.course_service import (
    AdminError,
    create_section,
    delete_section,
    list_admin_sections,
    get_registration_window,
    update_registration_window,
    update_section_details,
)

router = APIRouter(prefix="/api/admin", tags=["Admin"])


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """RBAC Guard: Chỉ cho phép tài khoản có role == 'ADMIN'."""
    if str(current_user.get("role", "")).upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên (ADMIN) mới có quyền thực hiện thao tác này.",
        )
    return current_user


class SectionCreatePayload(BaseModel):
    course_id: int
    section_code: str = Field(..., min_length=2)
    max_capacity: int = Field(..., gt=0)
    day: str = Field(..., min_length=2)
    start: int = Field(..., ge=1, le=15)
    end: int = Field(..., ge=1, le=15)
    room: str = Field(..., min_length=1)
    lecturer: str = Field(..., min_length=1)
    semester: str = "2026-1"


class SectionUpdatePayload(BaseModel):
    version: int  # phiên bản client đã đọc
    room: Optional[str] = None
    lecturer: Optional[str] = None
    day: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None
    schedule: Optional[str] = None
    max_capacity: Optional[int] = None
    status: Optional[str] = None


class RegistrationWindowPayload(BaseModel):
    is_open: bool
    start_time: Optional[str] = None
    end_time: Optional[str] = None


@router.get("/sections")
def api_list_sections(db=Depends(get_db), admin_user: dict = Depends(require_admin)):
    return list_admin_sections(db)


@router.delete("/sections/{section_id}")
def api_delete_section(
    section_id: int,
    version: int,
    db=Depends(get_db),
    admin_user: dict = Depends(require_admin),
):
    try:
        delete_section(db, section_id, version)
    except AdminError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    return {"success": True, "section_id": section_id}


@router.post("/sections", status_code=status.HTTP_201_CREATED)
def api_create_section(
    payload: SectionCreatePayload,
    db=Depends(get_db),
    admin_user: dict = Depends(require_admin),
):
    try:
        return create_section(
            db=db,
            course_id=payload.course_id,
            section_code=payload.section_code,
            max_capacity=payload.max_capacity,
            day=payload.day,
            start=payload.start,
            end=payload.end,
            room=payload.room,
            lecturer=payload.lecturer,
            semester=payload.semester,
        )
    except AdminError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/sections/{section_id}")
@router.patch("/sections/{section_id}")
def api_update_section(
    section_id: int,
    payload: SectionUpdatePayload,
    db=Depends(get_db),
    admin_user: dict = Depends(require_admin),
):
    try:
        return update_section_details(
            db=db,
            section_id=section_id,
            room=payload.room,
            lecturer=payload.lecturer,
            day=payload.day,
            start=payload.start,
            end=payload.end,
            schedule=payload.schedule,
            max_capacity=payload.max_capacity,
            status=payload.status,
            version=payload.version,
        )
    except AdminError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/registration-window")
def api_get_registration_window(
    db=Depends(get_db),
    admin_user: dict = Depends(require_admin),
):
    return get_registration_window(db)


@router.put("/registration-window")
def api_update_registration_window(
    payload: RegistrationWindowPayload,
    db=Depends(get_db),
    admin_user: dict = Depends(require_admin),
):
    try:
        return update_registration_window(
            db=db,
            is_open=payload.is_open,
            start_time=payload.start_time,
            end_time=payload.end_time,
            updated_by=admin_user.get("username") or admin_user.get("email"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))