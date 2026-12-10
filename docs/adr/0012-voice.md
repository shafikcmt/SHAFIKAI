# 0012 — Voice input and read-aloud replies

Status: Accepted (2026-12-10)

## Context
Shafik AI is voice-first. Users must be able to talk to the assistant in Bangla and
English from the browser, without the app listening all the time, and the cost must stay
inside each plan.

## Decision
- **Push-to-talk only.** The browser records with `MediaRecorder` after a tap, shows a red
  "Listening" indicator with a timer, stops on a second tap or after `VOICE_MAX_SECONDS`
  (60 s), and releases the microphone at once. The transcript is placed in the message box;
  nothing is sent until the user presses Send.
- **Speech-to-text runs in Django** (`voice` app, `POST /api/w/<ws>/voice/transcribe/`). The
  browser never talks to an STT provider and never sees a key. Backends are pluggable via
  `VOICE_STT_BACKEND`:
  - `mock` (default, used in tests and CI),
  - `groq` — Whisper `whisper-large-v3-turbo` on Groq's free tier (`GROQ_API_KEY`),
  - `openai` — OpenAI transcription (`OPENAI_API_KEY`) for a later paid upgrade.
- **Audio is not stored.** Uploads are checked by magic bytes (webm, ogg, wav, mp4), size
  (`VOICE_MAX_BYTES`, 3 MB) and length, sent to the provider and dropped.
- **Metering.** Each transcription writes a `VoiceUsage` row (seconds, backend, language).
  The seconds charged are the larger of the client and provider durations. The monthly
  limit is `Plan.monthly_voice_minutes` (Free: 30). Over the limit returns
  `voice_limit_reached`. A per-user throttle (`THROTTLE_VOICE`, 20/min) limits abuse.
- **Text-to-speech uses the browser** (`speechSynthesis`), free and on-device. The user turns
  on "Read replies aloud"; a Bangla voice (`bn-BD`) is chosen when the reply contains Bangla
  characters. A server TTS adapter can be added later without changing the UI.

## Consequences
- Free to run: Groq free tier for STT, browser for TTS.
- Bangla voice quality depends on the voices installed on the user's device.
- Live Bangla accuracy is checked once the owner adds a `GROQ_API_KEY`; CI uses the mock.
