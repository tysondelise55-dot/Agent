from datetime import datetime, timedelta

from database import generate_confirmation_code, get_db

TEE_TIME_INTERVAL_MINS = 10
FIRST_TEE_TIME_WEEKDAY = "07:00"
FIRST_TEE_TIME_WEEKEND = "06:00"
LAST_TEE_TIME = "18:30"
MAX_ADVANCE_DAYS = 5


def check_availability(date: str, time: str = "") -> str:
    try:
        target = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return "Invalid date format. Please use YYYY-MM-DD, for example 2026-05-20."

    today = datetime.now().date()
    if target < today:
        return "That date is in the past. Please choose a future date."
    if (target - today).days > MAX_ADVANCE_DAYS:
        furthest = (today + timedelta(days=MAX_ADVANCE_DAYS)).strftime("%A, %B %d")
        return f"Tee times can only be booked up to {MAX_ADVANCE_DAYS} days in advance. The furthest available date is {furthest}."

    is_weekend = target.weekday() >= 5
    first = FIRST_TEE_TIME_WEEKEND if is_weekend else FIRST_TEE_TIME_WEEKDAY
    all_times = _generate_tee_times(first, LAST_TEE_TIME)

    with get_db() as conn:
        rows = conn.execute(
            "SELECT time FROM bookings WHERE date = ? AND status = 'confirmed'",
            (date,),
        ).fetchall()
    booked = {r["time"] for r in rows}

    if time:
        if time not in all_times:
            return (
                f"{time} is not a valid tee time. Times run from {first} to {LAST_TEE_TIME} "
                f"in {TEE_TIME_INTERVAL_MINS}-minute intervals."
            )
        if time in booked:
            return f"Sorry, {time} on {date} is already taken. Would you like me to find the next available slot?"
        return f"{time} on {_fmt_date(date)} is available."

    available = [t for t in all_times if t not in booked]
    if not available:
        return f"No tee times are available on {_fmt_date(date)}."

    morning = [t for t in available if t < "12:00"]
    afternoon = [t for t in available if t >= "12:00"]

    parts = []
    if morning:
        sample = morning[:6]
        parts.append("Morning: " + ", ".join(sample) + (f" and {len(morning) - 6} more" if len(morning) > 6 else ""))
    if afternoon:
        sample = afternoon[:6]
        parts.append("Afternoon: " + ", ".join(sample) + (f" and {len(afternoon) - 6} more" if len(afternoon) > 6 else ""))

    return f"Available tee times on {_fmt_date(date)}: " + ". ".join(parts) + "."


def book_tee_time(
    date: str,
    time: str,
    players: int,
    customer_name: str,
    customer_phone: str = "",
    customer_email: str = "",
    cart: bool = False,
    notes: str = "",
) -> str:
    try:
        target = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return "Invalid date format. Please use YYYY-MM-DD."

    today = datetime.now().date()
    if target < today:
        return "That date is in the past. Please choose a future date."
    if (target - today).days > MAX_ADVANCE_DAYS:
        furthest = (today + timedelta(days=MAX_ADVANCE_DAYS)).strftime("%A, %B %d")
        return f"Tee times can only be booked up to {MAX_ADVANCE_DAYS} days in advance. The furthest you can book is {furthest}."

    try:
        datetime.strptime(time, "%H:%M")
    except ValueError:
        return "Invalid time format. Please use HH:MM in 24-hour format, for example 09:30."

    is_weekend = target.weekday() >= 5
    first = FIRST_TEE_TIME_WEEKEND if is_weekend else FIRST_TEE_TIME_WEEKDAY
    all_times = _generate_tee_times(first, LAST_TEE_TIME)

    if time not in all_times:
        return (
            f"{time} is not a valid tee time slot. Times start at {first} in "
            f"{TEE_TIME_INTERVAL_MINS}-minute intervals through {LAST_TEE_TIME}."
        )

    players = int(players)
    if not (1 <= players <= 4):
        return "Number of players must be between 1 and 4."

    if not customer_name.strip():
        return "A name is required to complete the booking."

    with get_db() as conn:
        taken = conn.execute(
            "SELECT id FROM bookings WHERE date = ? AND time = ? AND status = 'confirmed'",
            (date, time),
        ).fetchone()
        if taken:
            return (
                f"Sorry, {time} on {_fmt_date(date)} is already booked. "
                "Would you like me to check other available times?"
            )

        code = _unique_code(conn)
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
        f"{players} player{'s' if players > 1 else ''}{cart_str} on {_fmt_date(date)} at {time}. "
        f"Booked under {customer_name.strip()}. "
        "Please arrive at least 15 minutes early. We look forward to seeing you at Brookshire!"
    )


def cancel_tee_time(
    confirmation_code: str = "",
    customer_name: str = "",
    date: str = "",
) -> str:
    with get_db() as conn:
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
                "Please double-check your confirmation code, or call the pro shop at (317) 846-7431."
            )

        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking["id"],))

    return (
        f"Done — booking {booking['confirmation_code']} has been cancelled. "
        f"That was {booking['time']} on {_fmt_date(booking['date'])} for {booking['customer_name']}. "
        "We hope to see you again at Brookshire Golf Club soon!"
    )


def get_booking_info(
    confirmation_code: str = "",
    customer_name: str = "",
    date: str = "",
) -> str:
    with get_db() as conn:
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
            "Please check your confirmation code or call us at (317) 846-7431."
        )

    status_tag = " [CANCELLED]" if booking["status"] == "cancelled" else ""
    cart_tag = " with cart" if booking["cart"] else ""
    return (
        f"Booking {booking['confirmation_code']}{status_tag}: "
        f"{booking['customer_name']}, "
        f"{booking['players']} player{'s' if booking['players'] > 1 else ''}{cart_tag}, "
        f"{_fmt_date(booking['date'])} at {booking['time']}."
    )


def _generate_tee_times(first: str, last: str) -> list[str]:
    h, m = int(first[:2]), int(first[3:])
    end_h, end_m = int(last[:2]), int(last[3:])
    current = datetime(2000, 1, 1, h, m)
    end = datetime(2000, 1, 1, end_h, end_m)
    interval = timedelta(minutes=TEE_TIME_INTERVAL_MINS)
    times = []
    while current <= end:
        times.append(current.strftime("%H:%M"))
        current += interval
    return times


def _fmt_date(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A, %B %d, %Y")
    except ValueError:
        return date_str


def _unique_code(conn) -> str:
    for _ in range(10):
        code = generate_confirmation_code()
        if not conn.execute("SELECT id FROM bookings WHERE confirmation_code = ?", (code,)).fetchone():
            return code
    raise RuntimeError("Could not generate a unique confirmation code")
