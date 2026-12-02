import pytest
from fastapi.testclient import TestClient
from src.api.dependencies import get_db
from src.api.main import app
from src.services.connection import DatabaseManager, seed_sample_data


@pytest.fixture
def api_client():
    manager = DatabaseManager(":memory:")
    conn = manager.get_connection()
    manager.init_schema(conn)
    seed_sample_data(conn)

    # Kiểm tra tính idempotent khi gọi seed_sample_data lần 2
    seed_sample_data(conn)

    def override_get_db():
        yield conn

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    conn.close()


def test_get_courses_endpoint(api_client):
    # Lấy toàn bộ môn học từ seed data
    res_all = api_client.get("/api/courses")
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert len(data_all) == 5

    # Tìm kiếm theo từ khóa không phân biệt hoa thường
    res_search = api_client.get("/api/courses", params={"keyword": "cơ sở"})
    assert res_search.status_code == 200
    codes = {item["course_code"] for item in res_search.json()}
    assert codes == {"TIN101", "TIN202"}


def test_get_sections_endpoint(api_client):
    # Lọc lớp học phần mở học kỳ 2026-1
    res = api_client.get("/api/sections", params={"semester": "2026-1"})
    assert res.status_code == 200
    sections = res.json()
    assert len(sections) == 5

    # Kiểm tra lớp TIN202.01 (35/35) có is_full = True và remaining_slots = 0
    tin202 = next(s for s in sections if s["section_code"] == "TIN202.01")
    assert tin202["remaining_slots"] == 0
    assert tin202["is_full"] is True
    assert tin202["schedule"] == "Thứ 4 (Tiết 1-3)"

    # Lọc theo khoa Toán
    res_math = api_client.get("/api/sections", params={"semester": "2026-1", "department": "Khoa Toán"})
    assert res_math.status_code == 200
    math_sections = res_math.json()
    assert len(math_sections) == 1
    assert math_sections[0]["section_code"] == "TOAN101.01"