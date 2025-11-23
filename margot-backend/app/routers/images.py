"""
API endpoints for image generation (REST API access)

These endpoints provide direct REST access to the ImageService for:
- External API users
- Testing and debugging
- Future integrations

Note: For chat-based image generation, use the Nano Banana toggle
which routes through /api/chat with use_nano_banana=true
"""

from fastapi import APIRouter, HTTPException, status
from typing import List
import logging

from app.models.image import (
    ImageGenerationRequest,
    ImageEditRequest,
    ImageBlendRequest,
    ImageResponse,
    ImageModelInfo
)
from app.services.image_service import get_image_service, ImageGenerationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/images", tags=["images"])


@router.post("/generate", response_model=List[ImageResponse])
async def generate_images(request: ImageGenerationRequest):
    """
    Generate image(s) from text prompt.

    Returns list of base64-encoded images with metadata.

    Example:
        POST /api/images/generate
        {
            "prompt": "A futuristic cityscape at sunset",
            "resolution": "2K",
            "aspect_ratio": "16:9",
            "num_images": 1
        }
    """
    try:
        service = get_image_service()

        results = await service.generate_image(
            prompt=request.prompt,
            resolution=request.resolution,
            reference_images=request.reference_images,
            enable_search_grounding=request.enable_search_grounding,
            aspect_ratio=request.aspect_ratio,
            num_images=request.num_images
        )

        return results

    except ImageGenerationError as e:
        logger.error(f"Image generation failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Image generation failed"
        )


@router.post("/edit", response_model=ImageResponse)
async def edit_image(request: ImageEditRequest):
    """
    Edit an existing image using natural language.

    Returns edited image with metadata.

    Example:
        POST /api/images/edit
        {
            "base_image": "<base64-encoded image>",
            "edit_prompt": "Change the sky to sunset colors",
            "resolution": "2K"
        }
    """
    try:
        service = get_image_service()

        result = await service.edit_image(
            base_image=request.base_image,
            edit_prompt=request.edit_prompt,
            resolution=request.resolution,
            mask=request.mask
        )

        return result

    except ImageGenerationError as e:
        logger.error(f"Image editing failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Image editing failed"
        )


@router.post("/blend", response_model=ImageResponse)
async def blend_images(request: ImageBlendRequest):
    """
    Blend multiple images into one.

    Returns blended image with metadata.

    Example:
        POST /api/images/blend
        {
            "images": ["<base64-img1>", "<base64-img2>"],
            "blend_prompt": "Merge these into a panorama",
            "resolution": "2K"
        }
    """
    try:
        service = get_image_service()

        result = await service.blend_images(
            images=request.images,
            blend_prompt=request.blend_prompt,
            resolution=request.resolution
        )

        return result

    except ImageGenerationError as e:
        logger.error(f"Image blending failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Image blending failed"
        )


@router.get("/capabilities", response_model=ImageModelInfo)
async def get_capabilities():
    """
    Get information about image generation capabilities.

    Returns model info, supported features, and pricing.

    Example response:
        {
            "model": "gemini-2.0-flash-preview-image-generation",
            "provider": "Google AI Studio",
            "capabilities": ["text-to-image", "image-to-image-editing", ...],
            "max_reference_images": 14,
            "supported_resolutions": ["1080p", "2K", "4K"],
            "supported_aspect_ratios": ["1:1", "16:9", "9:16", "4:3", "3:4"],
            "pricing": {"1080p": "$0.139", "2K": "$0.139", "4K": "$0.240"}
        }
    """
    try:
        service = get_image_service()
        info = await service.get_model_info()
        return info

    except Exception as e:
        logger.error(f"Failed to get model info: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve model information"
        )
