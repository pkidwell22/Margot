# Media Generation

## Purpose

This document maps the three media generation subsystems — image generation, video generation, and text-to-speech — covering their service architecture, external dependencies, and how chat-mode toggles route requests to the underlying services.

## Canonical Backend Files

### Routers

- `margot-backend/app/routers/images.py` — image generation/editing/blending endpoints
- `margot-backend/app/routers/tts.py` — text-to-speech streaming and voice management
- `margot-backend/app/routers/chat_modes.py` — chat-mode integration layer that routes to image/video/TTS services based on request flags

### Services

- `margot-backend/app/services/image_service.py` — `ImageService`: Google AI Studio (Gemini 2.0 Flash / Nano Banana Pro)
- `margot-backend/app/services/video_service.py` — `VideoService`: Google AI Studio Veo 3.1
- `margot-backend/app/services/sora_service.py` — `SoraService`: OpenAI Sora 2
- `margot-backend/app/services/elevenlabs_service.py` — `ElevenLabsService`: ElevenLabs streaming TTS

### Models

- `margot-backend/app/models/image.py` — image-related data models

---

## Image Generation

### Provider

Google AI Studio — Nano Banana Pro (Gemini 2.0 Flash), model ID: `gemini-3-pro-image-preview`

### Capabilities

- **Generate**: text-to-image with optional reference images for style guidance
- **Edit**: inpainting with natural language + optional mask on existing image
- **Blend**: compose 2–14 images into one with prompt guidance
- **Search grounding**: Google Search integration for real-time visual data

### Parameters

- `prompt`: 1–2000 chars
- `resolution`: `1080p`, `2K` (default), `4K`
- `aspect_ratio`: `1:1`, `16:9` (default), `9:16`, `4:3`, `3:4`
- `num_images`: 1–4
- `reference_images`: up to 14 base64-encoded images
- `enable_search_grounding`: Google Search integration toggle

### Cost Estimates

- 1080p / 2K: ~$0.139 per image
- 4K: ~$0.24 per image

### API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/images/generate` | text-to-image (1–4 images) |
| POST | `/api/images/edit` | edit existing image with natural language |
| POST | `/api/images/blend` | blend 2–14 images |
| GET | `/api/images/capabilities` | model info, features, pricing |

### Response Format

All image responses return base64-encoded PNG data with metadata (prompt, model, cost estimate, search grounding flag, reference image count). No server-side persistent storage — images are returned directly to the client.

---

## Video Generation

Two providers with different capabilities and pricing.

### Veo 3.1 (Google AI Studio)

**Model IDs**: `veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`

**Capabilities**:
- text-to-video
- image-to-video (with optional last-frame interpolation)
- video extension (~7 seconds added to existing Veo video)

**Parameters**:
- `resolution`: `720p` or `1080p` (1080p forces 8s duration)
- `aspect_ratio`: `16:9` or `9:16`
- `duration_seconds`: 4, 6, or 8
- `person_generation`: `allow_all`, `allow_adult`, `dont_allow`
- `use_fast_model`: 20% cost discount, faster generation

**Cost estimates**: 720p 8s ~$0.35, 1080p 8s ~$0.50 (fast model: 20% discount)

**Generation**: async polling at 10-second intervals, max 60 polls (10-minute timeout)

### Sora 2 (OpenAI)

**Model IDs**: `sora-2`, `sora-2-pro`

**Capabilities**:
- text-to-video
- image-to-video
- remix existing Sora video
- thumbnail and spritesheet download

**Parameters**:
- `size`: `1280x720`, `1920x1080`, `720x1280`, `1080x1920`
- `duration_seconds`: default 8
- `use_pro_model`: higher quality, ~2x cost

**Cost estimates**: sora-2 720p 8s ~$0.20, sora-2-pro ~$0.40 (1080p: +30%)

**Generation**: async polling at 10-second intervals, max 120 polls (20-minute timeout), tracks progress percentage

### Video Response Format

Videos returned as base64-encoded strings inline. No chunked download or server-side storage.

---

## Text-To-Speech (TTS)

### Provider

ElevenLabs — model: `eleven_turbo_v2_5`

### Capabilities

- streaming text-to-speech with SSE delivery
- configurable voice selection
- voice listing and validation

### Configuration Defaults

- stability: 0.5, similarity boost: 0.75, style: 0.0, speaker boost: true
- voice and model configurable via `elevenlabs_voice_id` and `elevenlabs_model`

### Streaming Flow

1. `POST /tts/stream` with text and optional voice_id/model
2. backend streams audio chunks from ElevenLabs API
3. chunks base64-encoded and sent as SSE JSON events: `{"audio": "...", "done": false, "chunk": 1}`
4. final event: `{"done": true}`
5. retry logic: 3 attempts with exponential backoff on transient failures

### API Surface

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/tts/stream` | SSE-streamed audio generation |
| GET | `/tts/voices` | list available voices |
| GET | `/tts/voices/{voice_id}` | voice details |
| GET | `/tts/validate` | check API key status |

### Error Handling

- empty audio chunk (`b''`) signals frontend fallback to browser native TTS
- handles: 401 (invalid key), 429 (rate limit), timeout, network errors

---

## Chat-Mode Integration

`chat_modes.py` is the integration layer between the chat router and media services. Chat requests include flags that route to the appropriate generator:

### Image Mode (`generate_image_stream`)

- SSE generator yielding status updates, image data, completion, or errors
- auto-detects intent from `attached_images`:
  - no attachments → generate new image
  - single attachment → edit that image
  - multiple attachments → blend mode

### Video Modes

- Veo and Sora each have stream generators following the same SSE pattern
- request flags determine which provider is used

Chat-mode generators handle the SSE event formatting and error wrapping; the actual generation logic lives in the individual service classes.

---

## External Dependencies

| Service | Provider | Config Key | Purpose |
|---------|----------|-----------|---------|
| Image generation | Google AI Studio | `google_ai_studio_api_key` | Nano Banana Pro |
| Video (Veo) | Google AI Studio | `google_ai_studio_api_key` | Veo 3.1 |
| Video (Sora) | OpenAI | `openai_api_key` | Sora 2 |
| TTS | ElevenLabs | `elevenlabs_api_key` | Streaming speech |

## Client Surfaces

### Desktop / Web

- `margot-ui/src/components/TTSControls.tsx` — TTS toggle, stop, speed control (0.5x–2.0x); audio streamed via EventSource
- `margot-ui/src/components/SearchImageGallery.tsx` — image display gallery with lightbox zoom
- images display inline in chat; video plays with poster frames and playback controls

### iOS

Media rendering happens inline in the chat conversation view. No dedicated media gallery or TTS control surface exists on iOS.

## Important Invariants

- all generated media returned as base64 strings — no server-side persistent storage
- cost estimates are approximate; actual charges determined by provider
- video generation is async with polling; image and TTS are synchronous/streaming respectively
- Veo 1080p resolution forces 8-second duration
- Sora remix only works with Sora-generated video IDs

## Gotchas

- large videos produce massive base64 strings transmitted inline — no chunked download
- Veo polling at 10s intervals with 10-minute max timeout; Sora at 10s with 20-minute max
- Veo image-to-video requires `person_generation` set to `allow_adult`
- TTS empty audio chunk is a signal, not an error — frontend should fall back gracefully
- all three services require valid API keys in config; missing keys cause immediate failures
- chat-mode auto-detection (generate vs edit vs blend) depends on `attached_images` — no explicit mode parameter

## Active vs Compatibility

### Active

- `margot-backend/app/services/image_service.py`
- `margot-backend/app/services/video_service.py`
- `margot-backend/app/services/sora_service.py`
- `margot-backend/app/services/elevenlabs_service.py`
- `margot-backend/app/routers/images.py`
- `margot-backend/app/routers/tts.py`
- `margot-backend/app/routers/chat_modes.py`
