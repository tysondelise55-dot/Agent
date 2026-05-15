from __future__ import annotations

from config.schema import CourseConfig
from providers.base import BookingProvider


class ForeUpProvider(BookingProvider):
    """
    ForeUp (TeeItUp) REST API integration.

    ForeUp is one of the most widely-used tee sheet systems at public golf
    courses in the US. Lightspeed acquired ForeUp in 2021.

    API base: https://foreupsoftware.com/index.php/api

    Authentication:
        POST /booking/login
        Body:  {"username": ..., "password": ..., "booking_class_id": ...}
        Returns: {"token": "...", "user_id": "..."}
        Token is passed as a query param (?token=...) on subsequent requests.

    Required booking_provider_config fields:
        foreup_facility_id       — ForeUp numeric facility/course ID
        foreup_booking_class_id  — Booking class (green fee type) ID
        foreup_username          — ForeUp account username
        foreup_password          — ForeUp account password

    Key endpoints:
        GET  /booking/times/available
             Params: date (MM-DD-YYYY), booking_class_id, facility_id, token
             Returns: list of {time, available_spots, green_fee, booking_id}

        POST /booking/times/book
             Body: {date, time, players, customers: [{name, email, phone}],
                    booking_class_id, facility_id, token}
             Returns: {reservation_id, confirmation_code}

        GET  /booking/reservations
             Params: token, facility_id, confirmation_code (or date + customer info)
             Returns: reservation details

        DELETE /booking/times/{reservation_id}
               Params: token
               Cancels the reservation.
    """

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        raise NotImplementedError(
            "ForeUp integration is not yet implemented for this deployment. "
            "See providers/foreup.py for the full API specification."
        )

    async def check_availability(self, date: str, time: str = "") -> str:
        raise NotImplementedError

    async def book_tee_time(self, date, time, players, customer_name,
                            customer_phone="", customer_email="",
                            cart=False, notes="") -> str:
        raise NotImplementedError

    async def cancel_tee_time(self, confirmation_code="", customer_name="", date="") -> str:
        raise NotImplementedError

    async def get_booking_info(self, confirmation_code="", customer_name="", date="") -> str:
        raise NotImplementedError
