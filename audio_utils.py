"""
Audio format conversion between Twilio and ElevenLabs.

Twilio Media Streams:   μ-law (G.711),  8 000 Hz, 8-bit,  mono
ElevenLabs Convai:      PCM signed,    16 000 Hz, 16-bit, mono (little-endian)
"""

try:
    import audioop  # Python ≤ 3.12
except ImportError:
    try:
        import audioop_lts as audioop  # Python 3.13+
    except ImportError as exc:
        raise RuntimeError(
            "audioop is required. Install it with: pip install audioop-lts"
        ) from exc


_RESAMPLE_STATE_UP: tuple | None = None
_RESAMPLE_STATE_DOWN: tuple | None = None


def mulaw_to_pcm_16k(mulaw_bytes: bytes) -> bytes:
    """Convert Twilio μ-law 8 kHz audio → PCM 16 kHz for ElevenLabs."""
    global _RESAMPLE_STATE_UP
    pcm_8k = audioop.ulaw2lin(mulaw_bytes, 2)
    pcm_16k, _RESAMPLE_STATE_UP = audioop.ratecv(
        pcm_8k, 2, 1, 8000, 16000, _RESAMPLE_STATE_UP
    )
    return pcm_16k


def pcm_16k_to_mulaw(pcm_bytes: bytes) -> bytes:
    """Convert ElevenLabs PCM 16 kHz audio → Twilio μ-law 8 kHz."""
    global _RESAMPLE_STATE_DOWN
    pcm_8k, _RESAMPLE_STATE_DOWN = audioop.ratecv(
        pcm_bytes, 2, 1, 16000, 8000, _RESAMPLE_STATE_DOWN
    )
    return audioop.lin2ulaw(pcm_8k, 2)


def reset_resample_state() -> None:
    global _RESAMPLE_STATE_UP, _RESAMPLE_STATE_DOWN
    _RESAMPLE_STATE_UP = None
    _RESAMPLE_STATE_DOWN = None
