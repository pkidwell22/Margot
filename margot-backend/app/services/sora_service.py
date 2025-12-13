"""
Sora Video Generation Service

Uses OpenAI's Sora 2 for:
- Text-to-video generation
- Image-to-video generation (first frame reference)
- Video remixing
"""

import logging
import base64
import asyncio
from typing import Optional, Dict, Any

from app.config import settings

logger = logging.getLogger(__name__)


class SoraGenerationError(Exception):
    """Raised when Sora video generation fails"""
    pass


class SoraService:
    """Service for AI video generation using OpenAI Sora 2"""

    def __init__(self):
        """Initialize OpenAI client for Sora"""
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY not configured")

        from openai import OpenAI
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = "sora-2"
        self.pro_model = "sora-2-pro"
        logger.info(f"SoraService initialized with model: {self.model}")

    async def generate_video(
        self,
        prompt: str,
        size: str = "1920x1080",
        duration_seconds: int = 10,
        use_pro_model: bool = False
    ) -> Dict[str, Any]:
        """
        Generate video from text prompt.

        Args:
            prompt: Text description of desired video
            size: Video resolution - "1280x720" (720p) or "1920x1080" (1080p)
            duration_seconds: Video length in seconds (default 8)
            use_pro_model: Use sora-2-pro for higher quality (slower, more expensive)

        Returns:
            Dict with:
                - video_data: base64-encoded MP4 video
                - duration: actual duration
                - size: resolution
                - cost_estimate: estimated cost in USD

        Raises:
            SoraGenerationError: If generation fails
        """
        try:
            model = self.pro_model if use_pro_model else self.model
            logger.info(f"Generating video with {model} at {size}, {duration_seconds}s")
            logger.debug(f"Prompt: {prompt[:100]}...")

            # Validate size
            valid_sizes = ["1280x720", "1920x1080", "720x1280", "1080x1920"]
            if size not in valid_sizes:
                raise ValueError(f"Invalid size: {size}. Must be one of {valid_sizes}")

            # Start video generation (async operation)
            logger.info(f"Starting video generation with {model}...")
            video = await asyncio.to_thread(
                self.client.videos.create,
                model=model,
                prompt=prompt,
                size=size,
                seconds=str(duration_seconds)
            )

            logger.info(f"Video job started: {video.id}, status: {video.status}")

            # Poll for completion
            poll_count = 0
            max_polls = 120  # 20 minutes max (10s intervals)

            while video.status in ("queued", "in_progress"):
                poll_count += 1
                if poll_count > max_polls:
                    raise SoraGenerationError("Video generation timed out after 20 minutes")

                progress = getattr(video, "progress", 0) or 0
                logger.info(f"Waiting for video generation... status={video.status}, progress={progress}% (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)

                video = await asyncio.to_thread(
                    self.client.videos.retrieve,
                    video.id
                )

            # Check for failure
            if video.status == "failed":
                error_msg = getattr(getattr(video, "error", None), "message", "Video generation failed")
                raise SoraGenerationError(error_msg)

            if video.status != "completed":
                raise SoraGenerationError(f"Unexpected video status: {video.status}")

            # Download the video content
            logger.info("Downloading video content...")
            content = await asyncio.to_thread(
                self.client.videos.download_content,
                video.id,
                variant="video"
            )

            # Get video bytes
            video_bytes = await asyncio.to_thread(content.read)
            video_base64 = base64.b64encode(video_bytes).decode('utf-8')

            # Estimate cost
            cost = self._estimate_cost(size, duration_seconds, use_pro_model)

            result = {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "duration": duration_seconds,
                "size": size,
                "video_id": video.id,
                "cost_estimate": cost,
                "metadata": {
                    "prompt": prompt,
                    "model": model
                }
            }

            logger.info(f"Generated video: {duration_seconds}s at {size} (estimated cost: ${cost})")
            return result

        except SoraGenerationError:
            raise
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Video generation failed: {str(e)}")
            raise SoraGenerationError(f"Failed to generate video: {str(e)}")

    async def generate_video_from_image(
        self,
        prompt: str,
        image_base64: str,
        size: str = "1920x1080",
        duration_seconds: int = 10,
        use_pro_model: bool = False
    ) -> Dict[str, Any]:
        """
        Generate video from an image (image acts as first frame).

        Args:
            prompt: Text description guiding the animation
            image_base64: Base64-encoded starting image (must match video size)
            size: Video resolution
            duration_seconds: Video length in seconds
            use_pro_model: Use sora-2-pro for higher quality

        Returns:
            Dict with video data and metadata
        """
        try:
            model = self.pro_model if use_pro_model else self.model
            logger.info(f"Generating video from image with {model} at {size}")

            # Decode image for upload
            import tempfile
            import os

            image_bytes = base64.b64decode(image_base64)

            # Write to temp file for upload
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp.write(image_bytes)
                tmp_path = tmp.name

            try:
                # Start generation with image reference
                logger.info(f"Starting image-to-video generation with {model}...")

                # Open file for multipart upload
                with open(tmp_path, "rb") as image_file:
                    video = await asyncio.to_thread(
                        self.client.videos.create,
                        model=model,
                        prompt=prompt,
                        size=size,
                        seconds=str(duration_seconds),
                        input_reference=image_file
                    )
            finally:
                # Clean up temp file
                os.unlink(tmp_path)

            logger.info(f"Video job started: {video.id}, status: {video.status}")

            # Poll for completion
            poll_count = 0
            max_polls = 120

            while video.status in ("queued", "in_progress"):
                poll_count += 1
                if poll_count > max_polls:
                    raise SoraGenerationError("Video generation timed out")

                progress = getattr(video, "progress", 0) or 0
                logger.info(f"Waiting for video generation... progress={progress}% (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)

                video = await asyncio.to_thread(
                    self.client.videos.retrieve,
                    video.id
                )

            if video.status == "failed":
                error_msg = getattr(getattr(video, "error", None), "message", "Video generation failed")
                raise SoraGenerationError(error_msg)

            if video.status != "completed":
                raise SoraGenerationError(f"Unexpected video status: {video.status}")

            # Download video
            logger.info("Downloading video content...")
            content = await asyncio.to_thread(
                self.client.videos.download_content,
                video.id,
                variant="video"
            )

            video_bytes = await asyncio.to_thread(content.read)
            video_base64_out = base64.b64encode(video_bytes).decode('utf-8')
            cost = self._estimate_cost(size, duration_seconds, use_pro_model)

            return {
                "video_data": video_base64_out,
                "mime_type": "video/mp4",
                "duration": duration_seconds,
                "size": size,
                "video_id": video.id,
                "cost_estimate": cost,
                "metadata": {
                    "prompt": prompt,
                    "model": model,
                    "mode": "image_to_video"
                }
            }

        except SoraGenerationError:
            raise
        except Exception as e:
            logger.error(f"Image-to-video generation failed: {str(e)}")
            raise SoraGenerationError(f"Failed to generate video from image: {str(e)}")

    async def remix_video(
        self,
        video_id: str,
        prompt: str
    ) -> Dict[str, Any]:
        """
        Remix an existing Sora video with targeted adjustments.

        Args:
            video_id: ID of a completed Sora video to remix
            prompt: Description of the change to make

        Returns:
            Dict with remixed video data

        Note:
            Works best with single, well-defined changes.
        """
        try:
            logger.info(f"Remixing video {video_id}...")

            # Start remix
            video = await asyncio.to_thread(
                self.client.videos.remix,
                video_id,
                prompt=prompt
            )

            logger.info(f"Remix job started: {video.id}, status: {video.status}")

            # Poll for completion
            poll_count = 0
            max_polls = 120

            while video.status in ("queued", "in_progress"):
                poll_count += 1
                if poll_count > max_polls:
                    raise SoraGenerationError("Video remix timed out")

                progress = getattr(video, "progress", 0) or 0
                logger.info(f"Waiting for remix... progress={progress}% (poll {poll_count}/{max_polls})")
                await asyncio.sleep(10)

                video = await asyncio.to_thread(
                    self.client.videos.retrieve,
                    video.id
                )

            if video.status == "failed":
                error_msg = getattr(getattr(video, "error", None), "message", "Video remix failed")
                raise SoraGenerationError(error_msg)

            if video.status != "completed":
                raise SoraGenerationError(f"Unexpected video status: {video.status}")

            # Download remixed video
            logger.info("Downloading remixed video...")
            content = await asyncio.to_thread(
                self.client.videos.download_content,
                video.id,
                variant="video"
            )

            video_bytes = await asyncio.to_thread(content.read)
            video_base64 = base64.b64encode(video_bytes).decode('utf-8')

            return {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "video_id": video.id,
                "original_video_id": video_id,
                "metadata": {
                    "prompt": prompt,
                    "mode": "remix"
                }
            }

        except SoraGenerationError:
            raise
        except Exception as e:
            logger.error(f"Video remix failed: {str(e)}")
            raise SoraGenerationError(f"Failed to remix video: {str(e)}")

    async def download_thumbnail(self, video_id: str) -> bytes:
        """Download thumbnail for a completed video."""
        content = await asyncio.to_thread(
            self.client.videos.download_content,
            video_id,
            variant="thumbnail"
        )
        return await asyncio.to_thread(content.read)

    async def download_spritesheet(self, video_id: str) -> bytes:
        """Download spritesheet for a completed video."""
        content = await asyncio.to_thread(
            self.client.videos.download_content,
            video_id,
            variant="spritesheet"
        )
        return await asyncio.to_thread(content.read)

    def _estimate_cost(
        self,
        size: str,
        duration_seconds: int,
        use_pro_model: bool
    ) -> float:
        """
        Estimate cost based on resolution, duration, and model.

        Sora 2 pricing (approximate):
        - sora-2: ~$0.20 per 8 seconds (720p)
        - sora-2-pro: ~$0.40 per 8 seconds (720p)
        - 1080p adds ~30% premium
        """
        is_1080p = "1920" in size or "1080" in size
        base_cost = 0.40 if use_pro_model else 0.20
        resolution_factor = 1.3 if is_1080p else 1.0
        duration_factor = duration_seconds / 8.0

        return round(base_cost * resolution_factor * duration_factor, 3)

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the Sora model"""
        return {
            "model": self.model,
            "pro_model": self.pro_model,
            "provider": "OpenAI Sora 2",
            "capabilities": [
                "text-to-video",
                "image-to-video",
                "video-remix"
            ],
            "supported_sizes": [
                "1280x720",   # 16:9 720p
                "1920x1080",  # 16:9 1080p
                "720x1280",   # 9:16 720p (vertical)
                "1080x1920"   # 9:16 1080p (vertical)
            ],
            "default_duration": 8,
            "pricing": {
                "sora-2_720p_8s": "~$0.20",
                "sora-2-pro_720p_8s": "~$0.40",
                "1080p_premium": "+30%"
            },
            "restrictions": [
                "No content for under 18",
                "No copyrighted characters/music",
                "No real people/public figures",
                "No faces in input images"
            ]
        }


# Global singleton instance
_sora_service: Optional[SoraService] = None


def get_sora_service() -> SoraService:
    """Get or create the global SoraService instance"""
    global _sora_service
    if _sora_service is None:
        _sora_service = SoraService()
    return _sora_service
