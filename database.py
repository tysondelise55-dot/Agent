import os
import random
import sqlite3
import string
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.getenv("DATABASE_PATH", "bookings.db")


def init_db() -> None:
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                confirmation_code TEXT    UNIQUE NOT NULL,
                customer_name     TEXT    NOT NULL,
                customer_phone    TEXT    DEFAULT '',
                customer_email    TEXT    DEFAULT '',
                date              TEXT    NOT NULL,
                time              TEXT    NOT NULL,
                players           INTEGER NOT NULL DEFAULT 1,
                cart              INTEGER DEFAULT 0,
                status            TEXT    DEFAULT 'confirmed',
                created_at        TEXT    NOT NULL,
                notes             TEXT    DEFAULT ''
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_date_time     ON bookings(date, time)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_confirmation  ON bookings(confirmation_code)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_name_date     ON bookings(customer_name, date)")


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def generate_confirmation_code() -> str:
    return "BRK" + "".join(random.choices(string.digits, k=6))
