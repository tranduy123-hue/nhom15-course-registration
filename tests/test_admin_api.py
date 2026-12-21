import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db
from src.services.main import app
from src.services.connection import DatabaseManager
from src.services.course_service import assert_registration_open
from src.services.registration_service import RegistrationService


@pytest.fixture
def test_db(tmp_path) -> DatabaseManager:
    db_file = tmp_path / "test_admin_api.db"
    manager = DatabaseManager(db_file)
    manager.init_schema()

    conn = manager.get_connection()
    try:
        conn.execute(
            """
            INSERT INTO students (id, student_code, full_name, email, major, academic_year)
            VALUES (1, '25S1020032', 'Phan Văn Hào', '25s1020032@hueuni.edu.vn', 'Sư phạm Tin học', 2)
            """
        )
        conn.execute(
            """
            INSERT INTO courses (id, course_code, course_name, credits, department)
            VALUES (1, 'TIN101', 'Cơ sở lập trình', 3, 'Khoa Tin học')
            """
        )
        conn.execute(
            """
            INSERT INTO class_sections (
                id, section_code, course_id, semester, max_capacity, enrolled_count,
                day_of_week, start_period, end_period, schedule, room, lecturer, status
            )
            VALUES (
                10, 'TIN101.01', 1, '2026-1', 40, 25,
                2, 1, 3, 'Thứ 2 (Tiết 1-3)', 'A101', 'TS. Nguyễn Văn A', 'OPEN'
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    return manager


def _make_client(db: DatabaseManager, user_payload: dict | None = None) -> TestClient:
    app.dependency_overrides[get_db] = lambda: db
    if user_payload is not None:
        app.dependency_overrides[get_current_user] = lambda: user_payload
    return TestClient(app)


@pytest.fixture(autouse=True)
def cleanup_overrides():
    yield
    app.dependency_overrides.clear()


def test_unauthenticated_and_student_forbidden_on_admin_endpoints(test_db: DatabaseManager):
    # 1. Không có token -> 401 Unauthorized
    anon_client = _make_client(test_db, user_payload=None)
    assert anon_client.get("/api/admin/registration-window").status_code == 401

    # 2. Tài khoản STUDENT -> 403 Forbidden trên mọi endpoint /api/admin/*
    student_user = {"id": 2, "username": "25s1020032", "role": "STUDENT"}
    student_client = _make_client(test_db, student_user)

    res_post = student_client.post(
        "/api/admin/sections",
        json={
            "course_id": 1,
            "section_code": "TIN101.09",
            "max_capacity": 40,
            "day": "Thứ 3",
            "start": 1,
            "end": 3,
            "room": "B101",
            "lecturer": "ThS. Trần B",
        },
    )
    assert res_post.status_code == 403

    res_put = student_client.put("/api/admin/sections/10", json={"max_capacity": 50})
    assert res_put.status_code == 403

    assert student_client.get("/api/admin/registration-window").status_code == 403
    assert (
        student_client.put("/api/admin/registration-window", json={"is_open": False}).status_code
        == 403
    )


def test_admin_create_and_update_section_ac7_2(test_db: DatabaseManager):
    admin_user = {"id": 1, "username": "admin", "role": "ADMIN"}
    client = _make_client(test_db, admin_user)

    # 1. ADMIN mở lớp học phần mới -> 201 Created
    res_create = client.post(
        "/api/admin/sections",
        json={
            "course_id": 1,
            "section_code": "TIN101.02",
            "max_capacity": 35,
            "day": "Thứ 4",
            "start": 4,
            "end": 6,
            "room": "C202",
            "lecturer": "TS. Lê Thị C",
        },
    )
    assert res_create.status_code == 201
    created = res_create.json()
    assert created["section_code"] == "TIN101.02"
    assert created["max_capacity"] == 35

    # 2. ADMIN cập nhật phòng, giảng viên, lịch và tăng sĩ số tối đa -> 200 OK
    res_update = client.put(
        "/api/admin/sections/10",
        json={
            "version": 1,
            "room": "A305",
            "lecturer": "PGS. Hoàng Văn D",
            "schedule": "Thứ 5 (Tiết 7-9)",
            "max_capacity": 55,
        },
    )
    assert res_update.status_code == 200
    updated = res_update.json()
    assert updated["room"] == "A305"
    assert updated["lecturer"] == "PGS. Hoàng Văn D"
    assert updated["schedule"] == "Thứ 5 (Tiết 7-9)"
    assert updated["max_capacity"] == 55

    # 3. AC7.2: Chặn giảm max_capacity thấp hơn enrolled_count hiện tại (25) -> 400 Bad Request
    res_invalid = client.put("/api/admin/sections/10", json={"version": 2, "max_capacity": 20})
    assert res_invalid.status_code == 400
    assert "enrolled_count" in res_invalid.json()["detail"]


def test_admin_registration_window_toggle_and_enforcement_ac7_3(test_db: DatabaseManager):
    admin_user = {"id": 1, "username": "admin", "role": "ADMIN"}
    client = _make_client(test_db, admin_user)

    # 1. ADMIN đóng cổng đăng ký
    res_close = client.put(
        "/api/admin/registration-window",
        json={
            "is_open": False,
            "start_time": "2026-12-01T00:00:00Z",
            "end_time": "2026-12-15T23:59:59Z",
        },
    )
    assert res_close.status_code == 200
    assert res_close.json()["is_open"] is False

    # 2. Kiểm tra GET /api/admin/registration-window trả về trạng thái đóng
    res_get = client.get("/api/admin/registration-window")
    assert res_get.status_code == 200
    assert res_get.json()["is_open"] is False

    # 3. Khi cổng đóng, sinh viên đăng ký hoặc hủy học phần đều bị chặn (PermissionError)
    with pytest.raises(PermissionError, match="ĐÓNG"):
        assert_registration_open(test_db)

    conn = test_db.get_connection()
    try:
        reg_service = RegistrationService(conn)
        with pytest.raises(PermissionError, match="ĐÓNG"):
            reg_service.register_course(student_id=1, section_id=10)
    finally:
        conn.close()

    # 4. ADMIN mở lại cổng đăng ký -> sinh viên đăng ký thành công
    res_open = client.put(
        "/api/admin/registration-window",
        json={"is_open": True, "start_time": None, "end_time": None},
    )
    assert res_open.status_code == 200
    assert res_open.json()["is_open"] is True

    conn = test_db.get_connection()
    try:
        reg_service = RegistrationService(conn)
        result = reg_service.register_course(student_id=1, section_id=10)
        assert result.success is True
    finally:
        conn.close()