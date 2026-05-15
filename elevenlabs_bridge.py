"""
Bridges a Twilio Media Stream WebSocket ↔ ElevenLabs Conversational AI WebSocket.

Audio path:
  Twilio  → μ-law 8 kHz  → [mulaw_to_pcm_16k] → PCM 16 kHz  → ElevenLabs
  Twilio  ← μ-law 8 kHz  ← [pcm_16k_to_mulaw] ← PCM 16 kHz  ← ElevenLabs

Tool calls from ElevenLabs are executed inline (client-side tools) so no
public webhook URLs are required.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
from typing import TYPE_CHECKING, Optional

import websockets
from fastapi import WebSocket

from audio_utils import mulaw_to_pcm_16k, pcm_16k_to_mulaw, reset_resample_state
from tools.weather import get_weather

if TYPE_CHECKING:
    from config import CourseContext

logger = logging.getLogger(__name__)

ELEVENLABS_WS_URL = "wss://api.elevenlabs.io/v1/convai/conversation"


class TwilioElevenLabsBridge:
    def __init__(self, twilio_ws: WebSocket, ctx: CourseContext) -> None:
        self.twilio_ws = twilio_ws
        self.ctx = ctx
        self.agent_id = ctx.agent_id
        self.stream_sid: Optional[str] = None
        self.call_sid: Optional[str] = None
        self.el_ws: Optional[websockets.WebSocketClientProtocol] = None
        self._running = True

    async def run(self) -> None:
        api_key = os.getenv("ELEVENLABS_API_KEY", "")
        url = f"{ELEVENLABS_WS_URL}?agent_id={self.agent_id}"
        headers = {"xi-api-key": api_key}

        async with websockets.connect(url, additional_headers=headers) as el_ws:
            self.el_ws = el_ws
            logger.info("Connected to ElevenLabs for %s", self.ctx.config.name)

            t2e = asyncio.create_task(self._twilio_to_elevenlabs())
            e2t = asyncio.create_task(self._elevenlabs_to_twilio())

            done, pending = await asyncio.wait([t2e, e2t], return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            for task in done:
                exc = task.exception()
                if exc:
                    logger.error("Bridge task failed: %s", exc, exc_info=exc)

    async def cleanup(self) -> None:
        self._running = False
        reset_resample_state()
        if self.el_ws:
            try:
                await self.el_ws.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Twilio → ElevenLabs
    # ------------------------------------------------------------------

    async def _twilio_to_elevenlabs(self) -> None:
        async for raw in self.twilio_ws.iter_text():
            if not self._running:
                break
            try:
                msg = json.loads(raw)
                event = msg.get("event")

                if event == "start":
                    info = msg["start"]
                    self.stream_sid = info["streamSid"]
                    self.call_sid = info.get("callSid", "")
                    logger.info("Stream started sid=%s call=%s", self.stream_sid, self.call_sid)

                elif event == "media":
                    if self.el_ws is None:
                        continue
                    mulaw = base64.b64decode(msg["media"]["payload"])
                    pcm = mulaw_to_pcm_16k(mulaw)
                    await self.el_ws.send(
                        json.dumps({"user_audio_chunk": base64.b64encode(pcm).decode()})
                    )

                elif event == "stop":
                    logger.info("Twilio stream stopped")
                    self._running = False
                    break

            except Exception as exc:
                logger.warning("Twilio→EL error: %s", exc)

    # ------------------------------------------------------------------
    # ElevenLabs → Twilio
    # ------------------------------------------------------------------

    async def _elevenlabs_to_twilio(self) -> None:
        async for raw in self.el_ws:
            if not self._running:
                break
            try:
                msg = json.loads(raw)
                kind = msg.get("type")

                if kind == "audio":
                    audio_b64 = msg["audio_event"]["audio_base_64"]
                    pcm = base64.b64decode(audio_b64)
                    mulaw = pcm_16k_to_mulaw(pcm)
                    await self._send_audio_to_twilio(mulaw)

                elif kind == "interruption":
                    await self._clear_twilio_buffer()

                elif kind == "client_tool_call":
                    asyncio.create_task(self._handle_tool_call(msg["client_tool_call"]))

                elif kind == "conversation_initiation_metadata":
                    meta = msg.get("conversation_initiation_metadata_event", {})
                    logger.info("Conversation started id=%s", meta.get("conversation_id"))

                elif kind == "agent_response":
                    text = msg.get("agent_response_event", {}).get("agent_response", "")
                    logger.debug("Agent: %s", text)

                elif kind == "user_transcript":
                    text = msg.get("user_transcription_event", {}).get("user_transcript", "")
                    logger.debug("User: %s", text)

            except Exception as exc:
                logger.warning("EL→Twilio error: %s", exc)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _send_audio_to_twilio(self, mulaw: bytes) -> None:
        if not self.stream_sid:
            return
        await self.twilio_ws.send_text(json.dumps({
            "event": "media",
            "streamSid": self.stream_sid,
            "media": {"payload": base64.b64encode(mulaw).decode()},
        }))

    async def _clear_twilio_buffer(self) -> None:
        if not self.stream_sid:
            return
        await self.twilio_ws.send_text(json.dumps({
            "event": "clear",
            "streamSid": self.stream_sid,
        }))

    async def _handle_tool_call(self, tool_call: dict) -> None:
        tool_name = tool_call.get("tool_name", "")
        tool_call_id = tool_call.get("tool_call_id", "")
        raw_params = tool_call.get("parameters", "{}")

        try:
            params = json.loads(raw_params) if isinstance(raw_params, str) else raw_params
            result = await self._dispatch_tool(tool_name, params)
            is_error = False
        except Exception as exc:
            result = (
                f"Sorry, I couldn't complete that action right now. "
                f"Please call the pro shop at {self.ctx.config.phone}."
            )
            is_error = True
            logger.error("Tool %s failed: %s", tool_name, exc, exc_info=True)

        if self.el_ws:
            await self.el_ws.send(json.dumps({
                "type": "client_tool_result",
                "tool_call_id": tool_call_id,
                "result": result,
                "is_error": is_error,
            }))

    async def _dispatch_tool(self, name: str, params: dict) -> str:
        p = self.ctx.provider
        if name == "check_availability":
            return await p.check_availability(**params)
        if name == "book_tee_time":
            return await p.book_tee_time(**params)
        if name == "cancel_tee_time":
            return await p.cancel_tee_time(**params)
        if name == "get_booking_info":
            return await p.get_booking_info(**params)
        if name == "get_weather":
            return await get_weather(self.ctx.config, **params)
        return f"Unknown tool: {name}"
