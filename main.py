"""
Golf AI Phone Agent — FastAPI server

Endpoints:
  POST /voice/incoming          — Twilio webhook; validates request + returns TwiML
  WS   /voice/stream/{call_sid} — Twilio Media Stream WebSocket; bridged to ElevenLabs
  GET  /health                  — Lists all registered courses and their agent IDs

One server can handle multiple golf courses. Incoming calls are routed by the
Twilio "To" phone number to the correct course config, ElevenLabs agent, and
booking provider.
"""

from __future__ import annotations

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
from config import CourseContext, CourseRegistry
from config.loader import load_all_courses, load_course_config
from elevenlabs_bridge import TwilioElevenLabsBridge
from providers import get_provider

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

_registry = CourseRegistry()
_call_ctx: dict[str, CourseContext] = {}   # call_sid → CourseContext


@asynccontextmanager
async def lifespan(app: FastAPI):
    config_source = os.getenv("COURSE_CONFIG_PATH", "courses")

    if os.path.isdir(config_source):
        all_configs = load_all_courses(config_source)
    else:
        cfg = load_course_config(config_source)
        all_configs = {cfg.id: cfg}

    if not all_configs:
        raise RuntimeError(f"No course configs found in {config_source!r}")

    for course_id, cfg in all_configs.items():
        provider = get_provider(cfg)
        agent_id = await ensure_agent_exists(cfg)
        ctx = CourseContext(config=cfg, agent_id=agent_id, provider=provider)
        _registry.register(ctx)
        logger.info(
            "Course ready: %s | provider=%s | agent=%s",
            cfg.name, cfg.booking_provider.type, agent_id,
        )

    yield


app = FastAPI(title="Golf AI Phone Agent", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Twilio webhook — incoming call
# ---------------------------------------------------------------------------


@app.post("/voice/incoming")
async def incoming_call(request: Request) -> Response:
    """
    Twilio calls this endpoint for every inbound call.
    We route by the called number (To), store the CourseContext keyed by
    CallSid, then return TwiML that opens a media stream to our WebSocket.
    """
    _validate_twilio_request(request)

    form = await request.form()
    to_number = form.get("To", "")
    call_sid = form.get("CallSid", "")

    ctx = _registry.get_by_phone(to_number) or _registry.first()
    if ctx is None:
        return Response(content="<Response><Say>Service unavailable.</Say></Response>", media_type="application/xml")

    _call_ctx[call_sid] = ctx
    logger.info("Incoming call %s → %s (%s)", call_sid, to_number, ctx.config.name)

    base_url = os.getenv("BASE_URL", "").rstrip("/")
    ws_url = (
        f"{base_url}/voice/stream/{call_sid}"
        .replace("https://", "wss://")
        .replace("http://", "ws://")
    )

    response = VoiceResponse()
    connect = Connect()
    connect.append(Stream(url=ws_url))
    response.append(connect)

    return Response(content=str(response), media_type="application/xml")


# ---------------------------------------------------------------------------
# WebSocket — Twilio Media Stream bridge
# ---------------------------------------------------------------------------


@app.websocket("/voice/stream/{call_sid}")
async def voice_stream(websocket: WebSocket, call_sid: str) -> None:
    await websocket.accept()

    ctx = _call_ctx.pop(call_sid, None) or _registry.first()
    if ctx is None:
        await websocket.close()
        return

    logger.info("Media stream connected for %s (%s)", call_sid, ctx.config.name)

    bridge = TwilioElevenLabsBridge(websocket, ctx)
    try:
        await bridge.run()
    except WebSocketDisconnect:
        logger.info("Twilio WebSocket disconnected cleanly")
    except Exception as exc:
        logger.error("Bridge error: %s", exc, exc_info=True)
    finally:
        await bridge.cleanup()
        logger.info("Bridge cleaned up for %s", call_sid)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "courses": [
            {
                "id": ctx.config.id,
                "name": ctx.config.name,
                "phone": ctx.config.twilio_phone,
                "provider": ctx.config.booking_provider.type,
                "agent_id": ctx.agent_id,
            }
            for ctx in _registry.all()
        ],
    }


# ---------------------------------------------------------------------------
# Twilio signature validation
# ---------------------------------------------------------------------------


def _validate_twilio_request(request: Request) -> None:
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    if not auth_token:
        return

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
