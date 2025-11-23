"""
Tests for Image API endpoints (/api/images/*)

These tests verify the REST API layer works correctly.
Note: Tests use mocked ImageService to avoid actual API calls.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


# Sample test data
SAMPLE_IMAGE_RESPONSE = {
    "image_data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "mime_type": "image/png",
    "resolution": "2K",
    "aspect_ratio": "16:9",
    "cost_estimate": 0.139,
    "metadata": {
        "prompt": "test prompt",
        "model": "gemini-2.0-flash-preview-image-generation",
        "search_grounding": False,
        "reference_images_count": 0
    }
}

SAMPLE_MODEL_INFO = {
    "model": "gemini-2.0-flash-preview-image-generation",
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


class TestGenerateEndpoint:
    """Tests for POST /api/images/generate"""

    @patch('app.routers.images.get_image_service')
    def test_generate_single_image_success(self, mock_get_service):
        """Test successful single image generation"""
        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(return_value=[SAMPLE_IMAGE_RESPONSE])
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "A beautiful sunset over mountains",
                "resolution": "2K",
                "aspect_ratio": "16:9",
                "num_images": 1
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert "image_data" in data[0]
        assert "mime_type" in data[0]
        assert data[0]["resolution"] == "2K"

    @patch('app.routers.images.get_image_service')
    def test_generate_multiple_images(self, mock_get_service):
        """Test generating multiple images"""
        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(return_value=[
            SAMPLE_IMAGE_RESPONSE,
            SAMPLE_IMAGE_RESPONSE,
            SAMPLE_IMAGE_RESPONSE
        ])
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Abstract art",
                "num_images": 3
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    def test_generate_missing_prompt(self):
        """Test validation error when prompt is missing"""
        response = client.post(
            "/api/images/generate",
            json={
                "resolution": "2K"
            }
        )

        assert response.status_code == 422  # Validation error

    def test_generate_invalid_resolution(self):
        """Test validation error for invalid resolution"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Test image",
                "resolution": "8K"  # Invalid
            }
        )

        assert response.status_code == 422

    def test_generate_invalid_aspect_ratio(self):
        """Test validation error for invalid aspect ratio"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Test image",
                "aspect_ratio": "2:1"  # Invalid
            }
        )

        assert response.status_code == 422

    def test_generate_too_many_images(self):
        """Test validation error when requesting too many images"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Test image",
                "num_images": 10  # Max is 4
            }
        )

        assert response.status_code == 422

    @patch('app.routers.images.get_image_service')
    def test_generate_with_reference_images(self, mock_get_service):
        """Test generation with reference images"""
        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(return_value=[SAMPLE_IMAGE_RESPONSE])
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Make a variation of this",
                "reference_images": [
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
                ]
            }
        )

        assert response.status_code == 200
        mock_service.generate_image.assert_called_once()
        call_args = mock_service.generate_image.call_args
        assert call_args.kwargs["reference_images"] is not None


class TestEditEndpoint:
    """Tests for POST /api/images/edit"""

    @patch('app.routers.images.get_image_service')
    def test_edit_image_success(self, mock_get_service):
        """Test successful image editing"""
        mock_service = MagicMock()
        mock_service.edit_image = AsyncMock(return_value=SAMPLE_IMAGE_RESPONSE)
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/edit",
            json={
                "base_image": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "edit_prompt": "Change the sky to purple"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "image_data" in data
        assert "mime_type" in data

    def test_edit_missing_base_image(self):
        """Test validation error when base_image is missing"""
        response = client.post(
            "/api/images/edit",
            json={
                "edit_prompt": "Make it brighter"
            }
        )

        assert response.status_code == 422

    def test_edit_missing_prompt(self):
        """Test validation error when edit_prompt is missing"""
        response = client.post(
            "/api/images/edit",
            json={
                "base_image": "somebase64data"
            }
        )

        assert response.status_code == 422

    @patch('app.routers.images.get_image_service')
    def test_edit_with_mask(self, mock_get_service):
        """Test editing with a mask for targeted edits"""
        mock_service = MagicMock()
        mock_service.edit_image = AsyncMock(return_value=SAMPLE_IMAGE_RESPONSE)
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/edit",
            json={
                "base_image": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                "edit_prompt": "Replace the masked area with flowers",
                "mask": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
            }
        )

        assert response.status_code == 200
        call_args = mock_service.edit_image.call_args
        assert call_args.kwargs["mask"] is not None


class TestBlendEndpoint:
    """Tests for POST /api/images/blend"""

    @patch('app.routers.images.get_image_service')
    def test_blend_images_success(self, mock_get_service):
        """Test successful image blending"""
        mock_service = MagicMock()
        mock_service.blend_images = AsyncMock(return_value=SAMPLE_IMAGE_RESPONSE)
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/blend",
            json={
                "images": [
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
                ],
                "blend_prompt": "Create a panorama from these images"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "image_data" in data

    def test_blend_single_image_error(self):
        """Test validation error when only one image provided"""
        response = client.post(
            "/api/images/blend",
            json={
                "images": ["oneimage"],
                "blend_prompt": "Blend this"
            }
        )

        assert response.status_code == 422  # Need at least 2

    def test_blend_missing_prompt(self):
        """Test validation error when blend_prompt is missing"""
        response = client.post(
            "/api/images/blend",
            json={
                "images": ["img1", "img2"]
            }
        )

        assert response.status_code == 422


class TestCapabilitiesEndpoint:
    """Tests for GET /api/images/capabilities"""

    @patch('app.routers.images.get_image_service')
    def test_get_capabilities_success(self, mock_get_service):
        """Test successful capabilities retrieval"""
        mock_service = MagicMock()
        mock_service.get_model_info = AsyncMock(return_value=SAMPLE_MODEL_INFO)
        mock_get_service.return_value = mock_service

        response = client.get("/api/images/capabilities")

        assert response.status_code == 200
        data = response.json()
        assert data["model"] == "gemini-2.0-flash-preview-image-generation"
        assert "capabilities" in data
        assert "text-to-image" in data["capabilities"]
        assert "supported_resolutions" in data
        assert "pricing" in data


class TestErrorHandling:
    """Tests for error handling in API endpoints"""

    @patch('app.routers.images.get_image_service')
    def test_image_generation_error(self, mock_get_service):
        """Test handling of ImageGenerationError"""
        from app.services.image_service import ImageGenerationError

        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(
            side_effect=ImageGenerationError("Content policy violation")
        )
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/generate",
            json={"prompt": "Test prompt"}
        )

        assert response.status_code == 400
        assert "Content policy violation" in response.json()["detail"]

    @patch('app.routers.images.get_image_service')
    def test_unexpected_error(self, mock_get_service):
        """Test handling of unexpected errors"""
        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(
            side_effect=Exception("Unexpected error")
        )
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/images/generate",
            json={"prompt": "Test prompt"}
        )

        assert response.status_code == 500
        assert "Image generation failed" in response.json()["detail"]
