"""ElevenLabs TTS service for streaming text-to-speech."""
import httpx
import logging
from typing import AsyncGenerator, Optional, List, Dict, Any
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)
from app.config import settings

logger = logging.getLogger(__name__)


class ElevenLabsService:
    """Service for ElevenLabs text-to-speech API."""

    def __init__(self):
        """Initialize ElevenLabs service with configuration."""
        self.api_key = settings.elevenlabs_api_key
        self.api_url = settings.elevenlabs_api_url
        self.default_voice_id = settings.elevenlabs_voice_id
        self.default_model = settings.elevenlabs_model

        # Timeout configuration
        self.timeout = httpx.Timeout(30.0, connect=10.0)

    async def _make_request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> httpx.Response:
        """Make authenticated request to ElevenLabs API."""
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json"
        }

        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.request(
                method=method,
                url=f"{self.api_url}/{endpoint}",
                headers=headers,
                **kwargs
            )
            response.raise_for_status()
            return response

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        reraise=True
    )
    async def stream_text_to_speech(
        self,
        text: str,
        voice_id: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AsyncGenerator[bytes, None]:
        """
        Stream audio chunks from ElevenLabs API.

        Args:
            text: Text to convert to speech
            voice_id: Voice ID to use (defaults to configured voice)
            model: Model to use (defaults to eleven_turbo_v2_5)

        Yields:
            Audio chunks as bytes

        Raises:
            httpx.HTTPStatusError: If API returns error status
            httpx.TimeoutException: If request times out
        """
        if not self.api_key or not self.api_key.strip():
            logger.error("[TTS] ElevenLabs API key not configured")
            yield b''  # Empty audio triggers frontend fallback
            return

        if not text or not text.strip():
            logger.warning("[TTS] Empty text provided")
            yield b''
            return

        voice_id = voice_id or self.default_voice_id
        model = model or self.default_model

        if not voice_id:
            logger.error("[TTS] No voice ID provided or configured")
            yield b''
            return

        endpoint = f"text-to-speech/{voice_id}/stream"

        # Request payload for streaming
        payload = {
            "text": text,
            "model_id": model,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True
            }
        }

        try:
            logger.info(f"[TTS] Streaming TTS: voice={voice_id}, model={model}, text_length={len(text)}")

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self.api_url}/{endpoint}",
                    json=payload,
                    headers={
                        "xi-api-key": self.api_key,
                        "Content-Type": "application/json",
                        "Accept": "audio/mpeg"
                    }
                ) as response:
                    # Check for errors before streaming
                    if response.status_code != 200:
                        error_text = await response.aread()
                        logger.error(
                            f"[TTS] API error: status={response.status_code}, "
                            f"body={error_text.decode('utf-8', errors='ignore')}"
                        )

                        if response.status_code == 401:
                            logger.error("[TTS] Invalid API key")
                        elif response.status_code == 429:
                            logger.warning("[TTS] Rate limit exceeded")

                        yield b''  # Trigger frontend fallback
                        return

                    # Stream audio chunks
                    chunk_count = 0
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        if chunk:
                            chunk_count += 1
                            yield chunk

                    logger.info(f"[TTS] Streaming complete: {chunk_count} chunks")

        except httpx.HTTPStatusError as e:
            logger.error(f"[TTS] HTTP error: {e.response.status_code} - {e}")
            yield b''  # Trigger fallback

        except httpx.TimeoutException as e:
            logger.error(f"[TTS] Request timeout: {e}")
            yield b''  # Trigger fallback

        except httpx.NetworkError as e:
            logger.error(f"[TTS] Network error: {e}")
            yield b''  # Trigger fallback

        except Exception as e:
            logger.error(f"[TTS] Unexpected error: {type(e).__name__} - {e}")
            import traceback
            traceback.print_exc()
            yield b''  # Trigger fallback

    async def get_available_voices(self) -> List[Dict[str, Any]]:
        """
        Fetch list of available voices from ElevenLabs API.

        Returns:
            List of voice dictionaries with id, name, and preview_url
        """
        if not self.api_key or not self.api_key.strip():
            logger.error("[TTS] API key not configured, cannot fetch voices")
            return []

        try:
            response = await self._make_request("GET", "voices")
            data = response.json()

            voices = []
            for voice in data.get("voices", []):
                voices.append({
                    "voice_id": voice.get("voice_id"),
                    "name": voice.get("name"),
                    "preview_url": voice.get("preview_url"),
                    "category": voice.get("category", "unknown"),
                    "labels": voice.get("labels", {})
                })

            logger.info(f"[TTS] Fetched {len(voices)} available voices")
            return voices

        except httpx.HTTPStatusError as e:
            logger.error(f"[TTS] Failed to fetch voices: {e.response.status_code}")
            return []
        except Exception as e:
            logger.error(f"[TTS] Error fetching voices: {e}")
            return []

    async def validate_api_key(self) -> bool:
        """
        Verify that the configured API key is valid.

        Returns:
            True if API key is valid, False otherwise
        """
        if not self.api_key or not self.api_key.strip():
            logger.warning("[TTS] No API key configured")
            return False

        try:
            # Try to fetch voices as a validation check
            response = await self._make_request("GET", "voices")
            logger.info("[TTS] API key validated successfully")
            return response.status_code == 200

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("[TTS] API key is invalid (401 Unauthorized)")
            else:
                logger.error(f"[TTS] API key validation failed: {e.response.status_code}")
            return False

        except Exception as e:
            logger.error(f"[TTS] API key validation error: {e}")
            return False

    async def get_voice_info(self, voice_id: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a specific voice.

        Args:
            voice_id: The voice ID to query

        Returns:
            Voice information dict or None if not found
        """
        try:
            response = await self._make_request("GET", f"voices/{voice_id}")
            return response.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.warning(f"[TTS] Voice not found: {voice_id}")
            else:
                logger.error(f"[TTS] Failed to get voice info: {e.response.status_code}")
            return None
        except Exception as e:
            logger.error(f"[TTS] Error getting voice info: {e}")
            return None
