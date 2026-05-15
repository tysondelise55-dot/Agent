from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class TeeTimeSchedule(BaseModel):
    interval_minutes: int = 10
    first_time_weekday: str = "07:00"
    first_time_weekend: str = "06:00"
    last_time: str = "18:30"
    max_advance_days: int = 5
    max_players: int = 4


class BookingProviderConfig(BaseModel):
    type: Literal["local_sqlite", "google_sheets", "foreup", "golfnow", "chronogolf", "webhook"]
    # SQLite
    db_path: Optional[str] = None
    confirmation_prefix: str = "BRK"
    # Google Sheets
    spreadsheet_id: Optional[str] = None
    sheet_name: str = "Bookings"
    # ForeUp
    foreup_facility_id: Optional[str] = None
    foreup_booking_class_id: Optional[str] = None
    foreup_username: Optional[str] = None
    foreup_password: Optional[str] = None
    # GolfNow
    golfnow_course_id: Optional[str] = None
    golfnow_api_key: Optional[str] = None
    # Chronogolf
    chronogolf_club_id: Optional[str] = None
    chronogolf_api_key: Optional[str] = None
    # Generic webhook adapter
    webhook_url: Optional[str] = None
    webhook_headers: dict[str, str] = Field(default_factory=dict)


class ElevenLabsConfig(BaseModel):
    agent_id: str = ""
    voice_id: str = ""
    voice_name: str = "James"
    model_id: str = "eleven_turbo_v2_5"
    stability: float = 0.5
    similarity_boost: float = 0.8


class CourseConfig(BaseModel):
    id: str                        # machine-readable slug, e.g. "brookshire"
    twilio_phone: str              # "+13178467431"
    name: str                      # "Brookshire Golf Club"
    address: str
    phone: str                     # "(317) 846-7431"
    city: str                      # OpenWeatherMap city string, e.g. "Carmel,IN,US"
    website: str = ""
    course_description: str
    hours_description: str
    fees_description: str
    amenities_description: str
    extra_facts: str = ""
    schedule: TeeTimeSchedule = Field(default_factory=TeeTimeSchedule)
    booking_provider: BookingProviderConfig
    elevenlabs: ElevenLabsConfig = Field(default_factory=ElevenLabsConfig)
    system_prompt_override: str = ""   # replaces generated prompt if set
    first_message_override: str = ""
