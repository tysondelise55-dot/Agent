from __future__ import annotations

from config.schema import CourseConfig
from providers.base import BookingProvider


class GolfNowProvider(BookingProvider):
    """
    GolfNow (NBC Sports Golf) Partner API integration.

    GolfNow is the largest online tee time marketplace in North America,
    used at thousands of courses. Courses on GolfNow can expose live
    inventory through the partner API.

    API base: https://api.golfnow.com/v1

    Authentication:
        API key in request header: X-Api-Key: {golfnow_api_key}
        Partner access requires approval from GolfNow.

    Required booking_provider_config fields:
        golfnow_course_id  — GolfNow facility/course identifier
        golfnow_api_key    — Partner API key (issued by GolfNow)

    Key endpoints:
        GET  /courses/{course_id}/teetimes
             Params: date (YYYY-MM-DD), players
             Returns: list of available tee time objects with price, availability

        POST /courses/{course_id}/reservations
             Body: {teetime_id, players, customer: {name, email, phone},
                    payment_method_id (if prepaid required)}
             Returns: {reservation_id, confirmation_number, tee_time, total_price}

        GET  /reservations/{confirmation_number}
             Returns: full reservation details

        DELETE /reservations/{confirmation_number}
               Cancels the reservation (subject to course cancellation policy).
    """

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        raise NotImplementedError(
            "GolfNow integration is not yet implemented for this deployment. "
            "See providers/golfnow.py for the full API specification."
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
