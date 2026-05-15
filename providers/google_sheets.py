from __future__ import annotations

import asyncio
import json
import os
import random
import string
from datetime import datetime, timedelta

import gspread
from google.oauth2.service_account import Credentials

from config.schema import CourseConfig
from providers.base import BookingProvider

_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
_COLUMNS = [
    "confirmation_code", "customer_name", "customer_phone", "customer_email",
    "date", "time", "players", "cart", "status", "created_at", "notes",
]


class GoogleSheetsProvider(BookingProvider):
    """
    Google Sheets booking provider — ideal for sales demos.

    Golf course staff can watch bookings appear in a shared spreadsheet in
    real time during a demo call, with no additional software needed.

    Setup:
    1. Create a Google Sheet with the header row:
       confirmation_code | customer_name | customer_phone | customer_email |
       date | time | players | cart | status | created_at | notes
    2. Create a Google Service Account and download the JSON key.
    3. Share the spreadsheet with the service account email (Editor access).
    4. Set GOOGLE_SERVICE_ACCOUNT_JSON env var to the JSON string (or file path).
    5. Set spreadsheet_id in booking_provider_config.
    """

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        self.schedule = config.schedule
        self.prefix = config.booking_provider.confirmation_prefix
        self._ws = self._connect(config)

    @staticmethod
    def _connect(config: CourseConfig) -> gspread.Worksheet:
        sa_raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        if not sa_raw:
            raise RuntimeError(
                "GOOGLE_SERVICE_ACCOUNT_JSON is not set. "
                "Set it to your Google Service Account JSON string or file path."
            )
        if sa_raw.startswith("{"):
            sa_info = json.loads(sa_raw)
        else:
            with open(sa_raw) as f:
                sa_info = json.load(f)

        creds = Credentials.from_service_account_info(sa_info, scopes=_SCOPES)
        client = gspread.authorize(creds)
        spreadsheet_id = config.booking_provider.spreadsheet_id
        if not spreadsheet_id:
            raise RuntimeError("booking_provider.spreadsheet_id is required for google_sheets provider.")
        sheet_name = config.booking_provider.sheet_name
        return client.open_by_key(spreadsheet_id).worksheet(sheet_name)

    # ------------------------------------------------------------------
    # Public async interface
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
        booked = self._booked_times_for_date(date)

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

        if time in self._booked_times_for_date(date):
            return (
                f"Sorry, {time} on {self._fmt_date(date)} is already booked. "
                "Would you like me to check other available times?"
            )

        code = self._unique_code()
        self._ws.append_row([
            code,
            customer_name.strip(),
            customer_phone,
            customer_email,
            date,
            time,
            players,
            "Yes" if cart else "No",
            "confirmed",
            datetime.now().isoformat(),
            notes,
        ])

        cart_str = " with a cart" if cart else ""
        return (
            f"Tee time booked! Your confirmation code is {' '.join(code)}. "
            f"{players} player{'s' if players > 1 else ''}{cart_str} on {self._fmt_date(date)} at {time}. "
            f"Booked under {customer_name.strip()}. "
            f"Please arrive at least 15 minutes early. We look forward to seeing you at {self.config.name}!"
        )

    def _cancel_tee_time(self, confirmation_code: str, customer_name: str, date: str) -> str:
        rows = self._ws.get_all_records()

        if confirmation_code.strip():
            code_upper = confirmation_code.strip().upper()
            match = next(
                (r for r in rows if r["confirmation_code"].upper() == code_upper and r["status"] == "confirmed"),
                None,
            )
        elif customer_name.strip() and date.strip():
            match = next(
                (
                    r for r in rows
                    if r["customer_name"].lower() == customer_name.strip().lower()
                    and r["date"] == date.strip()
                    and r["status"] == "confirmed"
                ),
                None,
            )
        else:
            return (
                "To cancel I'll need either your confirmation code, "
                "or both your name and the date of your booking. Which do you have?"
            )

        if not match:
            return (
                "I couldn't find an active booking with that information. "
                f"Please double-check your confirmation code, or call the pro shop at {self.config.phone}."
            )

        row_index = rows.index(match) + 2  # +1 for header, +1 for 1-based index
        status_col = _COLUMNS.index("status") + 1
        self._ws.update_cell(row_index, status_col, "cancelled")

        return (
            f"Done — booking {match['confirmation_code']} has been cancelled. "
            f"That was {match['time']} on {self._fmt_date(match['date'])} for {match['customer_name']}. "
            f"We hope to see you again at {self.config.name} soon!"
        )

    def _get_booking_info(self, confirmation_code: str, customer_name: str, date: str) -> str:
        rows = self._ws.get_all_records()

        if confirmation_code.strip():
            code_upper = confirmation_code.strip().upper()
            match = next((r for r in rows if r["confirmation_code"].upper() == code_upper), None)
        elif customer_name.strip() and date.strip():
            match = next(
                (
                    r for r in rows
                    if r["customer_name"].lower() == customer_name.strip().lower()
                    and r["date"] == date.strip()
                ),
                None,
            )
        else:
            return "Please provide your confirmation code, or your name and booking date."

        if not match:
            return (
                "No booking found with that information. "
                f"Please check your confirmation code or call us at {self.config.phone}."
            )

        status_tag = " [CANCELLED]" if match["status"] == "cancelled" else ""
        cart_tag = " with cart" if str(match["cart"]).lower() in ("yes", "true", "1") else ""
        players = match["players"]
        return (
            f"Booking {match['confirmation_code']}{status_tag}: "
            f"{match['customer_name']}, "
            f"{players} player{'s' if int(players) != 1 else ''}{cart_tag}, "
            f"{self._fmt_date(match['date'])} at {match['time']}."
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _booked_times_for_date(self, date: str) -> set[str]:
        rows = self._ws.get_all_records()
        return {r["time"] for r in rows if r["date"] == date and r["status"] == "confirmed"}

    def _unique_code(self) -> str:
        existing = {r["confirmation_code"] for r in self._ws.get_all_records()}
        for _ in range(20):
            digits = "".join(random.choices(string.digits, k=6))
            code = f"{self.prefix}{digits}"
            if code not in existing:
                return code
        raise RuntimeError("Could not generate a unique confirmation code")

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
