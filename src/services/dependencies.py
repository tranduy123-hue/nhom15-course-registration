import sqlite3
from typing import Generator
from src.services.connection import DatabaseManager, seed_sample_data

db_manager = DatabaseManager("data/course_registration.db")


def init_app_db() -> None:
    db_manager.init_schema()
    seed_sample_data(db_manager)


def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = db_manager.get_connection()
    try:
        yield conn
    finally:
        conn.close()