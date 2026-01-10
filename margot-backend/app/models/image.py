"""
Pydantic models for image generation requests/responses
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class ImageGenerationRequest(BaseModel):
    """Request model for image generation"""

    prompt: str = Field(..., min_length=1, max_length=2000, description="Image description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")
    reference_images: Optional[List[str]] = Field(None, description="Base64-encoded reference images (max 14)")
    enable_search_grounding: Optional[bool] = Field(None, description="Enable Google Search for real-time data")
    aspect_ratio: str = Field("16:9", description="1:1, 16:9, 9:16, 4:3, or 3:4")
    num_images: int = Field(1, ge=1, le=4, description="Number of images to generate")

    @field_validator("resolution")
    @classmethod
    def validate_resolution(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ["1080p", "2K", "4K"]:
            raise ValueError("Resolution must be 1080p, 2K, or 4K")
        return v

    @field_validator("aspect_ratio")
    @classmethod
    def validate_aspect_ratio(cls, v: str) -> str:
        if v not in ["1:1", "16:9", "9:16", "4:3", "3:4"]:
            raise ValueError("Invalid aspect ratio")
        return v

    @field_validator("reference_images")
    @classmethod
    def validate_reference_images(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v and len(v) > 14:
            raise ValueError("Maximum 14 reference images allowed")
        return v


class ImageEditRequest(BaseModel):
    """Request model for image editing"""

    base_image: str = Field(..., description="Base64-encoded source image")
    edit_prompt: str = Field(..., min_length=1, max_length=1000, description="Edit description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")
    mask: Optional[str] = Field(None, description="Base64-encoded mask for targeted edits")

    @field_validator("resolution")
    @classmethod
    def validate_resolution(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ["1080p", "2K", "4K"]:
            raise ValueError("Resolution must be 1080p, 2K, or 4K")
        return v


class ImageBlendRequest(BaseModel):
    """Request model for image blending"""

    images: List[str] = Field(..., min_length=2, max_length=14, description="Base64-encoded images to blend")
    blend_prompt: str = Field(..., min_length=1, max_length=1000, description="Blend description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")

    @field_validator("resolution")
    @classmethod
    def validate_resolution(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ["1080p", "2K", "4K"]:
            raise ValueError("Resolution must be 1080p, 2K, or 4K")
        return v


class ImageResponse(BaseModel):
    """Response model for image generation"""

    image_data: str = Field(..., description="Base64-encoded image")
    mime_type: str = Field(..., description="Image MIME type")
    resolution: str = Field(..., description="Actual resolution used")
    aspect_ratio: Optional[str] = Field(None, description="Aspect ratio")
    cost_estimate: float = Field(..., description="Estimated cost in USD")
    metadata: Dict[str, Any] = Field(..., description="Generation metadata")


class ImageModelInfo(BaseModel):
    """Information about the image model"""

    model: str
    provider: str
    capabilities: List[str]
    max_reference_images: int
    supported_resolutions: List[str]
    supported_aspect_ratios: List[str]
    pricing: Dict[str, str]
