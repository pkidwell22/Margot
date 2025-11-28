"""
Video Generation Service

Uses Google AI Studio's Veo 3.1 for:
- Text-to-video generation with audio
- Image-to-video generation
- Video extension
- Reference image-guided generation
"""

import logging
import base64
import asyncio
from typing import Optional, List, Dict, Any, TYPE_CHECKING

from app.config import settings

logger = logging.getLogger(__name__)

# Lazy import to avoid httpx version conflicts at startup
if TYPE_CHECKING:
    from google import genai
    from google.genai import types


class VideoGenerationError(Exception):
    """Raised when video generation fails"""
    pass


class VideoService:
    """Service for AI video generation using Veo 3.1"""

    def __init__(self):
        """Initialize Google AI client for Veo"""
        if not settings.google_ai_studio_api_key:
            raise ValueError("GOOGLE_AI_STUDIO_API_KEY not configured")

        # Lazy import to avoid httpx version conflicts
        from google import genai

        self.genai = genai
        self.client = genai.Client(api_key=settings.google_ai_studio_api_key)
        self.model = "veo-3.1-generate-preview"
        self.fast_model = "veo-3.1-fast-generate-preview"
        logger.info(f"VideoService initialized with model: {self.model}")

    async def generate_video(
        self,
        prompt: str,
        resolution: str = "720p",
        aspect_ratio: str = "16:9",
        duration_seconds: int = 8,
        negative_prompt: Optional[str] = None,
        use_fast_model: bool = False,
        person_generation: str = "allow_all"
    ) -> Dict[str, Any]:
        """
        Generate video from text prompt.

        Args:
            prompt: Text description of desired video (supports audio cues)
            resolution: "720p" or "1080p" (1080p only supports 8s duration)
            aspect_ratio: "16:9" or "9:16"
            duration_seconds: 4, 6, or 8 seconds
            negative_prompt: What not to include in the video
            use_fast_model: Use faster model (optimized for speed)
            person_generation: "allow_all", "allow_adult", or "dont_allow"

        Returns:
            Dict with:
                - video_data: base64-encoded MP4 video
                - duration: actual duration
                - resolution: actual resolution
                - has_audio: whether video includes generated audio
                - cost_estimate: estimated cost in USD

        Raises:
            VideoGenerationError: If generation fails
        """
        try:
            logger.info(f"Generating video at {resolution} resolution, {aspect_ratio} aspect ratio")
            logger.info(f"Duration: {duration_seconds}s, Fast model: {use_fast_model}")
            logger.debug(f"Prompt: {prompt[:100]}...")

            # Validate inputs
            if resolution not in ["720p", "1080p"]:
                raise ValueError(f"Invalid resolution: {resolution}. Must be 720p or 1080p")

            if aspect_ratio not in ["16:9", "9:16"]:
                raise ValueError(f"Invalid aspect ratio: {aspect_ratio}. Must be 16:9 or 9:16")

            if duration_seconds not in [4, 6, 8]:
                raise ValueError(f"Invalid duration: {duration_seconds}. Must be 4, 6, or 8")

            # 1080p only supports 8s duration
            if resolution == "1080p" and duration_seconds != 8:
                logger.warning(f"1080p only supports 8s duration, overriding {duration_seconds}s to 8s")
                duration_seconds = 8

            # Select model
            model = self.fast_model if use_fast_model else self.model

            # Lazy import types
            from google.genai import types

            # Build config
            config = types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                duration_seconds=str(duration_seconds),
                person_generation=person_generation,
                number_of_videos=1
            )

            if negative_prompt:
                config.negative_prompt = negative_prompt

            # Start video generation (async operation)
            logger.info(f"Starting video generation with {model}...")
            operation = self.client.models.generate_videos(
                model=model,
                prompt=prompt,
                config=config
            )

            # Poll for completion
            poll_count = 0
            max_polls = 60  # 10 minutes max (10s intervals)

            while not operation.done:
                poll_count += 1
                if poll_count > max_polls:
                    raise VideoGenerationError("Video generation timed out after 10 minutes")

                logger.info(f"Waiting for video generation... (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)
                operation = self.client.operations.get(operation)

            # Get the generated video
            if not operation.response or not operation.response.generated_videos:
                raise VideoGenerationError("No video generated in response")

            generated_video = operation.response.generated_videos[0]

            # Download the video
            self.client.files.download(file=generated_video.video)

            # Get video bytes
            video_bytes = generated_video.video.video_bytes
            if not video_bytes:
                raise VideoGenerationError("No video data in response")

            video_base64 = base64.b64encode(video_bytes).decode('utf-8')

            # Estimate cost
            cost = self._estimate_cost(resolution, duration_seconds, use_fast_model)

            result = {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "duration": duration_seconds,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
                "has_audio": True,  # Veo 3.1 generates audio natively
                "cost_estimate": cost,
                "metadata": {
                    "prompt": prompt,
                    "model": model,
                    "negative_prompt": negative_prompt,
                    "person_generation": person_generation
                }
            }

            logger.info(f"Generated video: {duration_seconds}s at {resolution} (estimated cost: ${cost})")
            return result

        except VideoGenerationError:
            raise
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Video generation failed: {str(e)}")
            raise VideoGenerationError(f"Failed to generate video: {str(e)}")

    async def generate_video_from_image(
        self,
        prompt: str,
        image_base64: str,
        resolution: str = "720p",
        aspect_ratio: str = "16:9",
        duration_seconds: int = 8,
        last_frame_base64: Optional[str] = None,
        negative_prompt: Optional[str] = None,
        use_fast_model: bool = False
    ) -> Dict[str, Any]:
        """
        Generate video from an image (image-to-video).

        Args:
            prompt: Text description guiding the animation
            image_base64: Base64-encoded starting image
            resolution: "720p" or "1080p"
            aspect_ratio: "16:9" or "9:16"
            duration_seconds: 4, 6, or 8 seconds
            last_frame_base64: Optional last frame for interpolation
            negative_prompt: What not to include
            use_fast_model: Use faster model

        Returns:
            Dict with video data and metadata
        """
        try:
            logger.info(f"Generating video from image at {resolution}")

            # Lazy import types
            from google.genai import types

            # Decode image
            image_bytes = base64.b64decode(image_base64)
            image = types.Image(image_bytes=image_bytes, mime_type="image/png")

            # Select model
            model = self.fast_model if use_fast_model else self.model

            # Build config
            config = types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                duration_seconds=str(duration_seconds),
                person_generation="allow_adult",  # Image-to-video requires allow_adult
                number_of_videos=1
            )

            if negative_prompt:
                config.negative_prompt = negative_prompt

            # Add last frame for interpolation if provided
            if last_frame_base64:
                last_frame_bytes = base64.b64decode(last_frame_base64)
                last_frame = types.Image(image_bytes=last_frame_bytes, mime_type="image/png")
                config.last_frame = last_frame
                logger.info("Using first and last frame interpolation")

            # Start generation
            logger.info(f"Starting image-to-video generation with {model}...")
            operation = self.client.models.generate_videos(
                model=model,
                prompt=prompt,
                image=image,
                config=config
            )

            # Poll for completion
            poll_count = 0
            max_polls = 60

            while not operation.done:
                poll_count += 1
                if poll_count > max_polls:
                    raise VideoGenerationError("Video generation timed out")

                logger.info(f"Waiting for video generation... (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)
                operation = self.client.operations.get(operation)

            # Get the generated video
            if not operation.response or not operation.response.generated_videos:
                raise VideoGenerationError("No video generated in response")

            generated_video = operation.response.generated_videos[0]
            self.client.files.download(file=generated_video.video)

            video_bytes = generated_video.video.video_bytes
            if not video_bytes:
                raise VideoGenerationError("No video data in response")

            video_base64 = base64.b64encode(video_bytes).decode('utf-8')
            cost = self._estimate_cost(resolution, duration_seconds, use_fast_model)

            return {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "duration": duration_seconds,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
                "has_audio": True,
                "cost_estimate": cost,
                "metadata": {
                    "prompt": prompt,
                    "model": model,
                    "mode": "image_to_video",
                    "interpolation": last_frame_base64 is not None
                }
            }

        except VideoGenerationError:
            raise
        except Exception as e:
            logger.error(f"Image-to-video generation failed: {str(e)}")
            raise VideoGenerationError(f"Failed to generate video from image: {str(e)}")

    async def extend_video(
        self,
        prompt: str,
        video_base64: str,
        resolution: str = "720p",
        use_fast_model: bool = False
    ) -> Dict[str, Any]:
        """
        Extend a previously generated Veo video by 7 seconds.

        Args:
            prompt: Description of what should happen in the extension
            video_base64: Base64-encoded Veo-generated video to extend
            resolution: Must be "720p" for extensions
            use_fast_model: Use faster model

        Returns:
            Dict with extended video data (original + extension combined)

        Note:
            - Only works with Veo-generated videos
            - Input video must be <= 141 seconds
            - Output can be up to 148 seconds
        """
        try:
            logger.info("Extending video...")

            # Lazy import types
            from google.genai import types

            if resolution != "720p":
                logger.warning("Video extension only supports 720p, overriding resolution")
                resolution = "720p"

            # Decode video
            video_bytes = base64.b64decode(video_base64)
            video = types.Video(video_bytes=video_bytes)

            model = self.fast_model if use_fast_model else self.model

            config = types.GenerateVideosConfig(
                resolution="720p",
                number_of_videos=1
            )

            # Start extension
            logger.info(f"Starting video extension with {model}...")
            operation = self.client.models.generate_videos(
                model=model,
                prompt=prompt,
                video=video,
                config=config
            )

            # Poll for completion
            poll_count = 0
            max_polls = 60

            while not operation.done:
                poll_count += 1
                if poll_count > max_polls:
                    raise VideoGenerationError("Video extension timed out")

                logger.info(f"Waiting for video extension... (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)
                operation = self.client.operations.get(operation)

            # Get extended video
            if not operation.response or not operation.response.generated_videos:
                raise VideoGenerationError("No extended video in response")

            generated_video = operation.response.generated_videos[0]
            self.client.files.download(file=generated_video.video)

            video_bytes = generated_video.video.video_bytes
            if not video_bytes:
                raise VideoGenerationError("No video data in response")

            video_base64_out = base64.b64encode(video_bytes).decode('utf-8')
            cost = self._estimate_cost("720p", 8, use_fast_model)  # Extensions are ~7s

            return {
                "video_data": video_base64_out,
                "mime_type": "video/mp4",
                "resolution": "720p",
                "has_audio": True,
                "cost_estimate": cost,
                "metadata": {
                    "prompt": prompt,
                    "model": model,
                    "mode": "extension"
                }
            }

        except VideoGenerationError:
            raise
        except Exception as e:
            logger.error(f"Video extension failed: {str(e)}")
            raise VideoGenerationError(f"Failed to extend video: {str(e)}")

    def _estimate_cost(
        self,
        resolution: str,
        duration_seconds: int,
        use_fast_model: bool
    ) -> float:
        """
        Estimate cost based on resolution, duration, and model.

        Veo 3.1 pricing (approximate):
        - 720p: ~$0.35 per 8 seconds
        - 1080p: ~$0.50 per 8 seconds
        - Fast model: ~20% cheaper
        """
        base_cost = 0.35 if resolution == "720p" else 0.50
        duration_factor = duration_seconds / 8.0
        fast_discount = 0.8 if use_fast_model else 1.0

        return round(base_cost * duration_factor * fast_discount, 3)

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the video model"""
        return {
            "model": self.model,
            "fast_model": self.fast_model,
            "provider": "Google AI Studio (Veo 3.1)",
            "capabilities": [
                "text-to-video",
                "image-to-video",
                "video-extension",
                "native-audio-generation",
                "reference-images",
                "frame-interpolation"
            ],
            "supported_resolutions": ["720p", "1080p"],
            "supported_aspect_ratios": ["16:9", "9:16"],
            "supported_durations": [4, 6, 8],
            "max_extension_input": "141 seconds",
            "max_extension_output": "148 seconds",
            "frame_rate": "24fps",
            "pricing": {
                "720p_8s": "$0.35",
                "1080p_8s": "$0.50",
                "fast_discount": "20%"
            }
        }


# Global singleton instance
_video_service: Optional[VideoService] = None


def get_video_service() -> VideoService:
    """Get or create the global VideoService instance"""
    global _video_service
    if _video_service is None:
        _video_service = VideoService()
    return _video_service
