# IMG-001: Image Generation Service (Backend Infrastructure)

**Status**: Not Started  
**Priority**: High  
**Estimated Effort**: 2-3 hours  
**Dependencies**: None

## Objective

Create a new `ImageService` class that integrates Google AI Studio's Nano Banana Pro model for image generation, separate from the existing OpenRouter-based LLM service.

## Technical Specifications

**Model**: `gemini-3-pro-image` (Nano Banana Pro)

**Capabilities**:
- Text-to-image generation (up to 4K resolution)
- Image-to-image editing (add/remove/replace elements)
- Multi-image blending (up to 14 reference images)
- Text rendering in multiple languages
- Google Search grounding for real-time data

**Pricing**:
- 1080p/2K: $0.139 per image
- 4K: $0.24 per image

**API**: Google AI Studio (via `google-generativeai` SDK)

---

## Phase 1: Environment Setup

### 1.1 Install Google AI SDK

```bash
cd margot-backend
pip install google-generativeai --break-system-packages
```

### 1.2 Update `.env`

```bash
# Add to margot-backend/.env
GOOGLE_AI_STUDIO_API_KEY=your_api_key_here

# Image generation settings
IMAGE_MODEL=gemini-3-pro-image
IMAGE_DEFAULT_RESOLUTION=2K  # Options: 1080p, 2K, 4K
IMAGE_ENABLE_SEARCH_GROUNDING=true
```

### 1.3 Update `app/config.py`

```python
# Add to existing Config class
class Config:
    # ... existing config ...
    
    # Image generation settings
    google_ai_api_key: str = os.getenv("GOOGLE_AI_STUDIO_API_KEY", "")
    image_model: str = os.getenv("IMAGE_MODEL", "gemini-3-pro-image")
    image_default_resolution: str = os.getenv("IMAGE_DEFAULT_RESOLUTION", "2K")
    image_enable_search_grounding: bool = os.getenv("IMAGE_ENABLE_SEARCH_GROUNDING", "true").lower() == "true"
    
    def __post_init__(self):
        """Validate configuration"""
        # ... existing validation ...
        
        if not self.google_ai_api_key:
            logger.warning("GOOGLE_AI_STUDIO_API_KEY not set - image generation disabled")

config = Config()
```

---

## Phase 2: Image Service Implementation

### 2.1 Create `app/services/image_service.py`

```python
"""
Image Generation Service

Uses Google AI Studio's Nano Banana Pro (Gemini 3 Pro Image) for:
- Text-to-image generation
- Image-to-image editing
- Multi-image blending
- Text rendering in images
"""

import logging
import base64
from typing import Optional, List, Dict, Any
from io import BytesIO
from PIL import Image as PILImage

import google.generativeai as genai
from google.generativeai.types import GenerationConfig

from app.config import config

logger = logging.getLogger(__name__)


class ImageGenerationError(Exception):
    """Raised when image generation fails"""
    pass


class ImageService:
    """Service for AI image generation and editing"""
    
    def __init__(self):
        """Initialize Google AI Studio client"""
        if not config.google_ai_api_key:
            raise ValueError("GOOGLE_AI_STUDIO_API_KEY not configured")
        
        genai.configure(api_key=config.google_ai_api_key)
        self.model = genai.GenerativeModel(config.image_model)
        logger.info(f"ImageService initialized with model: {config.image_model}")
    
    async def generate_image(
        self,
        prompt: str,
        resolution: Optional[str] = None,
        reference_images: Optional[List[str]] = None,
        enable_search_grounding: Optional[bool] = None,
        aspect_ratio: str = "16:9",
        num_images: int = 1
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
            resolution = resolution or config.image_default_resolution
            enable_search = enable_search_grounding if enable_search_grounding is not None else config.image_enable_search_grounding
            
            logger.info(f"Generating {num_images} image(s) at {resolution} resolution")
            logger.debug(f"Prompt: {prompt[:100]}...")
            
            # Build content list
            contents = [prompt]
            
            # Add reference images if provided
            if reference_images:
                if len(reference_images) > 14:
                    raise ImageGenerationError("Maximum 14 reference images allowed")
                
                for i, img_base64 in enumerate(reference_images):
                    # Decode base64 and convert to PIL Image
                    img_data = base64.b64decode(img_base64)
                    pil_image = PILImage.open(BytesIO(img_data))
                    contents.append(pil_image)
                    logger.debug(f"Added reference image {i+1}/{len(reference_images)}")
            
            # Configure generation
            generation_config = GenerationConfig(
                candidate_count=num_images,
                # Note: Resolution and aspect ratio are set via prompt engineering
                # Google AI Studio doesn't have direct parameters for these
            )
            
            # Enhance prompt with resolution and aspect ratio
            enhanced_prompt = f"{prompt}\n\nGeneration settings: {resolution} resolution, {aspect_ratio} aspect ratio"
            contents[0] = enhanced_prompt
            
            # Generate image(s)
            response = self.model.generate_content(
                contents=contents,
                generation_config=generation_config
            )
            
            # Process results
            results = []
            for i, candidate in enumerate(response.candidates):
                for part in candidate.content.parts:
                    if part.inline_data:
                        # Extract image data
                        image_bytes = part.inline_data.data
                        image_base64 = base64.b64encode(image_bytes).decode('utf-8')
                        
                        # Estimate cost
                        cost = self._estimate_cost(resolution)
                        
                        results.append({
                            "image_data": image_base64,
                            "mime_type": part.inline_data.mime_type,
                            "resolution": resolution,
                            "aspect_ratio": aspect_ratio,
                            "cost_estimate": cost,
                            "metadata": {
                                "prompt": prompt,
                                "model": config.image_model,
                                "search_grounding": enable_search,
                                "reference_images_count": len(reference_images) if reference_images else 0
                            }
                        })
                        
                        logger.info(f"Generated image {i+1}/{num_images} (estimated cost: ${cost})")
            
            if not results:
                raise ImageGenerationError("No images generated in response")
            
            return results
        
        except Exception as e:
            logger.error(f"Image generation failed: {str(e)}")
            raise ImageGenerationError(f"Failed to generate image: {str(e)}")
    
    async def edit_image(
        self,
        base_image: str,
        edit_prompt: str,
        resolution: Optional[str] = None,
        mask: Optional[str] = None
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
            resolution = resolution or config.image_default_resolution
            
            logger.info(f"Editing image at {resolution} resolution")
            logger.debug(f"Edit prompt: {edit_prompt}")
            
            # Decode base64 image
            img_data = base64.b64decode(base_image)
            pil_image = PILImage.open(BytesIO(img_data))
            
            # Build contents
            contents = [edit_prompt, pil_image]
            
            # Add mask if provided
            if mask:
                mask_data = base64.b64decode(mask)
                mask_image = PILImage.open(BytesIO(mask_data))
                contents.append(mask_image)
                logger.debug("Applied edit mask")
            
            # Generate edited image
            response = self.model.generate_content(contents=contents)
            
            # Extract result
            for part in response.candidates[0].content.parts:
                if part.inline_data:
                    edited_image = base64.b64encode(part.inline_data.data).decode('utf-8')
                    
                    return {
                        "image_data": edited_image,
                        "mime_type": part.inline_data.mime_type,
                        "resolution": resolution,
                        "cost_estimate": self._estimate_cost(resolution),
                        "metadata": {
                            "edit_prompt": edit_prompt,
                            "model": config.image_model,
                            "masked_edit": mask is not None
                        }
                    }
            
            raise ImageGenerationError("No edited image in response")
        
        except Exception as e:
            logger.error(f"Image editing failed: {str(e)}")
            raise ImageGenerationError(f"Failed to edit image: {str(e)}")
    
    async def blend_images(
        self,
        images: List[str],
        blend_prompt: str,
        resolution: Optional[str] = None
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
            
            resolution = resolution or config.image_default_resolution
            
            logger.info(f"Blending {len(images)} images at {resolution} resolution")
            
            # Build contents (prompt + all images)
            contents = [blend_prompt]
            
            for i, img_base64 in enumerate(images):
                img_data = base64.b64decode(img_base64)
                pil_image = PILImage.open(BytesIO(img_data))
                contents.append(pil_image)
                logger.debug(f"Added image {i+1}/{len(images)} for blending")
            
            # Generate blended image
            response = self.model.generate_content(contents=contents)
            
            # Extract result
            for part in response.candidates[0].content.parts:
                if part.inline_data:
                    blended_image = base64.b64encode(part.inline_data.data).decode('utf-8')
                    
                    return {
                        "image_data": blended_image,
                        "mime_type": part.inline_data.mime_type,
                        "resolution": resolution,
                        "cost_estimate": self._estimate_cost(resolution),
                        "metadata": {
                            "blend_prompt": blend_prompt,
                            "model": config.image_model,
                            "source_images_count": len(images)
                        }
                    }
            
            raise ImageGenerationError("No blended image in response")
        
        except Exception as e:
            logger.error(f"Image blending failed: {str(e)}")
            raise ImageGenerationError(f"Failed to blend images: {str(e)}")
    
    def _estimate_cost(self, resolution: str) -> float:
        """Estimate cost based on resolution"""
        cost_map = {
            "1080p": 0.139,
            "2K": 0.139,
            "4K": 0.24
        }
        return cost_map.get(resolution, 0.139)
    
    async def get_model_info(self) -> Dict[str, Any]:
        """Get information about the image model"""
        return {
            "model": config.image_model,
            "provider": "Google AI Studio",
            "capabilities": [
                "text-to-image",
                "image-to-image-editing",
                "multi-image-blending",
                "text-rendering",
                "search-grounding"
            ],
            "max_reference_images": 14,
            "supported_resolutions": ["1080p", "2K", "4K"],
            "supported_aspect_ratios": ["1:1", "16:9", "9:16", "4:3", "3:4"],
            "pricing": {
                "1080p": "$0.139",
                "2K": "$0.139",
                "4K": "$0.240"
            }
        }


# Global singleton instance
_image_service: Optional[ImageService] = None


def get_image_service() -> ImageService:
    """Get or create the global ImageService instance"""
    global _image_service
    if _image_service is None:
        _image_service = ImageService()
    return _image_service
```

### 2.2 Create `app/models/image.py` (Pydantic schemas)

```python
"""
Pydantic models for image generation requests/responses
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, validator


class ImageGenerationRequest(BaseModel):
    """Request model for image generation"""
    
    prompt: str = Field(..., min_length=1, max_length=2000, description="Image description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")
    reference_images: Optional[List[str]] = Field(None, description="Base64-encoded reference images (max 14)")
    enable_search_grounding: Optional[bool] = Field(None, description="Enable Google Search for real-time data")
    aspect_ratio: str = Field("16:9", description="1:1, 16:9, 9:16, 4:3, or 3:4")
    num_images: int = Field(1, ge=1, le=4, description="Number of images to generate")
    
    @validator("resolution")
    def validate_resolution(cls, v):
        if v not in ["1080p", "2K", "4K"]:
            raise ValueError("Resolution must be 1080p, 2K, or 4K")
        return v
    
    @validator("aspect_ratio")
    def validate_aspect_ratio(cls, v):
        if v not in ["1:1", "16:9", "9:16", "4:3", "3:4"]:
            raise ValueError("Invalid aspect ratio")
        return v
    
    @validator("reference_images")
    def validate_reference_images(cls, v):
        if v and len(v) > 14:
            raise ValueError("Maximum 14 reference images allowed")
        return v


class ImageEditRequest(BaseModel):
    """Request model for image editing"""
    
    base_image: str = Field(..., description="Base64-encoded source image")
    edit_prompt: str = Field(..., min_length=1, max_length=1000, description="Edit description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")
    mask: Optional[str] = Field(None, description="Base64-encoded mask for targeted edits")
    
    @validator("resolution")
    def validate_resolution(cls, v):
        if v not in ["1080p", "2K", "4K"]:
            raise ValueError("Resolution must be 1080p, 2K, or 4K")
        return v


class ImageBlendRequest(BaseModel):
    """Request model for image blending"""
    
    images: List[str] = Field(..., min_items=2, max_items=14, description="Base64-encoded images to blend")
    blend_prompt: str = Field(..., min_length=1, max_length=1000, description="Blend description")
    resolution: Optional[str] = Field("2K", description="1080p, 2K, or 4K")
    
    @validator("resolution")
    def validate_resolution(cls, v):
        if v not in ["1080p", "2K", "4K"]:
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
```

---

## Phase 3: Testing

### 3.1 Create `tests/test_image_service.py`

```python
"""
Tests for Image Generation Service
"""

import pytest
import base64
from io import BytesIO
from PIL import Image as PILImage

from app.services.image_service import ImageService, ImageGenerationError


@pytest.fixture
def image_service():
    """Create ImageService instance"""
    return ImageService()


@pytest.fixture
def sample_image_base64():
    """Create a sample base64-encoded image"""
    img = PILImage.new('RGB', (100, 100), color='red')
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    img_bytes = buffer.getvalue()
    return base64.b64encode(img_bytes).decode('utf-8')


@pytest.mark.asyncio
async def test_generate_image(image_service):
    """Test basic image generation"""
    result = await image_service.generate_image(
        prompt="A serene mountain landscape at sunset",
        resolution="1080p",
        num_images=1
    )
    
    assert len(result) == 1
    assert "image_data" in result[0]
    assert "cost_estimate" in result[0]
    assert result[0]["resolution"] == "1080p"


@pytest.mark.asyncio
async def test_generate_image_with_reference(image_service, sample_image_base64):
    """Test image generation with reference images"""
    result = await image_service.generate_image(
        prompt="Create a similar landscape",
        resolution="2K",
        reference_images=[sample_image_base64]
    )
    
    assert len(result) == 1
    assert result[0]["metadata"]["reference_images_count"] == 1


@pytest.mark.asyncio
async def test_generate_multiple_images(image_service):
    """Test generating multiple images"""
    result = await image_service.generate_image(
        prompt="Abstract art",
        resolution="1080p",
        num_images=2
    )
    
    assert len(result) == 2


@pytest.mark.asyncio
async def test_edit_image(image_service, sample_image_base64):
    """Test image editing"""
    result = await image_service.edit_image(
        base_image=sample_image_base64,
        edit_prompt="Change the color to blue",
        resolution="2K"
    )
    
    assert "image_data" in result
    assert result["resolution"] == "2K"
    assert result["metadata"]["edit_prompt"] == "Change the color to blue"


@pytest.mark.asyncio
async def test_blend_images(image_service, sample_image_base64):
    """Test image blending"""
    # Create second sample image
    img = PILImage.new('RGB', (100, 100), color='blue')
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    img2_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    
    result = await image_service.blend_images(
        images=[sample_image_base64, img2_base64],
        blend_prompt="Merge into a gradient",
        resolution="2K"
    )
    
    assert "image_data" in result
    assert result["metadata"]["source_images_count"] == 2


@pytest.mark.asyncio
async def test_invalid_resolution(image_service):
    """Test invalid resolution handling"""
    with pytest.raises(ValueError):
        await image_service.generate_image(
            prompt="Test",
            resolution="8K"  # Invalid
        )


@pytest.mark.asyncio
async def test_too_many_reference_images(image_service, sample_image_base64):
    """Test max reference images limit"""
    with pytest.raises(ImageGenerationError):
        await image_service.generate_image(
            prompt="Test",
            reference_images=[sample_image_base64] * 15  # Too many
        )


@pytest.mark.asyncio
async def test_get_model_info(image_service):
    """Test model info retrieval"""
    info = await image_service.get_model_info()
    
    assert info["model"] == "gemini-3-pro-image"
    assert "text-to-image" in info["capabilities"]
    assert info["max_reference_images"] == 14
```

### 3.2 Manual Testing Script

Create `scripts/test_image_generation.py`:

```python
"""
Manual testing script for image generation
"""

import asyncio
import base64
from app.services.image_service import get_image_service


async def main():
    service = get_image_service()
    
    # Test 1: Simple text-to-image
    print("Test 1: Generating image from text...")
    result = await service.generate_image(
        prompt="A futuristic AI assistant robot in a modern office, photorealistic",
        resolution="2K",
        aspect_ratio="16:9"
    )
    
    # Save image
    with open("generated_image.png", "wb") as f:
        f.write(base64.b64decode(result[0]["image_data"]))
    
    print(f"✅ Generated image saved to generated_image.png")
    print(f"   Cost: ${result[0]['cost_estimate']}")
    
    # Test 2: Get model info
    print("\nTest 2: Getting model info...")
    info = await service.get_model_info()
    print(f"✅ Model: {info['model']}")
    print(f"   Capabilities: {', '.join(info['capabilities'])}")


if __name__ == "__main__":
    asyncio.run(main())
```

---

## Success Criteria

- ✅ `ImageService` class successfully initializes with Google AI Studio API key
- ✅ `generate_image()` creates images from text prompts
- ✅ `edit_image()` modifies existing images
- ✅ `blend_images()` merges multiple images
- ✅ All tests pass (8/8)
- ✅ Manual test script generates valid PNG images
- ✅ Cost estimation working correctly
- ✅ Error handling graceful (invalid inputs, API failures)

## Files Created/Modified

**New Files**:
- `app/services/image_service.py` (300+ lines)
- `app/models/image.py` (100+ lines)
- `tests/test_image_service.py` (150+ lines)
- `scripts/test_image_generation.py` (50+ lines)

**Modified Files**:
- `margot-backend/.env` (add Google AI Studio config)
- `margot-backend/app/config.py` (add image config)
- `margot-backend/requirements.txt` (add `google-generativeai`)

## Rollback Plan

If issues arise:

```bash
# 1. Remove Google AI SDK
pip uninstall google-generativeai -y

# 2. Revert config changes
git checkout HEAD -- app/config.py .env

# 3. Delete new files
rm app/services/image_service.py
rm app/models/image.py
rm tests/test_image_service.py
rm scripts/test_image_generation.py
```

## Estimated Effort

**2-3 hours** for implementation and testing

## Next Steps

After completing this ticket, proceed to **IMG-002** (MCP Image Tools) to integrate image generation into the tool-calling system.
