"""
Tests for Image Generation Service
"""

import pytest
import base64
from io import BytesIO
from unittest.mock import patch, MagicMock, AsyncMock
from PIL import Image as PILImage

from app.services.image_service import ImageService, ImageGenerationError, get_image_service
from app.models.image import (
    ImageGenerationRequest,
    ImageEditRequest,
    ImageBlendRequest,
    ImageResponse,
    ImageModelInfo
)


@pytest.fixture
def sample_image_base64():
    """Create a sample base64-encoded image"""
    img = PILImage.new('RGB', (100, 100), color='red')
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    img_bytes = buffer.getvalue()
    return base64.b64encode(img_bytes).decode('utf-8')


@pytest.fixture
def mock_genai_response():
    """Create a mock response from Google AI"""
    mock_response = MagicMock()
    mock_candidate = MagicMock()
    mock_part = MagicMock()

    # Create a real test image
    img = PILImage.new('RGB', (100, 100), color='blue')
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    img_bytes = buffer.getvalue()

    mock_part.inline_data = MagicMock()
    mock_part.inline_data.data = img_bytes
    mock_part.inline_data.mime_type = "image/png"

    mock_candidate.content.parts = [mock_part]
    mock_response.candidates = [mock_candidate]

    return mock_response


class TestImageGenerationRequest:
    """Test Pydantic request models"""

    def test_valid_generation_request(self):
        """Test valid image generation request"""
        request = ImageGenerationRequest(
            prompt="A serene mountain landscape",
            resolution="2K",
            aspect_ratio="16:9",
            num_images=1
        )
        assert request.prompt == "A serene mountain landscape"
        assert request.resolution == "2K"
        assert request.aspect_ratio == "16:9"
        assert request.num_images == 1

    def test_invalid_resolution(self):
        """Test invalid resolution validation"""
        with pytest.raises(ValueError, match="Resolution must be"):
            ImageGenerationRequest(
                prompt="Test",
                resolution="8K"
            )

    def test_invalid_aspect_ratio(self):
        """Test invalid aspect ratio validation"""
        with pytest.raises(ValueError, match="Invalid aspect ratio"):
            ImageGenerationRequest(
                prompt="Test",
                aspect_ratio="21:9"
            )

    def test_too_many_reference_images(self):
        """Test max reference images validation"""
        with pytest.raises(ValueError, match="Maximum 14"):
            ImageGenerationRequest(
                prompt="Test",
                reference_images=["img"] * 15
            )

    def test_num_images_bounds(self):
        """Test num_images validation"""
        # Valid range
        request = ImageGenerationRequest(prompt="Test", num_images=4)
        assert request.num_images == 4

        # Too many
        with pytest.raises(ValueError):
            ImageGenerationRequest(prompt="Test", num_images=5)

        # Too few
        with pytest.raises(ValueError):
            ImageGenerationRequest(prompt="Test", num_images=0)


class TestImageEditRequest:
    """Test edit request model"""

    def test_valid_edit_request(self, sample_image_base64):
        """Test valid edit request"""
        request = ImageEditRequest(
            base_image=sample_image_base64,
            edit_prompt="Change the color to blue",
            resolution="2K"
        )
        assert request.edit_prompt == "Change the color to blue"
        assert request.resolution == "2K"

    def test_edit_with_mask(self, sample_image_base64):
        """Test edit request with mask"""
        request = ImageEditRequest(
            base_image=sample_image_base64,
            edit_prompt="Edit the center",
            mask=sample_image_base64
        )
        assert request.mask is not None


class TestImageBlendRequest:
    """Test blend request model"""

    def test_valid_blend_request(self, sample_image_base64):
        """Test valid blend request"""
        request = ImageBlendRequest(
            images=[sample_image_base64, sample_image_base64],
            blend_prompt="Merge into panorama"
        )
        assert len(request.images) == 2

    def test_minimum_images(self, sample_image_base64):
        """Test minimum images requirement"""
        with pytest.raises(ValueError):
            ImageBlendRequest(
                images=[sample_image_base64],
                blend_prompt="Test"
            )


class TestImageService:
    """Test ImageService methods"""

    @pytest.fixture
    def image_service(self):
        """Create ImageService with mocked genai"""
        with patch('app.services.image_service.genai') as mock_genai:
            with patch('app.services.image_service.settings') as mock_settings:
                mock_settings.google_ai_studio_api_key = "test-key"
                mock_settings.image_model = "gemini-3-pro-image"
                mock_settings.image_default_resolution = "2K"
                mock_settings.image_enable_search_grounding = True

                service = ImageService()
                return service

    @pytest.mark.asyncio
    async def test_generate_image_success(self, image_service, mock_genai_response):
        """Test successful image generation"""
        image_service.model.generate_content = MagicMock(return_value=mock_genai_response)

        result = await image_service.generate_image(
            prompt="A serene mountain landscape",
            resolution="2K",
            num_images=1
        )

        assert len(result) == 1
        assert "image_data" in result[0]
        assert result[0]["resolution"] == "2K"
        assert result[0]["cost_estimate"] == 0.139

    @pytest.mark.asyncio
    async def test_generate_image_invalid_resolution(self, image_service):
        """Test invalid resolution handling"""
        with pytest.raises(ValueError, match="Invalid resolution"):
            await image_service.generate_image(
                prompt="Test",
                resolution="8K"
            )

    @pytest.mark.asyncio
    async def test_generate_image_invalid_aspect_ratio(self, image_service):
        """Test invalid aspect ratio handling"""
        with pytest.raises(ValueError, match="Invalid aspect ratio"):
            await image_service.generate_image(
                prompt="Test",
                aspect_ratio="21:9"
            )

    @pytest.mark.asyncio
    async def test_generate_image_invalid_num_images(self, image_service):
        """Test invalid num_images handling"""
        with pytest.raises(ValueError, match="num_images must be"):
            await image_service.generate_image(
                prompt="Test",
                num_images=5
            )

    @pytest.mark.asyncio
    async def test_generate_image_too_many_references(self, image_service, sample_image_base64):
        """Test max reference images limit"""
        with pytest.raises(ImageGenerationError, match="Maximum 14"):
            await image_service.generate_image(
                prompt="Test",
                reference_images=[sample_image_base64] * 15
            )

    @pytest.mark.asyncio
    async def test_edit_image_success(self, image_service, sample_image_base64, mock_genai_response):
        """Test successful image editing"""
        image_service.model.generate_content = MagicMock(return_value=mock_genai_response)

        result = await image_service.edit_image(
            base_image=sample_image_base64,
            edit_prompt="Change to blue",
            resolution="2K"
        )

        assert "image_data" in result
        assert result["resolution"] == "2K"
        assert result["metadata"]["edit_prompt"] == "Change to blue"

    @pytest.mark.asyncio
    async def test_blend_images_success(self, image_service, sample_image_base64, mock_genai_response):
        """Test successful image blending"""
        image_service.model.generate_content = MagicMock(return_value=mock_genai_response)

        result = await image_service.blend_images(
            images=[sample_image_base64, sample_image_base64],
            blend_prompt="Merge into gradient",
            resolution="2K"
        )

        assert "image_data" in result
        assert result["metadata"]["source_images_count"] == 2

    @pytest.mark.asyncio
    async def test_blend_images_too_few(self, image_service, sample_image_base64):
        """Test minimum images for blending"""
        with pytest.raises(ImageGenerationError, match="At least 2"):
            await image_service.blend_images(
                images=[sample_image_base64],
                blend_prompt="Test"
            )

    @pytest.mark.asyncio
    async def test_blend_images_too_many(self, image_service, sample_image_base64):
        """Test max images for blending"""
        with pytest.raises(ImageGenerationError, match="Maximum 14"):
            await image_service.blend_images(
                images=[sample_image_base64] * 15,
                blend_prompt="Test"
            )

    @pytest.mark.asyncio
    async def test_get_model_info(self, image_service):
        """Test model info retrieval"""
        info = await image_service.get_model_info()

        assert info["model"] == "gemini-3-pro-image-preview"
        assert "text-to-image" in info["capabilities"]
        assert info["max_reference_images"] == 14
        assert "2K" in info["supported_resolutions"]

    def test_cost_estimation(self, image_service):
        """Test cost estimation"""
        assert image_service._estimate_cost("1080p") == 0.139
        assert image_service._estimate_cost("2K") == 0.139
        assert image_service._estimate_cost("4K") == 0.24
        assert image_service._estimate_cost("unknown") == 0.139  # Default


class TestImageResponse:
    """Test response model"""

    def test_valid_response(self):
        """Test valid image response"""
        response = ImageResponse(
            image_data="base64data",
            mime_type="image/png",
            resolution="2K",
            aspect_ratio="16:9",
            cost_estimate=0.139,
            metadata={"prompt": "test"}
        )
        assert response.image_data == "base64data"
        assert response.cost_estimate == 0.139


class TestImageModelInfo:
    """Test model info schema"""

    def test_valid_model_info(self):
        """Test valid model info"""
        info = ImageModelInfo(
            model="gemini-3-pro-image",
            provider="Google AI Studio",
            capabilities=["text-to-image"],
            max_reference_images=14,
            supported_resolutions=["1080p", "2K", "4K"],
            supported_aspect_ratios=["16:9", "1:1"],
            pricing={"2K": "$0.139"}
        )
        assert info.model == "gemini-3-pro-image"
        assert info.max_reference_images == 14
