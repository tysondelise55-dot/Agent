"""
Creates (or re-uses) an ElevenLabs Conversational AI agent for a given course.

On first run the agent is created via the ElevenLabs API and its ID is written
back into .env so subsequent starts skip the creation step.
"""

from __future__ import annotations

import logging
import os

import httpx

from config.prompt_builder import build_first_message, build_system_prompt
from config.schema import CourseConfig

logger = logging.getLogger(__name__)

_BASE = "https://api.elevenlabs.io"


def _tool_schemas(config: CourseConfig) -> list[dict]:
    name = config.name
    prefix = config.booking_provider.confirmation_prefix
    return [
        {
            "type": "client",
            "name": "check_availability",
            "description": (
                f"Check which tee times are available at {name} on a given date. "
                "Optionally verify whether a specific time slot is free."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Date to check in YYYY-MM-DD format (e.g. 2026-05-20).",
                    },
                    "time": {
                        "type": "string",
                        "description": "Optional specific tee time to check in HH:MM 24-hour format.",
                    },
                },
                "required": ["date"],
            },
        },
        {
            "type": "client",
            "name": "book_tee_time",
            "description": f"Book a tee time at {name}.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Date in YYYY-MM-DD format."},
                    "time": {"type": "string", "description": "Tee time in HH:MM 24-hour format (e.g. 09:30)."},
                    "players": {"type": "integer", "description": f"Number of players, 1–{config.schedule.max_players}."},
                    "customer_name": {"type": "string", "description": "Full name of the person booking."},
                    "customer_phone": {"type": "string", "description": "Caller's phone number."},
                    "customer_email": {"type": "string", "description": "Caller's email address (optional)."},
                    "cart": {"type": "boolean", "description": "True if a golf cart is requested."},
                    "notes": {"type": "string", "description": "Any special requests or notes."},
                },
                "required": ["date", "time", "players", "customer_name"],
            },
        },
        {
            "type": "client",
            "name": "cancel_tee_time",
            "description": "Cancel an existing tee time booking.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_code": {
                        "type": "string",
                        "description": f"The confirmation code beginning with {prefix}.",
                    },
                    "customer_name": {
                        "type": "string",
                        "description": "Customer's full name (alternative to confirmation code).",
                    },
                    "date": {
                        "type": "string",
                        "description": "Date of the booking in YYYY-MM-DD format (used together with customer_name).",
                    },
                },
            },
        },
        {
            "type": "client",
            "name": "get_booking_info",
            "description": "Look up the details of an existing tee time booking.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_code": {"type": "string", "description": "Booking confirmation code."},
                    "customer_name": {"type": "string", "description": "Customer's name."},
                    "date": {"type": "string", "description": "Booking date in YYYY-MM-DD format."},
                },
            },
        },
        {
            "type": "client",
            "name": "get_weather",
            "description": f"Get current weather or a short-range forecast at {name}.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days_ahead": {
                        "type": "integer",
                        "description": "0 for current conditions, 1–5 for a forecast that many days ahead.",
                        "default": 0,
                    },
                },
            },
        },
    ]


async def ensure_agent_exists(config: CourseConfig) -> str:
    """Return the ElevenLabs agent ID for this course, creating it if necessary."""
    env_key = f"{config.id.upper()}_ELEVENLABS_AGENT_ID"
    agent_id = (config.elevenlabs.agent_id or os.getenv(env_key, "") or os.getenv("ELEVENLABS_AGENT_ID", "")).strip()
    if agent_id:
        logger.info("Using existing ElevenLabs agent for %s: %s", config.name, agent_id)
        return agent_id

    api_key = _require_api_key()
    voice_id = await _resolve_voice(api_key, config)
    agent_id = await _create_agent(api_key, voice_id, config)
    logger.info("Created ElevenLabs agent %s for %s", agent_id, config.name)
    _persist_agent_id(agent_id, config)
    return agent_id


def _require_api_key() -> str:
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set. Add it to your .env file.")
    return key


async def _resolve_voice(api_key: str, config: CourseConfig) -> str:
    configured = (config.elevenlabs.voice_id or os.getenv("ELEVENLABS_JAMES_VOICE_ID", "")).strip()
    if configured:
        return configured

    voice_name = config.elevenlabs.voice_name
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{_BASE}/v1/voices", headers={"xi-api-key": api_key})
            resp.raise_for_status()
            voices = resp.json().get("voices", [])

        for voice in voices:
            if voice.get("name", "").lower() == voice_name.lower():
                logger.info("Found %s voice: %s", voice_name, voice["voice_id"])
                return voice["voice_id"]

        if voices:
            logger.warning("'%s' voice not found — using '%s' instead", voice_name, voices[0]["name"])
            return voices[0]["voice_id"]
    except Exception as exc:
        logger.warning("Could not fetch voices list: %s", exc)

    return "ZQe5CZNOzWyzPSCn5a3c"  # ElevenLabs pre-made 'James' fallback


async def _create_agent(api_key: str, voice_id: str, config: CourseConfig) -> str:
    payload = {
        "name": f"{config.name} AI",
        "conversation_config": {
            "agent": {
                "prompt": {
                    "prompt": build_system_prompt(config),
                    "llm": "claude-3-5-sonnet",
                    "tools": _tool_schemas(config),
                },
                "first_message": build_first_message(config),
                "language": "en",
            },
            "tts": {
                "voice_id": voice_id,
                "model_id": config.elevenlabs.model_id,
                "stability": config.elevenlabs.stability,
                "similarity_boost": config.elevenlabs.similarity_boost,
                "optimize_streaming_latency": 3,
            },
            "stt": {
                "quality": "high",
            },
            "turn": {
                "turn_timeout": 7.0,
                "mode": "server_vad",
            },
        },
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{_BASE}/v1/convai/agents/create",
            headers={"xi-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()["agent_id"]


def _persist_agent_id(agent_id: str, config: CourseConfig) -> None:
    env_key = f"{config.id.upper()}_ELEVENLABS_AGENT_ID"
    env_path = ".env"
    try:
        lines: list[str] = []
        if os.path.exists(env_path):
            with open(env_path) as f:
                lines = f.readlines()

        new_lines = []
        found = False
        for line in lines:
            if line.startswith(f"{env_key}="):
                new_lines.append(f"{env_key}={agent_id}\n")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"{env_key}={agent_id}\n")

        with open(env_path, "w") as f:
            f.writelines(new_lines)
        logger.info("Saved agent ID for %s to .env", config.name)
    except Exception as exc:
        logger.warning("Could not persist agent ID to .env: %s", exc)
