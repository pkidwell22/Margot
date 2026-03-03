# Voice Session V2 - Streaming Voice Interaction Contract

## Problem

Margot currently has separate chat streaming and TTS endpoints, but no unified
voice-turn runtime. Desktop and iOS need one shared contract for event schema,
state transitions, interruption behavior, and fallback handling.

Without this, voice mode will drift by client and regress under tool-heavy
queries.

---

## Goals

1. Support ChatGPT/Claude-style voice interaction using Margot's existing core
   assistant (tools, memory, coordinator).
2. Stream assistant speech during generation when content is available.
3. Avoid dead air during multi-tool ReAct turns.
4. Provide reliable interruption (barge-in) semantics.
5. Keep conversation persistence consistent with existing chat.
6. Support transcript-source agnostic input (in-app or external bridge).

---

## Non-Goals

1. New wake-word system.
2. New proprietary STT engine.
3. Replacing existing `/api/chat/completions` SSE contract.

---

## Transport Decision (Locked)

Voice events use a dedicated endpoint and schema.

- Voice stream endpoint: `POST /api/voice/sessions/{session_id}/turn/stream`
- Existing chat SSE endpoint remains unchanged.
- No voice-event multiplexing into current chat SSE contract.

Rationale:

- Avoids breaking existing `useChat` and iOS SSE parsers.
- Allows voice-specific ordering and payload guarantees.

---

## Conversation Model

Add `ConversationType.VOICE`.

Requirements:

- Voice turns persist in the same conversation timeline as text.
- Voice metadata is additive (no separate transcript store required).

Minimum metadata keys:

- `input_mode`: `voice` | `text`
- `voice_session_id`: string
- `voice_turn_id`: string
- `interrupted`: boolean
- `transcript_source`: `in_app` | `external_bridge`

---

## State Model

### Session states

`idle -> listening/input_ready -> processing -> speaking -> interrupted -> completed`

### Turn states

`turn_started -> text_streaming -> audio_streaming -> turn_completed`

State constraints:

- `interrupted` is terminal for the turn; a new turn must be started.
- `voice_error` may transition to degraded mode (`text_only`) and still complete
  the turn.

---

## Event Envelope

All voice SSE events MUST follow this envelope:

```json
{
  "schema_version": "v2",
  "event_type": "assistant_text_delta",
  "session_id": "vs_...",
  "conversation_id": "...",
  "turn_id": "vt_...",
  "timestamp": "2026-03-03T18:25:43.511Z",
  "payload": {}
}
```

Required fields:

- `schema_version`
- `event_type`
- `session_id`
- `conversation_id`
- `turn_id`
- `timestamp`
- `payload`

---

## Event Types

1. `voice_session_started`
   - payload: `{"mode":"voice","conversation_type":"voice"}`

2. `user_turn_committed`
   - payload: `{"text":"...","transcript_source":"in_app|external_bridge"}`

3. `voice_progress`
   - payload: `{"phase":"thinking|tool_running|tool_complete|tts_queued","detail":"..."}`
   - emitted early to prevent dead air during tool loops.

4. `assistant_text_delta`
   - payload: `{"delta":"..."}`

5. `assistant_sentence`
   - payload: `{"text":"Complete sentence ready for synthesis."}`

6. `assistant_audio_chunk`
   - payload: `{"audio_b64":"...","codec":"mp3","sequence":12,"is_final":false}`

7. `assistant_turn_completed`
   - payload: `{"final_text":"...","degraded":false}`

8. `voice_interrupted`
   - payload: `{"reason":"user_barge_in","client_stop_deadline_ms":300}`

9. `voice_error`
   - payload: `{"code":"tts_provider_error","message":"...","fallback":"text_only|local_speech"}`

10. `assistant_turn_cancelled`
    - payload: `{"cancel_ack_ms":742,"upstream_cancel":"best_effort"}`

---

## Ordering and Idempotency

Ordering guarantees per turn:

1. `user_turn_committed`
2. zero or more `voice_progress`
3. zero or more `assistant_text_delta`
4. zero or more `assistant_sentence`
5. zero or more `assistant_audio_chunk`
6. terminal event: `assistant_turn_completed` OR `assistant_turn_cancelled` OR
   `voice_error` (fatal)

Idempotency rules:

- Clients should ignore duplicate envelope triples:
  `(session_id, turn_id, event_type, payload.sequence?)`.
- Audio chunks are ordered by `sequence`; out-of-order chunks may be buffered or
  dropped if stale after interruption.

---

## Interruption Contract

Interrupt endpoint:

- `POST /api/voice/sessions/{session_id}/interrupt`

Latency targets:

- interrupt-to-client-playback-stop p95 <= 300ms
- interrupt-to-server-cancel-ack p95 <= 1000ms

Important distinction:

- Playback stop is a hard requirement.
- Upstream provider synthesis cancellation is best-effort; generated-but-not-
  consumed audio may still incur cost.

Required metrics:

- `voice_interrupt_stop_ms`
- `voice_interrupt_ack_ms`
- `tts_chars_generated`
- `tts_chars_discarded_after_interrupt`

---

## Dead-Air Mitigation for Tool-Heavy Turns

Coordinator may produce long silent intervals during multi-tool ReAct loops.

Requirements:

- Emit `voice_progress` within 750ms of turn commit.
- Emit `voice_progress` on major phase changes (tool start/complete, synthesis
  queueing).
- Optional: clients may map progress phases to non-verbal earcons.

Targets:

- `voice_first_progress_ms` p95 <= 750ms
- `voice_first_text_ms` p95 <= 1500ms for tool-light queries
- `voice_first_audio_ms` p95 <= 2500ms for tool-light queries

---

## Degradation Chain (System-Wide)

Required fallback order:

1. ElevenLabs streaming synthesis
2. Local platform speech (desktop browser speech/iOS local engine) when
   available
3. Text-only completion

Fallback must preserve turn completion and transcript persistence.

Track fallback metrics:

- `voice_fallback_local_speech_count`
- `voice_fallback_text_only_count`

---

## External Transcript Bridge Security

External transcript ingress endpoint:

- `POST /api/voice/sessions/{session_id}/turns`

Authentication (required):

- Short-lived, session-bound bearer token minted at session start.
- Required claims:
  - `sub`
  - `session_id`
  - `conversation_id`
  - `scope=voice:turn:create`
  - `exp`
  - `jti`
- Replay protection via one-time `jti` validation.

Disallowed:

- Static long-lived bridge API keys.

---

## API Surface (V2)

1. `POST /api/voice/sessions/start`
   - creates session, returns session id + bridge token (if requested).

2. `POST /api/voice/sessions/{session_id}/turn/stream` (SSE)
   - runs assistant turn and streams voice envelope events.

3. `POST /api/voice/sessions/{session_id}/interrupt`
   - interrupts active turn.

4. `POST /api/voice/sessions/{session_id}/turns`
   - transcript bridge ingress for authorized external source.

---

## Client Migration Strategy

Desktop:

- Keep existing `useChat` parser for text mode.
- Add dedicated voice parser/hook (`useVoiceSession`) for V2 envelope.

iOS:

- Keep existing chat SSE parser for text mode.
- Add dedicated voice session client/parser for V2 envelope.

No breaking changes to current text chat flow are permitted.

---

## Baseline Instrumentation (Must exist in backend implementation ticket)

At minimum, record:

- `voice_first_progress_ms`
- `voice_first_text_ms`
- `voice_first_audio_ms`
- `voice_interrupt_stop_ms`
- `voice_interrupt_ack_ms`
- `voice_session_error_rate`

This instrumentation is required in initial backend implementation, not deferred
to post-launch hardening.

---

## Acceptance Criteria

1. Contract is sufficient for backend, desktop, and iOS implementation without
   additional schema decisions.
2. Transport and parser migration path are unambiguous.
3. Interrupt semantics distinguish playback stop vs upstream cancel behavior.
4. Transcript bridge auth model is secure-by-default.
5. Fallback behavior is defined and measurable.
