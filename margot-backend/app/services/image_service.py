"""
Image Generation Service

Uses Google AI Studio's Nano Banana Pro (Gemini 2.0 Flash) for:
- Text-to-image generation
- Image-to-image editing
- Multi-image blending
- Text rendering in images
"""

import logging
import base64
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from io import BytesIO
from PIL import Image as PILImage

from app.config import settings

logger = logging.getLogger(__name__)


# Lazy type-only imports to avoid startup import side effects
if TYPE_CHECKING:
    from google import genai
    from google.genai import types


class ImageGenerationError(Exception):
    """Raised when image generation fails"""

    pass


class ImageService:
    """Service for AI image generation and editing"""

    def __init__(self):
        """Initialize Google AI Studio client"""
        if not settings.google_ai_studio_api_key:
            raise ValueError("GOOGLE_AI_STUDIO_API_KEY not configured")

        # Lazy imports to avoid startup import side effects
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=settings.google_ai_studio_api_key)
        self.types = types
        logger.info(f"ImageService initialized with model: {settings.image_model}")

    async def generate_image(
        self,
        prompt: str,
        resolution: Optional[str] = None,
        reference_images: Optional[List[str]] = None,
        enable_search_grounding: Optional[bool] = None,
        aspect_ratio: str = "16:9",
        num_images: int = 1,
    ) -> List[Dict[str, Any]]:
        """
        Generate image(s) from text prompt.

        Args:
            prompt: Text description of desired image
            resolution: "1080p", "2K", or "4K" (default: from config)
            reference_images: List of base64-encoded reference images (max 14)
            enable_search_grounding: Enable Google Search for real-time data
            aspect_ratio: "1:1", "16:9", "9:16", "4:3", "3:4" (default: 16:9)
            num_images: Number of images to generate (1-4)

        Returns:
            List of dicts with:
                - image_data: base64-encoded PNG image
                - resolution: actual resolution used
                - cost_estimate: estimated cost in USD
                - metadata: generation metadata

        Raises:
            ImageGenerationError: If generation fails
        """
        try:
            resolution = resolution or settings.image_default_resolution
            enable_search = (
                enable_search_grounding
                if enable_search_grounding is not None
                else settings.image_enable_search_grounding
            )

            logger.info(f"Generating {num_images} image(s) at {resolution} resolution")
            logger.debug(f"Prompt: {prompt[:100]}...")

            # Validate inputs
            if resolution not in ["1080p", "2K", "4K"]:
                raise ValueError(
                    f"Invalid resolution: {resolution}. Must be 1080p, 2K, or 4K"
                )

            if aspect_ratio not in ["1:1", "16:9", "9:16", "4:3", "3:4"]:
                raise ValueError(f"Invalid aspect ratio: {aspect_ratio}")

            if num_images < 1 or num_images > 4:
                raise ValueError("num_images must be between 1 and 4")

            # Build content list
            contents: List[Any] = [prompt]

            # Add reference images if provided
            if reference_images:
                if len(reference_images) > 14:
                    raise ImageGenerationError("Maximum 14 reference images allowed")

                for i, img_base64 in enumerate(reference_images):
                    # Decode base64 and convert to PIL Image
                    img_data = base64.b64decode(img_base64)
                    pil_image = PILImage.open(BytesIO(img_data))
                    contents.append(pil_image)
                    logger.debug(
                        f"Added reference image {i + 1}/{len(reference_images)}"
                    )

            # Configure generation
            generation_config = self.types.GenerateContentConfig(
                candidate_count=num_images,
            )

            # Enhance prompt with resolution and aspect ratio
            enhanced_prompt = f"{prompt}\n\nGeneration settings: {resolution} resolution, {aspect_ratio} aspect ratio"
            contents[0] = enhanced_prompt

            # Generate image(s)
            response = self.client.models.generate_content(
                model=settings.image_model,
                contents=contents,
                config=generation_config,
            )

            # Process results
            results = []
            for i, candidate in enumerate(response.candidates):
                for part in candidate.content.parts:
                    if hasattr(part, "inline_data") and part.inline_data:
                        # Extract image data
                        image_bytes = part.inline_data.data
                        image_base64 = base64.b64encode(image_bytes).decode("utf-8")

                        # Estimate cost
                        cost = self._estimate_cost(resolution)

                        results.append(
                            {
                                "image_data": image_base64,
                                "mime_type": part.inline_data.mime_type,
                                "resolution": resolution,
                                "aspect_ratio": aspect_ratio,
                                "cost_estimate": cost,
                                "metadata": {
                                    "prompt": prompt,
                                    "model": settings.image_model,
                                    "search_grounding": enable_search,
                                    "reference_images_count": len(reference_images)
                                    if reference_images
                                    else 0,
                                },
                            }
                        )

                        logger.info(
                            f"Generated image {len(results)}/{num_images} (estimated cost: ${cost})"
                        )

            if not results:
                # Check if we got text response instead of image
                text_response = ""
                for candidate in response.candidates:
                    for part in candidate.content.parts:
                        if hasattr(part, "text") and part.text:
                            text_response += part.text

                if text_response:
                    logger.warning(
                        f"Got text response instead of image: {text_response[:200]}..."
                    )
                    raise ImageGenerationError(
                        f"Model returned text instead of image: {text_response[:500]}"
                    )

                raise ImageGenerationError("No images generated in response")

            return results

        except ImageGenerationError:
            raise
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Image generation failed: {str(e)}")
            raise ImageGenerationError(f"Failed to generate image: {str(e)}")

    async def edit_image(
        self,
        base_image: str,
        edit_prompt: str,
        resolution: Optional[str] = None,
        mask: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Edit an existing image using natural language.

        Args:
            base_image: Base64-encoded source image
            edit_prompt: Natural language description of edits
            resolution: Output resolution (default: from config)
            mask: Optional base64-encoded mask for targeted edits

        Returns:
            Dict with edited image data and metadata

        Example:
            edit_image(
                base_image="...",
                edit_prompt="Change the sky to sunset colors and add birds"
            )
        """
        try:
            resolution = resolution or settings.image_default_resolution

            logger.info(f"Editing image at {resolution} resolution")
            logger.debug(f"Edit prompt: {edit_prompt}")

            # Decode base64 image
            img_data = base64.b64decode(base_image)
            pil_image = PILImage.open(BytesIO(img_data))

            # Build contents
            contents: List[Any] = [edit_prompt, pil_image]

            # Add mask if provided
            if mask:
                mask_data = base64.b64decode(mask)
                mask_image = PILImage.open(BytesIO(mask_data))
                contents.append(mask_image)
                logger.debug("Applied edit mask")

            # Generate edited image
            response = self.client.models.generate_content(
                model=settings.image_model,
                contents=contents,
            )

            # Extract result
            for part in response.candidates[0].content.parts:
                if hasattr(part, "inline_data") and part.inline_data:
                    edited_image = base64.b64encode(part.inline_data.data).decode(
                        "utf-8"
                    )

                    return {
                        "image_data": edited_image,
                        "mime_type": part.inline_data.mime_type,
                        "resolution": resolution,
                        "cost_estimate": self._estimate_cost(resolution),
                        "metadata": {
                            "edit_prompt": edit_prompt,
                            "model": settings.image_model,
                            "masked_edit": mask is not None,
                        },
                    }

            raise ImageGenerationError("No edited image in response")

        except ImageGenerationError:
            raise
        except Exception as e:
            logger.error(f"Image editing failed: {str(e)}")
            raise ImageGenerationError(f"Failed to edit image: {str(e)}")

    async def blend_images(
        self, images: List[str], blend_prompt: str, resolution: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Blend multiple images into a single image.

        Args:
            images: List of base64-encoded images (2-14 images)
            blend_prompt: Description of how to blend images
            resolution: Output resolution (default: from config)

        Returns:
            Dict with blended image data and metadata

        Example:
            blend_images(
                images=[image1_b64, image2_b64],
                blend_prompt="Merge these images into a single panorama"
            )
        """
        try:
            if len(images) < 2:
                raise ImageGenerationError("At least 2 images required for blending")
            if len(images) > 14:
                raise ImageGenerationError("Maximum 14 images allowed for blending")

            resolution = resolution or settings.image_default_resolution

            logger.info(f"Blending {len(images)} images at {resolution} resolution")

            # Build contents (prompt + all images)
            contents: List[Any] = [blend_prompt]

            for i, img_base64 in enumerate(images):
                img_data = base64.b64decode(img_base64)
                pil_image = PILImage.open(BytesIO(img_data))
                contents.append(pil_image)
                logger.debug(f"Added image {i + 1}/{len(images)} for blending")

            # Generate blended image
            response = self.client.models.generate_content(
                model=settings.image_model,
                contents=contents,
            )

            # Extract result
            for part in response.candidates[0].content.parts:
                if hasattr(part, "inline_data") and part.inline_data:
                    blended_image = base64.b64encode(part.inline_data.data).decode(
                        "utf-8"
                    )

                    return {
                        "image_data": blended_image,
                        "mime_type": part.inline_data.mime_type,
                        "resolution": resolution,
                        "cost_estimate": self._estimate_cost(resolution),
                        "metadata": {
                            "blend_prompt": blend_prompt,
                            "model": settings.image_model,
                            "source_images_count": len(images),
                        },
                    }

            raise ImageGenerationError("No blended image in response")

        except ImageGenerationError:
            raise
        except Exception as e:
            logger.error(f"Image blending failed: {str(e)}")
            raise ImageGenerationError(f"Failed to blend images: {str(e)}")

    def _estimate_cost(self, resolution: str) -> float:
        """Estimate cost based on resolution"""
        cost_map = {"1080p": 0.139, "2K": 0.139, "4K": 0.24}
        return cost_map.get(resolution, 0.139)

    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the image model"""
        return {
            "model": settings.image_model,
            "provider": "Google AI Studio",
            "capabilities": [
                "text-to-image",
                "image-to-image-editing",
                "multi-image-blending",
                "text-rendering",
                "search-grounding",
            ],
            "max_reference_images": 14,
            "supported_resolutions": ["1080p", "2K", "4K"],
            "supported_aspect_ratios": ["1:1", "16:9", "9:16", "4:3", "3:4"],
            "pricing": {"1080p": "$0.139", "2K": "$0.139", "4K": "$0.240"},
        }


# Global singleton instance
_image_service: Optional[ImageService] = None


def get_image_service() -> ImageService:
    """Get or create the global ImageService instance"""
    global _image_service
    if _image_service is None:
        _image_service = ImageService()
    return _image_service
