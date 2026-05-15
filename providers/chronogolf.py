from __future__ import annotations

from config.schema import CourseConfig
from providers.base import BookingProvider


class ChronogolfProvider(BookingProvider):
    """
    Chronogolf (Lightspeed Golf) API integration.

    Chronogolf is a cloud-based tee sheet and club management platform
    popular across Canada and growing in the US. Lightspeed acquired
    Chronogolf in 2019.

    API base: https://www.chronogolf.com/api/v1

    Authentication:
        Bearer token in header: Authorization: Bearer {chronogolf_api_key}
        API keys are issued per club through the Chronogolf partner program.

    Required booking_provider_config fields:
        chronogolf_club_id  — Numeric club identifier in Chronogolf
        chronogolf_api_key  — API bearer token

    Key endpoints:
        GET  /clubs/{club_id}/teetimes
             Params: date (YYYY-MM-DD), nb_of_holes (9 or 18)
             Returns: list of available tee time slots with green fee info

        POST /clubs/{club_id}/reservations
             Body: {teetime_id, nb_of_players, members: [{first_name, last_name,
                    email, phone, member_id (optional)}]}
             Returns: {id, confirmation_number, status}

        GET  /clubs/{club_id}/reservations/{id}
             Returns: full reservation details including players and payment

        PATCH /clubs/{club_id}/reservations/{id}
              Body: {status: "cancelled"}
              Cancels the reservation.
    """

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        raise NotImplementedError(
            "Chronogolf integration is not yet implemented for this deployment. "
            "See providers/chronogolf.py for the full API specification."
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
