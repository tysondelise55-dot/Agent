from __future__ import annotations

from dataclasses import dataclass

from config.schema import CourseConfig
from providers.base import BookingProvider


@dataclass
class CourseContext:
    config: CourseConfig
    agent_id: str
    provider: BookingProvider


class CourseRegistry:
    def __init__(self) -> None:
        self._by_phone: dict[str, CourseContext] = {}
        self._by_id: dict[str, CourseContext] = {}
        self._first: CourseContext | None = None

    def register(self, ctx: CourseContext) -> None:
        self._by_phone[ctx.config.twilio_phone] = ctx
        self._by_id[ctx.config.id] = ctx
        if self._first is None:
            self._first = ctx

    def get_by_phone(self, phone: str) -> CourseContext | None:
        return self._by_phone.get(phone)

    def get_by_id(self, course_id: str) -> CourseContext | None:
        return self._by_id.get(course_id)

    def first(self) -> CourseContext | None:
        return self._first

    def all(self) -> list[CourseContext]:
        return list(self._by_id.values())
