import sqlite3

import pytest

from app.repository import SQLiteRepository, seed_repository
from src.services.connection import SCHEMA_DDL
from src.services.registration_service import RegistrationService
from tests.sqlite_seed import seed_sample


@pytest.fixture
def repo():
    """Repository in-memory (chỉ để test logic thuần / giao diện Repository)."""
    return seed_repository()


@pytest.fixture
def sqlite_conn():
    """SQLite in-memory với SCHEMA_DDL chuẩn (6 bảng) + dữ liệu mẫu."""
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_DDL)
    seed_sample(conn, active_status="REGISTERED")
    yield conn
    conn.close()


@pytest.fixture
def sqlite_repo(sqlite_conn):
    return SQLiteRepository(sqlite_conn)


@pytest.fixture
def legacy_conn():
    """SQLite có bảng do ``RegistrationService`` tự tạo (status ``ENROLLED``) + 2 bảng bổ sung
    từ ``SCHEMA_DDL`` - đúng như cơ sở dữ liệu mà API thật đang dùng."""
    conn = sqlite3.connect(":memory:")
    RegistrationService(conn)
    conn.executescript(SCHEMA_DDL)
    seed_sample(conn, active_status="ENROLLED")
    yield conn
    conn.close()
