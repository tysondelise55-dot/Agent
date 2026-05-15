from __future__ import annotations

import httpx

from config.schema import CourseConfig
from providers.base import BookingProvider


class WebhookProvider(BookingProvider):
    """
    Generic outbound HTTP webhook adapter.

    Allows integration with any booking system that exposes an HTTP endpoint,
    without writing a custom provider class. The course operator configures
    a webhook_url and the agent POSTs structured JSON for each action.

    Required booking_provider_config fields:
        webhook_url      — HTTPS URL to receive booking action requests
        webhook_headers  — optional dict of headers (e.g. auth tokens)

    Request format (POST to webhook_url):
        {
            "action":    "check_availability" | "book_tee_time" |
                         "cancel_tee_time" | "get_booking_info",
            "course_id": "...",
            "params":    { ...action-specific fields... }
        }

    Expected response format:
        {"result": "<string for the agent to speak to the caller>"}
        or on error:
        {"error": true, "result": "<error message to speak>"}

    This approach works for any tee sheet system that can run a small webhook
    receiver — including EZLinks, Jonas Club Software, Club Prophet, and custom
    in-house systems.
    """

    _TIMEOUT = 10.0

    def __init__(self, config: CourseConfig) -> None:
        self.config = config
        self.webhook_url = config.booking_provider.webhook_url
        self.headers = {"Content-Type": "application/json", **config.booking_provider.webhook_headers}
        if not self.webhook_url:
            raise RuntimeError("booking_provider.webhook_url is required for the webhook provider.")

    async def check_availability(self, date: str, time: str = "") -> str:
        return await self._call("check_availability", {"date": date, "time": time})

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
        return await self._call("book_tee_time", {
            "date": date, "time": time, "players": players,
            "customer_name": customer_name, "customer_phone": customer_phone,
            "customer_email": customer_email, "cart": cart, "notes": notes,
        })

    async def cancel_tee_time(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        return await self._call("cancel_tee_time", {
            "confirmation_code": confirmation_code,
            "customer_name": customer_name,
            "date": date,
        })

    async def get_booking_info(
        self,
        confirmation_code: str = "",
        customer_name: str = "",
        date: str = "",
    ) -> str:
        return await self._call("get_booking_info", {
            "confirmation_code": confirmation_code,
            "customer_name": customer_name,
            "date": date,
        })

    async def _call(self, action: str, params: dict) -> str:
        payload = {"action": action, "course_id": self.config.id, "params": params}
        try:
            async with httpx.AsyncClient(timeout=self._TIMEOUT) as client:
                resp = await client.post(self.webhook_url, json=payload, headers=self.headers)
                resp.raise_for_status()
                data = resp.json()
                return data.get("result", "Action completed.")
        except Exception as exc:
            return (
                f"I'm having trouble connecting to the booking system right now. "
                f"Please call the pro shop at {self.config.phone} to complete your request."
            )
