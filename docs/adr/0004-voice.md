# 0004 — Voice (push-to-talk, STT/TTS, metering)

Status: accepted (M5)

## Decisions
- **No always-on recording.** `PushToTalkRecorder` calls `getUserMedia` only inside `start()` (on pointer/key press) and stops every track in `stop()`. Pointer capture delivers the release even if the pointer drifts; a 60 s cap ends a stuck press. While recording the UI shows a red pulsing "Recording… release to send" status (plus the browser's own mic indicator).
- **Audio is never stored.** `VoiceEvent` keeps seconds, provider, language, key source and status only.
- **Adapters live in `ai_gateway/voice/`** (rule 6: AI calls only through the gateway). `MockVoiceProvider` is deterministic (audio prefixed `MOCKAUDIO:` round-trips its UTF-8 text, so Bangla and English are testable; TTS returns a valid WAV). `OpenAIVoiceProvider` (whisper-1 / tts-1) is live-only, behind `VOICE_PROVIDER=openai` + `AI_ALLOW_LIVE_CALLS`.
- **Same routing rules as chat:** a saved BYOK OpenAI key is used (and not plan-limited); otherwise the platform key if configured; no silent fallback, clear 403 otherwise.
- **Metering in seconds against a monthly per-plan allowance** (`Plan.voice_minutes_monthly`, admin-editable, provisional 5/60/300). The check happens before the provider call (429 `limit_exceeded` with a clear message). Provider failures are recorded as `error` with 0 seconds and are not billed.
- **Never trust the client's duration.** STT is billed at `max(declared, ceil(bytes / 32 KB/s))`, clamped to 60 s per clip; uploads are limited to 2 MB and an audio MIME allowlist. TTS is billed from text length (15 chars/s).

## Known limits
- Real STT/TTS quality for Bangla has not been tested; OpenAI adapters are unit-tested with mocked HTTP only.
- The mock "transcript" for real recorded audio is a placeholder, so end-to-end tests verify the plumbing, not recognition.
- No streaming/partial transcription, wake word or barge-in; those are out of scope for M5.
