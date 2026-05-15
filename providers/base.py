from __future__ import annotations

from abc import ABC, abstractmethod


class BookingProvider(ABC):
    """
    Abstract base class for all tee time booking backends.

    Every method returns a plain string that the AI agent speaks directly to
    the caller. This keeps the interface simple — providers control their own
    response phrasing rather than requiring a shared formatting layer.
    """

    @abstractmethod
    async def check_availability(self, date: str, time: str = "") -> str:
        """Return available tee times for date, or confirm a specific slot."""

    @abstractmethod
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
        """Create a booking and return a confirmation string."""

    @abstractmethod
    async def cancel_tee_time(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        """Cancel a booking and return a result string."""

    @abstractmethod
    async def get_booking_info(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        """Look up a booking and return its details as a string."""
