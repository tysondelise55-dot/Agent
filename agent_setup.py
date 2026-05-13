"""
Creates (or re-uses) the ElevenLabs Conversational AI agent for Brookshire Golf Club.

On first run the agent is created via the ElevenLabs API and its ID is saved
back into .env so subsequent starts skip the creation step.
"""

import logging
import os

import httpx

from course_info import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_BASE = "https://api.elevenlabs.io"

# ---------------------------------------------------------------------------
# Tool schemas exposed to the ElevenLabs agent (client-side tool calling)
# ---------------------------------------------------------------------------

_TOOLS = [
    {
        "type": "client",
        "name": "check_availability",
        "description": (
            "Check which tee times are available at Brookshire Golf Club on a given date. "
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
        "description": "Book a tee time at Brookshire Golf Club.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "Date in YYYY-MM-DD format."},
                "time": {"type": "string", "description": "Tee time in HH:MM 24-hour format (e.g. 09:30)."},
                "players": {"type": "integer", "description": "Number of players, 1–4."},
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
                    "description": "The 9-character confirmation code beginning with BRK.",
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
        "description": "Get current weather or a short-range forecast at Brookshire Golf Club.",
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

_FIRST_MESSAGE = (
    "Thank you for calling Brookshire Golf Club in Carmel, Indiana! "
    "This is your AI assistant. I can book or cancel tee times, check availability, "
    "answer questions about the course, and check the weather. "
    "How can I help you today?"
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def ensure_agent_exists() -> str:
    """Return the agent ID, creating the ElevenLabs agent if necessary."""
    agent_id = os.getenv("ELEVENLABS_AGENT_ID", "").strip()
    if agent_id:
        logger.info("Using existing ElevenLabs agent: %s", agent_id)
        return agent_id

    api_key = _require_api_key()
    voice_id = await _resolve_james_voice(api_key)
    agent_id = await _create_agent(api_key, voice_id)
    logger.info("Created ElevenLabs agent: %s", agent_id)
    _persist_agent_id(agent_id)
    return agent_id


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _require_api_key() -> str:
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "ELEVENLABS_API_KEY is not set. Add it to your .env file."
        )
    return key


async def _resolve_james_voice(api_key: str) -> str:
    configured = os.getenv("ELEVENLABS_JAMES_VOICE_ID", "").strip()
    if configured:
        return configured

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{_BASE}/v1/voices",
                headers={"xi-api-key": api_key},
            )
            resp.raise_for_status()
            voices = resp.json().get("voices", [])

        for voice in voices:
            if voice.get("name", "").lower() == "james":
                logger.info("Found James voice: %s", voice["voice_id"])
                return voice["voice_id"]

        # Graceful fallback: first available voice
        if voices:
            logger.warning("'James' voice not found — using '%s' instead", voices[0]["name"])
            return voices[0]["voice_id"]
    except Exception as exc:
        logger.warning("Could not fetch voices list: %s", exc)

    # Last-resort hardcoded ID (ElevenLabs pre-made 'James')
    return "ZQe5CZNOzWyzPSCn5a3c"


async def _create_agent(api_key: str, voice_id: str) -> str:
    payload = {
        "name": "Brookshire Golf Club AI",
        "conversation_config": {
            "agent": {
                "prompt": {
                    "prompt": SYSTEM_PROMPT,
                    "llm": "claude-3-5-sonnet",
                    "tools": _TOOLS,
                },
                "first_message": _FIRST_MESSAGE,
                "language": "en",
            },
            "tts": {
                "voice_id": voice_id,
                "model_id": "eleven_turbo_v2_5",
                "stability": 0.5,
                "similarity_boost": 0.8,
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


def _persist_agent_id(agent_id: str) -> None:
    env_path = ".env"
    try:
        if os.path.exists(env_path):
            with open(env_path) as f:
                lines = f.readlines()
            new_lines = []
            found = False
            for line in lines:
                if line.startswith("ELEVENLABS_AGENT_ID="):
                    new_lines.append(f"ELEVENLABS_AGENT_ID={agent_id}\n")
                    found = True
                else:
                    new_lines.append(line)
            if not found:
                new_lines.append(f"ELEVENLABS_AGENT_ID={agent_id}\n")
            with open(env_path, "w") as f:
                f.writelines(new_lines)
            logger.info("Saved agent ID to .env")
    except Exception as exc:
        logger.warning("Could not persist agent ID to .env: %s", exc)
