"""
Brookshire Golf Club AI Agent — FastAPI server

Endpoints:
  POST /voice/incoming   — Twilio webhook; returns TwiML to open a media stream
  WS   /voice/stream     — Twilio Media Stream WebSocket; bridged to ElevenLabs
  GET  /health           — Liveness check
"""

import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Connect, Stream, VoiceResponse

from agent_setup import ensure_agent_exists
from database import init_db
from elevenlabs_bridge import TwilioElevenLabsBridge

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

_AGENT_ID: str = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _AGENT_ID
    init_db()
    logger.info("SQLite booking database initialised")
    _AGENT_ID = await ensure_agent_exists()
    logger.info("ElevenLabs agent ready: %s", _AGENT_ID)
    yield


app = FastAPI(title="Brookshire Golf Club AI Agent", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Twilio webhook — incoming call
# ---------------------------------------------------------------------------


@app.post("/voice/incoming")
async def incoming_call(request: Request) -> Response:
    """
    Twilio calls this endpoint when a call arrives on the configured number.
    We validate the request signature (if AUTH_TOKEN is set) and return TwiML
    that opens a bidirectional media stream to our WebSocket endpoint.
    """
    _validate_twilio_request(request)

    base_url = os.getenv("BASE_URL", "").rstrip("/")
    ws_url = f"{base_url}/voice/stream".replace("https://", "wss://").replace("http://", "ws://")

    response = VoiceResponse()
    connect = Connect()
    stream = Stream(url=ws_url)
    connect.append(stream)
    response.append(connect)

    return Response(content=str(response), media_type="application/xml")


# ---------------------------------------------------------------------------
# WebSocket — Twilio Media Stream bridge
# ---------------------------------------------------------------------------


@app.websocket("/voice/stream")
async def voice_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    logger.info("Twilio media stream connected")

    bridge = TwilioElevenLabsBridge(websocket, _AGENT_ID)
    try:
        await bridge.run()
    except WebSocketDisconnect:
        logger.info("Twilio WebSocket disconnected cleanly")
    except Exception as exc:
        logger.error("Bridge error: %s", exc, exc_info=True)
    finally:
        await bridge.cleanup()
        logger.info("Bridge cleaned up")


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "agent_id": _AGENT_ID,
        "course": "Brookshire Golf Club, Carmel IN",
    }


# ---------------------------------------------------------------------------
# Twilio signature validation
# ---------------------------------------------------------------------------


def _validate_twilio_request(request: Request) -> None:
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    if not auth_token:
        return  # Skip validation in development when token is not set

    validator = RequestValidator(auth_token)
    url = str(request.url)
    signature = request.headers.get("X-Twilio-Signature", "")

    if not validator.validate(url, {}, signature):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        reload=False,
    )
