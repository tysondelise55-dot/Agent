from __future__ import annotations

import asyncio
import random
import sqlite3
import string
from contextlib import contextmanager
from datetime import datetime, timedelta

from config.schema import CourseConfig
from providers.base import BookingProvider


class LocalSQLiteProvider(BookingProvider):
    """
    SQLite-backed booking provider. Stores all tee time reservations in a
    local .db file — ideal for courses without an existing booking system.
    """

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        self.schedule = config.schedule
        self.prefix = config.booking_provider.confirmation_prefix
        self.db_path = config.booking_provider.db_path or f"bookings_{config.id}.db"
        self._init_db()

    # ------------------------------------------------------------------
    # Public async interface (wraps sync SQLite calls in a thread)
    # ------------------------------------------------------------------

    async def check_availability(self, date: str, time: str = "") -> str:
        return await asyncio.to_thread(self._check_availability, date, time)

    async def book_tee_time(
        self,
        date: str,
        time: str,
        players: int,
        customer_name: str,
        customer_phone: str = "",
        customer_email: str = "",
        cart: bool = False,
        notes: str = "",
    ) -> str:
        return await asyncio.to_thread(
            self._book_tee_time,
            date, time, players, customer_name,
            customer_phone, customer_email, cart, notes,
        )

    async def cancel_tee_time(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        return await asyncio.to_thread(self._cancel_tee_time, confirmation_code, customer_name, date)

    async def get_booking_info(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        return await asyncio.to_thread(self._get_booking_info, confirmation_code, customer_name, date)

    # ------------------------------------------------------------------
    # Sync implementations
    # ------------------------------------------------------------------

    def _check_availability(self, date: str, time: str) -> str:
        try:
            target = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return "Invalid date format. Please use YYYY-MM-DD, for example 2026-05-20."

        today = datetime.now().date()
        if target < today:
            return "That date is in the past. Please choose a future date."
        max_days = self.schedule.max_advance_days
        if (target - today).days > max_days:
            furthest = (today + timedelta(days=max_days)).strftime("%A, %B %d")
            return (
                f"Tee times can only be booked up to {max_days} days in advance. "
                f"The furthest available date is {furthest}."
            )

        first = self._first_tee_time(target)
        all_times = self._generate_tee_times(first)

        with self._get_db() as conn:
            rows = conn.execute(
                "SELECT time FROM bookings WHERE date = ? AND status = 'confirmed'",
                (date,),
            ).fetchall()
        booked = {r["time"] for r in rows}

        if time:
            if time not in all_times:
                return (
                    f"{time} is not a valid tee time. Times run from {first} to "
                    f"{self.schedule.last_time} in {self.schedule.interval_minutes}-minute intervals."
                )
            if time in booked:
                return f"Sorry, {time} on {date} is already taken. Would you like me to find the next available slot?"
            return f"{time} on {self._fmt_date(date)} is available."

        available = [t for t in all_times if t not in booked]
        if not available:
            return f"No tee times are available on {self._fmt_date(date)}."

        morning = [t for t in available if t < "12:00"]
        afternoon = [t for t in available if t >= "12:00"]
        parts = []
        if morning:
            sample = morning[:6]
            parts.append("Morning: " + ", ".join(sample) + (f" and {len(morning) - 6} more" if len(morning) > 6 else ""))
        if afternoon:
            sample = afternoon[:6]
            parts.append("Afternoon: " + ", ".join(sample) + (f" and {len(afternoon) - 6} more" if len(afternoon) > 6 else ""))

        return f"Available tee times on {self._fmt_date(date)}: " + ". ".join(parts) + "."

    def _book_tee_time(
        self,
        date: str,
        time: str,
        players: int,
        customer_name: str,
        customer_phone: str,
        customer_email: str,
        cart: bool,
        notes: str,
    ) -> str:
        try:
            target = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return "Invalid date format. Please use YYYY-MM-DD."

        today = datetime.now().date()
        if target < today:
            return "That date is in the past. Please choose a future date."
        max_days = self.schedule.max_advance_days
        if (target - today).days > max_days:
            furthest = (today + timedelta(days=max_days)).strftime("%A, %B %d")
            return (
                f"Tee times can only be booked up to {max_days} days in advance. "
                f"The furthest you can book is {furthest}."
            )

        try:
            datetime.strptime(time, "%H:%M")
        except ValueError:
            return "Invalid time format. Please use HH:MM in 24-hour format, for example 09:30."

        first = self._first_tee_time(target)
        all_times = self._generate_tee_times(first)
        if time not in all_times:
            return (
                f"{time} is not a valid tee time slot. Times start at {first} in "
                f"{self.schedule.interval_minutes}-minute intervals through {self.schedule.last_time}."
            )

        players = int(players)
        if not (1 <= players <= self.schedule.max_players):
            return f"Number of players must be between 1 and {self.schedule.max_players}."

        if not customer_name.strip():
            return "A name is required to complete the booking."

        with self._get_db() as conn:
            taken = conn.execute(
                "SELECT id FROM bookings WHERE date = ? AND time = ? AND status = 'confirmed'",
                (date, time),
            ).fetchone()
            if taken:
                return (
                    f"Sorry, {time} on {self._fmt_date(date)} is already booked. "
                    "Would you like me to check other available times?"
                )

            code = self._unique_code(conn)
            conn.execute(
                """
                INSERT INTO bookings
                    (confirmation_code, customer_name, customer_phone, customer_email,
                     date, time, players, cart, status, created_at, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
                """,
                (
                    code, customer_name.strip(), customer_phone, customer_email,
                    date, time, players, int(cart),
                    datetime.now().isoformat(), notes,
                ),
            )

        cart_str = " with a cart" if cart else ""
        return (
            f"Tee time booked! Your confirmation code is {' '.join(code)}. "
            f"{players} player{'s' if players > 1 else ''}{cart_str} on {self._fmt_date(date)} at {time}. "
            f"Booked under {customer_name.strip()}. "
            f"Please arrive at least 15 minutes early. We look forward to seeing you at {self.config.name}!"
        )

    def _cancel_tee_time(self, confirmation_code: str, customer_name: str, date: str) -> str:
        with self._get_db() as conn:
            if confirmation_code.strip():
                booking = conn.execute(
                    "SELECT * FROM bookings WHERE confirmation_code = ? AND status = 'confirmed'",
                    (confirmation_code.strip().upper(),),
                ).fetchone()
            elif customer_name.strip() and date.strip():
                booking = conn.execute(
                    "SELECT * FROM bookings WHERE LOWER(customer_name) = LOWER(?) AND date = ? AND status = 'confirmed'",
                    (customer_name.strip(), date.strip()),
                ).fetchone()
            else:
                return (
                    "To cancel I'll need either your confirmation code, "
                    "or both your name and the date of your booking. Which do you have?"
                )

            if not booking:
                return (
                    "I couldn't find an active booking with that information. "
                    f"Please double-check your confirmation code, or call the pro shop at {self.config.phone}."
                )

            conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking["id"],))

        return (
            f"Done — booking {booking['confirmation_code']} has been cancelled. "
            f"That was {booking['time']} on {self._fmt_date(booking['date'])} for {booking['customer_name']}. "
            f"We hope to see you again at {self.config.name} soon!"
        )

    def _get_booking_info(self, confirmation_code: str, customer_name: str, date: str) -> str:
        with self._get_db() as conn:
            if confirmation_code.strip():
                booking = conn.execute(
                    "SELECT * FROM bookings WHERE confirmation_code = ?",
                    (confirmation_code.strip().upper(),),
                ).fetchone()
            elif customer_name.strip() and date.strip():
                booking = conn.execute(
                    "SELECT * FROM bookings WHERE LOWER(customer_name) = LOWER(?) AND date = ?",
                    (customer_name.strip(), date.strip()),
                ).fetchone()
            else:
                return "Please provide your confirmation code, or your name and booking date."

        if not booking:
            return (
                "No booking found with that information. "
                f"Please check your confirmation code or call us at {self.config.phone}."
            )

        status_tag = " [CANCELLED]" if booking["status"] == "cancelled" else ""
        cart_tag = " with cart" if booking["cart"] else ""
        return (
            f"Booking {booking['confirmation_code']}{status_tag}: "
            f"{booking['customer_name']}, "
            f"{booking['players']} player{'s' if booking['players'] > 1 else ''}{cart_tag}, "
            f"{self._fmt_date(booking['date'])} at {booking['time']}."
        )

    # ------------------------------------------------------------------
    # Database helpers
    # ------------------------------------------------------------------

    def _init_db(self) -> None:
        with self._get_db() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS bookings (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    confirmation_code TEXT UNIQUE NOT NULL,
                    customer_name    TEXT NOT NULL,
                    customer_phone   TEXT DEFAULT '',
                    customer_email   TEXT DEFAULT '',
                    date             TEXT NOT NULL,
                    time             TEXT NOT NULL,
                    players          INTEGER NOT NULL DEFAULT 1,
                    cart             INTEGER NOT NULL DEFAULT 0,
                    status           TEXT NOT NULL DEFAULT 'confirmed',
                    created_at       TEXT NOT NULL,
                    notes            TEXT DEFAULT ''
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_date_time ON bookings(date, time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_code ON bookings(confirmation_code)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_name_date ON bookings(customer_name, date)")

    @contextmanager
    def _get_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _unique_code(self, conn) -> str:
        for _ in range(10):
            digits = "".join(random.choices(string.digits, k=6))
            code = f"{self.prefix}{digits}"
            if not conn.execute("SELECT id FROM bookings WHERE confirmation_code = ?", (code,)).fetchone():
                return code
        raise RuntimeError("Could not generate a unique confirmation code")

    # ------------------------------------------------------------------
    # Tee time schedule helpers
    # ------------------------------------------------------------------

    def _first_tee_time(self, date) -> str:
        is_weekend = date.weekday() >= 5
        return self.schedule.first_time_weekend if is_weekend else self.schedule.first_time_weekday

    def _generate_tee_times(self, first: str) -> list[str]:
        last = self.schedule.last_time
        h, m = int(first[:2]), int(first[3:])
        end_h, end_m = int(last[:2]), int(last[3:])
        current = datetime(2000, 1, 1, h, m)
        end = datetime(2000, 1, 1, end_h, end_m)
        interval = timedelta(minutes=self.schedule.interval_minutes)
        times = []
        while current <= end:
            times.append(current.strftime("%H:%M"))
            current += interval
        return times

    @staticmethod
    def _fmt_date(date_str: str) -> str:
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A, %B %d, %Y")
        except ValueError:
            return date_str
