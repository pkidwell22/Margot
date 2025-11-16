"""Text-to-speech endpoints using ElevenLabs."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
import json
import base64
import asyncio

from app.services.elevenlabs_service import ElevenLabsService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tts", tags=["tts"])
tts_service = ElevenLabsService()


class TTSRequest(BaseModel):
    """Request model for text-to-speech."""
    text: str
    voice_id: Optional[str] = None
    model: Optional[str] = "eleven_turbo_v2_5"


class TTSVoice(BaseModel):
    """Voice information model."""
    voice_id: str
    name: str
    preview_url: Optional[str] = None
    category: Optional[str] = None
    labels: Optional[Dict[str, Any]] = None


async def stream_audio_sse(
    text: str,
    voice_id: Optional[str] = None,
    model: Optional[str] = None
):
    """
    Stream audio as Server-Sent Events with base64 encoding.

    Yields SSE events in format:
        data: {"audio": "base64...", "done": false}
        data: {"done": true}
    """
    try:
        logger.info(f"[TTS] Starting SSE stream for text: {text[:50]}...")

        # Buffer to accumulate small chunks
        buffer = bytearray()
        buffer_size = 8192  # Send chunks in 8KB batches

        chunk_count = 0
        async for audio_chunk in tts_service.stream_text_to_speech(text, voice_id, model):
            # Check if empty (indicates error/fallback)
            if not audio_chunk:
                logger.warning("[TTS] Received empty audio chunk, signaling fallback")
                yield f"data: {json.dumps({'error': 'tts_failed', 'fallback': True})}\n\n"
                break

            buffer.extend(audio_chunk)

            # Send when buffer reaches threshold or this is the last chunk
            if len(buffer) >= buffer_size:
                chunk_count += 1
                # Encode to base64 for JSON transport
                audio_b64 = base64.b64encode(bytes(buffer)).decode('utf-8')

                # Send SSE event
                event_data = {
                    "audio": audio_b64,
                    "done": False,
                    "chunk": chunk_count
                }
                yield f"data: {json.dumps(event_data)}\n\n"

                # Clear buffer
                buffer.clear()

                # Yield control to event loop
                await asyncio.sleep(0)

        # Send any remaining buffered audio
        if buffer:
            chunk_count += 1
            audio_b64 = base64.b64encode(bytes(buffer)).decode('utf-8')
            event_data = {
                "audio": audio_b64,
                "done": False,
                "chunk": chunk_count
            }
            yield f"data: {json.dumps(event_data)}\n\n"

        # Send completion event
        logger.info(f"[TTS] Stream complete: {chunk_count} chunks sent")
        yield f"data: {json.dumps({'done': True})}\n\n"

    except Exception as e:
        logger.error(f"[TTS] Error in SSE stream: {e}")
        import traceback
        traceback.print_exc()
        yield f"data: {json.dumps({'error': str(e), 'fallback': True})}\n\n"


@router.post("/stream")
async def stream_tts(request: TTSRequest):
    """
    Stream text-to-speech audio as Server-Sent Events.

    Args:
        request: TTSRequest with text and optional voice_id/model

    Returns:
        StreamingResponse with SSE audio chunks
    """
    logger.info(f"[TTS API] POST /tts/stream: text_length={len(request.text)}, voice={request.voice_id}")

    if not request.text or not request.text.strip():
        raise HTTPException(status_code=400, detail="Text is required")

    return StreamingResponse(
        stream_audio_sse(
            text=request.text,
            voice_id=request.voice_id,
            model=request.model
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


@router.get("/voices")
async def get_voices() -> Dict[str, List[TTSVoice]]:
    """
    Get list of available ElevenLabs voices.

    Returns:
        Dictionary with 'voices' key containing list of voice objects
    """
    logger.info("[TTS API] GET /tts/voices")

    try:
        voices = await tts_service.get_available_voices()

        # Convert to Pydantic models for validation
        voice_models = [TTSVoice(**voice) for voice in voices]

        return {
            "voices": [voice.model_dump() for voice in voice_models],
            "count": len(voice_models)
        }

    except Exception as e:
        logger.error(f"[TTS API] Error fetching voices: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch voices: {str(e)}"
        )


@router.get("/voices/{voice_id}")
async def get_voice_info(voice_id: str) -> Dict[str, Any]:
    """
    Get information about a specific voice.

    Args:
        voice_id: The voice ID to query

    Returns:
        Voice information dictionary
    """
    logger.info(f"[TTS API] GET /tts/voices/{voice_id}")

    voice_info = await tts_service.get_voice_info(voice_id)

    if not voice_info:
        raise HTTPException(
            status_code=404,
            detail=f"Voice not found: {voice_id}"
        )

    return voice_info


@router.get("/validate")
async def validate_api_key() -> Dict[str, bool]:
    """
    Validate that the ElevenLabs API key is configured and working.

    Returns:
        Dictionary with 'valid' boolean and 'message'
    """
    logger.info("[TTS API] GET /tts/validate")

    is_valid = await tts_service.validate_api_key()

    return {
        "valid": is_valid,
        "message": "API key is valid" if is_valid else "API key is invalid or not configured"
    }
