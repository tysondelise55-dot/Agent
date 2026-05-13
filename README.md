# Brookshire Golf Club — AI Phone Agent

Fully-automatic AI phone agent for **Brookshire Golf Club** (Carmel, Indiana).  
When a caller rings your Twilio number the agent picks up in the voice of **James** (ElevenLabs) and can:

- ✅ Book tee times (date, time, players, name, phone)
- ✅ Cancel tee times (by confirmation code or name + date)
- ✅ Check tee time availability for any upcoming date
- ✅ Look up existing bookings
- ✅ Report current weather and short-range forecasts at the course
- ✅ Answer questions about the course, hours, pricing, amenities, and directions

---

## Architecture

```
Phone call
    │
    ▼
Twilio (PSTN / phone number)
    │  TwiML <Connect><Stream>
    ▼
FastAPI server  (main.py)
    │  WebSocket /voice/stream
    ▼
TwilioElevenLabsBridge  (elevenlabs_bridge.py)
    │  audio conversion (audio_utils.py)
    ├──► ElevenLabs Conversational AI  ──► James voice (TTS)
    │        │ client-side tool calls
    │        ▼
    │    tools/booking.py  ──► SQLite (bookings.db)
    │    tools/weather.py  ──► OpenWeatherMap API
    │
    └──► Twilio (audio back to caller)
```

- **Phone layer** — Twilio receives the call and opens a bidirectional audio stream.  
- **Bridge** — Our server converts μ-law 8 kHz ↔ PCM 16 kHz and relays audio to ElevenLabs.  
- **AI** — ElevenLabs Conversational AI runs STT → LLM (Claude) → TTS (James).  
- **Tools** — Booking actions and weather are handled as *client-side tools* inside the bridge, so no public webhook URLs are needed.

---

## Prerequisites

| Service | What you need |
|---------|---------------|
| **ElevenLabs** | API key (free tier works for testing) |
| **Twilio** | Account SID, Auth Token, one phone number |
| **OpenWeatherMap** | Free API key (optional — weather falls back gracefully) |
| **Python** | 3.10 or newer |
| **Public URL** | ngrok / Cloudflare Tunnel / any HTTPS host for local dev |

---

## Quick Start

### 1 — Clone & install

```bash
pip install -r requirements.txt
```

### 2 — Configure

```bash
cp .env.example .env
# Edit .env and fill in your API keys and BASE_URL
```

Key values to set:

| Variable | Description |
|----------|-------------|
| `ELEVENLABS_API_KEY` | Your ElevenLabs API key |
| `TWILIO_ACCOUNT_SID` | Twilio Account SID |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token |
| `TWILIO_PHONE_NUMBER` | Your Twilio phone number |
| `OPENWEATHER_API_KEY` | OpenWeatherMap key (optional) |
| `BASE_URL` | Publicly reachable HTTPS URL of this server |

### 3 — Expose your server (development)

```bash
# Using ngrok:
ngrok http 8000
# Copy the https://... URL into BASE_URL in .env
```

### 4 — Start the server

```bash
python main.py
# or
uvicorn main:app --host 0.0.0.0 --port 8000
```

On first start the server will:
1. Create the SQLite booking database (`bookings.db`)
2. Look up the **James** voice in your ElevenLabs account
3. Create the ElevenLabs Conversational AI agent (only once — the ID is saved to `.env`)

### 5 — Configure Twilio

In the [Twilio Console](https://console.twilio.com):

1. Go to **Phone Numbers** → your number → **Configure**
2. Under *Voice & Fax → A Call Comes In*, set:
   - **Webhook**: `https://your-base-url/voice/incoming`
   - **HTTP method**: `POST`
3. Save.

Call your Twilio number — James answers! 🏌️

---

## Environment Variables Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `ELEVENLABS_API_KEY` | — | **Required** ElevenLabs API key |
| `ELEVENLABS_AGENT_ID` | *(auto)* | Set automatically after first run |
| `ELEVENLABS_JAMES_VOICE_ID` | *(auto)* | Hard-code if the auto-lookup picks the wrong voice |
| `TWILIO_ACCOUNT_SID` | — | **Required** for signature validation |
| `TWILIO_AUTH_TOKEN` | — | **Required** for signature validation |
| `TWILIO_PHONE_NUMBER` | — | Your Twilio number |
| `OPENWEATHER_API_KEY` | — | Optional — weather feature disabled if blank |
| `COURSE_CITY` | `Carmel,IN,US` | City string for OpenWeatherMap |
| `BASE_URL` | — | **Required** public URL used to build the WebSocket URL in TwiML |
| `HOST` | `0.0.0.0` | Server bind address |
| `PORT` | `8000` | Server port |
| `DATABASE_PATH` | `bookings.db` | Path to the SQLite database file |

---

## Course Details (pre-loaded)

The agent already knows:

- 18 holes, Par 72, 6,972 yards
- Designed by William Diddel (1970)
- Address: 12120 Brookshire Pkwy, Carmel, IN 46033
- Phone: (317) 846-7431
- Hours: weekdays from 7 AM, weekends from 6 AM
- Booking window: up to 5 days in advance
- Amenities: pro shop, bar, food, live music, event room, cart/club rentals

---

## Tee Time Booking Rules

- Up to **5 days** in advance
- **1–4 players** per slot
- Slots every **10 minutes** from open to ~6:30 PM
- Confirmation codes in the format `BRK######`
- Callers are reminded to arrive **15 minutes early**

---

## Project Structure

```
.
├── main.py                  FastAPI server + Twilio webhook
├── elevenlabs_bridge.py     Audio bridge (Twilio ↔ ElevenLabs)
├── agent_setup.py           ElevenLabs agent creation / voice lookup
├── audio_utils.py           μ-law ↔ PCM audio conversion
├── database.py              SQLite init + helpers
├── course_info.py           System prompt & course knowledge base
├── tools/
│   ├── booking.py           Tee time CRUD operations
│   └── weather.py           OpenWeatherMap integration
├── requirements.txt
├── .env.example
└── bookings.db              Created automatically at runtime
```
