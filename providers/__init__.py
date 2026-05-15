from __future__ import annotations

from config.schema import CourseConfig
from providers.base import BookingProvider


def get_provider(config: CourseConfig) -> BookingProvider:
    """Instantiate the correct booking provider for the given course config."""
    t = config.booking_provider.type
    if t == "local_sqlite":
        from providers.local_sqlite import LocalSQLiteProvider
        return LocalSQLiteProvider(config)
    if t == "google_sheets":
        from providers.google_sheets import GoogleSheetsProvider
        return GoogleSheetsProvider(config)
    if t == "foreup":
        from providers.foreup import ForeUpProvider
        return ForeUpProvider(config)
    if t == "golfnow":
        from providers.golfnow import GolfNowProvider
        return GolfNowProvider(config)
    if t == "chronogolf":
        from providers.chronogolf import ChronogolfProvider
        return ChronogolfProvider(config)
    if t == "webhook":
        from providers.webhook import WebhookProvider
        return WebhookProvider(config)
    raise ValueError(f"Unknown booking provider type: {t!r}")
