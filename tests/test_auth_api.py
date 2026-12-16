"""Integration tests for US1 Auth FastAPI endpoints (DKMH-14)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from src.services.auth_service import AuthService  # noqa: E402
from app.main import _open_sqlite_connection  # noqa: E402


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    db_file = tmp_path / "auth_test.db"
    monkeypatch.setenv("CRMS_DB_PATH", str(db_file))
    with TestClient(app) as client:
        yield client, str(db_file)


def test_register_login_and_me_flow(auth_client):
    client, _ = auth_client
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "sv_duy",
            "password": "Password123!",
            "full_name": "Trần Duy",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "STUDENT"

    dup = client.post(
        "/api/auth/register",
        json={
            "username": "sv_duy",
            "password": "Password123!",
            "full_name": "Trần Duy",
        },
    )
    assert dup.status_code == 409

    login_res = client.post(
        "/api/auth/login",
        json={"username": "sv_duy", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert login_res.json()["token_type"] == "bearer"

    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "sv_duy"
    assert me_res.json()["student_code"] is None
    assert client.get("/api/students", headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_register_admin_requires_admin_token(auth_client):
    client, db_file = auth_client
    unauth = client.post(
        "/api/auth/register",
        json={
            "username": "fake_admin",
            "password": "Password123!",
            "full_name": "Fake Admin",
            "role": "ADMIN",
        },
    )
    assert unauth.status_code == 403

    conn = _open_sqlite_connection(db_file)
    AuthService(conn).register_user("root_admin", "RootPass123!", "ADMIN", "Root Admin")
    conn.close()

    token = client.post(
        "/api/auth/login",
        json={"username": "root_admin", "password": "RootPass123!"},
    ).json()["access_token"]

    ok = client.post(
        "/api/auth/register",
        json={
            "username": "sub_admin",
            "password": "Password123!",
            "full_name": "Sub Admin",
            "role": "ADMIN",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok.status_code == 201
    assert ok.json()["role"] == "ADMIN"


def test_login_lockout_after_five_failures_and_invalid_token(auth_client):
    client, _ = auth_client
    client.post(
        "/api/auth/register",
        json={
            "username": "sv_lock",
            "password": "Correct123!",
            "full_name": "Sinh Viên Lock",
        },
    )

    for _ in range(4):
        res = client.post("/api/auth/login", json={"username": "sv_lock", "password": "Wrong"})
        assert res.status_code == 401

    locked = client.post("/api/auth/login", json={"username": "sv_lock", "password": "Wrong"})
    assert locked.status_code == 423

    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.tok.en"}).status_code == 401
