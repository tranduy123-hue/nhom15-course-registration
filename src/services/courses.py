import sqlite3
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from src.services.dependencies import get_db
from src.services.course_service import (
    get_open_sections,
    get_section_detail,
    search_courses,
)

router = APIRouter(prefix="/api", tags=["Courses & Sections"])


@router.get("/courses", response_model=List[Dict[str, Any]])
def api_search_courses(
    keyword: str = Query(default="", description="Từ khóa tìm kiếm theo mã hoặc tên môn học"),
    db: sqlite3.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    return search_courses(db=db, keyword=keyword)


@router.get("/sections", response_model=List[Dict[str, Any]])
def api_get_open_sections(
    semester: str = Query(default="2026-1", description="Mã học kỳ (ví dụ: 2026-1)"),
    department: Optional[str] = Query(default=None, description="Tên khoa cần lọc"),
    course_code: Optional[str] = Query(default=None, description="Mã môn học cần lọc"),
    db: sqlite3.Connection = Depends(get_db),
) -> List[Dict[str, Any]]:
    return get_open_sections(
        db=db,
        semester=semester,
        department=department,
        course_code=course_code,
    )


@router.get("/sections/{section_id}", response_model=Dict[str, Any])
def api_get_section_detail(
    section_id: int,
    db: sqlite3.Connection = Depends(get_db),
) -> Dict[str, Any]:
    section = get_section_detail(db=db, section_id=section_id)
    if section is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy lớp học phần id={section_id}")
    return section