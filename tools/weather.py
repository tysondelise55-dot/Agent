from __future__ import annotations

import os
from datetime import datetime, timedelta

import httpx

from config.schema import CourseConfig


async def get_weather(config: CourseConfig, days_ahead: int = 0) -> str:
    api_key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    fallback = (
        f"Weather data is temporarily unavailable. "
        f"For current course conditions, please call the pro shop at {config.phone}."
    )
    if not api_key:
        return fallback

    city = config.city
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if days_ahead == 0:
                return await _current_weather(client, api_key, city, config.name)
            return await _forecast_weather(client, api_key, city, int(days_ahead), config.name)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            return f"Weather service is not configured correctly. Please call the pro shop at {config.phone}."
        return fallback
    except Exception:
        return fallback


async def _current_weather(
    client: httpx.AsyncClient, api_key: str, city: str, course_name: str
) -> str:
    resp = await client.get(
        "https://api.openweathermap.org/data/2.5/weather",
        params={"q": city, "appid": api_key, "units": "imperial"},
    )
    resp.raise_for_status()
    d = resp.json()

    temp = d["main"]["temp"]
    feels = d["main"]["feels_like"]
    humidity = d["main"]["humidity"]
    wind = d["wind"]["speed"]
    desc = d["weather"][0]["description"].capitalize()

    playable = temp >= 45 and wind < 25 and "rain" not in desc.lower() and "snow" not in desc.lower()
    verdict = "Great conditions for golf today!" if playable else "You may want to dress appropriately for these conditions."

    return (
        f"Current conditions at {course_name}: {desc}, {temp:.0f}°F "
        f"(feels like {feels:.0f}°F), humidity {humidity}%, wind {wind:.0f} mph. {verdict}"
    )


async def _forecast_weather(
    client: httpx.AsyncClient, api_key: str, city: str, days_ahead: int, course_name: str
) -> str:
    if days_ahead < 1 or days_ahead > 5:
        return "Forecast is available for 1 to 5 days ahead."

    resp = await client.get(
        "https://api.openweathermap.org/data/2.5/forecast",
        params={"q": city, "appid": api_key, "units": "imperial", "cnt": 40},
    )
    resp.raise_for_status()
    entries = resp.json()["list"]

    target_date = (datetime.now() + timedelta(days=days_ahead)).date()
    day_entries = [e for e in entries if datetime.fromtimestamp(e["dt"]).date() == target_date]

    if not day_entries:
        return f"Forecast is not yet available for {target_date.strftime('%A, %B %d')}."

    midday = min(day_entries, key=lambda e: abs(datetime.fromtimestamp(e["dt"]).hour - 12))
    temp = midday["main"]["temp"]
    desc = midday["weather"][0]["description"].capitalize()
    wind = midday["wind"]["speed"]
    day_name = target_date.strftime("%A, %B %d")

    return f"Forecast for {day_name} at {course_name}: {desc}, around {temp:.0f}°F, wind {wind:.0f} mph."
