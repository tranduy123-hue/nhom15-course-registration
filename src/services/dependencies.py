import os
import sqlite3
from typing import Generator

from src.services.auth_service import AuthService
from src.services.connection import DatabaseManager, seed_sample_data


def get_db_manager() -> DatabaseManager:
    db_path = os.environ.get("CRMS_DB_PATH", "course_registration.db")
    return DatabaseManager(db_path)


def init_app_db() -> None:
    db_manager = get_db_manager()
    db_manager.init_schema()
    seed_sample_data(db_manager)


def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = get_db_manager().get_connection()
    try:
        conn.executescript(
            "PRAGMA foreign_keys = ON;"
        )
        DatabaseManager(os.environ.get("CRMS_DB_PATH", "course_registration.db")).init_schema(conn)
        AuthService(conn)
        yield conn
    finally:
        conn.close()
