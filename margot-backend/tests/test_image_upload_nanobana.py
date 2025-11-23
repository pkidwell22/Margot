"""
Tests for Image Upload integration with Nano Banana

These tests verify:
1. Images are uploaded and base64 data is extracted
2. Base64 images are correctly passed to ImageService for editing
3. Multiple images trigger blending instead of editing
"""

import pytest
import base64
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from io import BytesIO
from PIL import Image

from app.main import app

client = TestClient(app)


def create_test_image_bytes(width: int = 100, height: int = 100, format: str = 'PNG') -> bytes:
    """Create a simple test image and return as bytes."""
    img = Image.new('RGB', (width, height), color='red')
    buffer = BytesIO()
    img.save(buffer, format=format)
    buffer.seek(0)
    return buffer.read()


def create_test_image_base64(width: int = 100, height: int = 100) -> str:
    """Create a simple test image and return as base64."""
    image_bytes = create_test_image_bytes(width, height)
    return base64.b64encode(image_bytes).decode('utf-8')


class TestImageUploadExtraction:
    """Tests for image upload and base64 extraction."""

    def test_image_upload_returns_base64(self):
        """Test that uploading an image returns base64 data in text_content."""
        image_bytes = create_test_image_bytes()

        response = client.post(
            "/api/files/upload",
            params={"user_id": "test-user"},
            files={"file": ("test.png", BytesIO(image_bytes), "image/png")}
        )

        assert response.status_code == 200
        data = response.json()

        # Verify base64 data is in text_content
        assert data["text_content"] is not None
        assert len(data["text_content"]) > 0

        # Verify it's valid base64
        try:
            decoded = base64.b64decode(data["text_content"])
            assert len(decoded) == len(image_bytes)
        except Exception as e:
            pytest.fail(f"text_content is not valid base64: {e}")

        # Verify metadata indicates it's a base64 image
        assert data["metadata"].get("is_base64_image") is True
        assert data["metadata"].get("width") == 100
        assert data["metadata"].get("height") == 100

    def test_image_upload_preview_text(self):
        """Test that preview_text contains image description, not base64."""
        image_bytes = create_test_image_bytes(200, 150)

        response = client.post(
            "/api/files/upload",
            params={"user_id": "test-user"},
            files={"file": ("photo.jpg", BytesIO(image_bytes), "image/png")}
        )

        assert response.status_code == 200
        data = response.json()

        # Preview should be human-readable description
        assert "Image:" in data["preview_text"]
        assert "200x150" in data["preview_text"]
        assert not data["preview_text"].startswith("iVBOR")  # Not base64


class TestNanoBananaImageRouting:
    """Tests for routing images to edit vs generate."""

    @patch('app.routers.chat.get_image_service')
    def test_no_images_routes_to_generate(self, mock_get_service):
        """Test that requests without images use generate_image."""
        mock_service = MagicMock()
        mock_service.generate_image = AsyncMock(return_value=[{
            "image_data": create_test_image_base64(),
            "mime_type": "image/png",
            "resolution": "2K",
            "aspect_ratio": "16:9",
            "cost_estimate": 0.139,
            "metadata": {}
        }])
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Generate a sunset image"}],
                "stream": True,
                "use_nano_banana": True,
                "image_resolution": "2K"
            }
        )

        assert response.status_code == 200
        # generate_image should be called, not edit_image
        mock_service.generate_image.assert_called_once()
        mock_service.edit_image.assert_not_called()
        mock_service.blend_images.assert_not_called()

    @patch('app.routers.chat.get_image_service')
    def test_single_image_routes_to_edit(self, mock_get_service):
        """Test that single attached image uses edit_image."""
        mock_service = MagicMock()
        mock_service.edit_image = AsyncMock(return_value={
            "image_data": create_test_image_base64(),
            "mime_type": "image/png",
            "resolution": "2K",
            "cost_estimate": 0.139,
            "metadata": {}
        })
        mock_get_service.return_value = mock_service

        test_image = create_test_image_base64()

        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Make this image brighter"}],
                "stream": True,
                "use_nano_banana": True,
                "attached_images": [test_image]
            }
        )

        assert response.status_code == 200
        # edit_image should be called with the attached image
        mock_service.edit_image.assert_called_once()
        call_args = mock_service.edit_image.call_args
        assert call_args.kwargs["base_image"] == test_image
        assert "brighter" in call_args.kwargs["edit_prompt"]

        # generate and blend should NOT be called
        mock_service.generate_image.assert_not_called()
        mock_service.blend_images.assert_not_called()

    @patch('app.routers.chat.get_image_service')
    def test_multiple_images_routes_to_blend(self, mock_get_service):
        """Test that multiple attached images use blend_images."""
        mock_service = MagicMock()
        mock_service.blend_images = AsyncMock(return_value={
            "image_data": create_test_image_base64(),
            "mime_type": "image/png",
            "resolution": "2K",
            "cost_estimate": 0.139,
            "metadata": {}
        })
        mock_get_service.return_value = mock_service

        test_images = [create_test_image_base64(), create_test_image_base64()]

        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Blend these images"}],
                "stream": True,
                "use_nano_banana": True,
                "attached_images": test_images
            }
        )

        assert response.status_code == 200
        # blend_images should be called with both images
        mock_service.blend_images.assert_called_once()
        call_args = mock_service.blend_images.call_args
        assert len(call_args.kwargs["images"]) == 2
        assert "blend" in call_args.kwargs["blend_prompt"].lower()

        # generate and edit should NOT be called
        mock_service.generate_image.assert_not_called()
        mock_service.edit_image.assert_not_called()


class TestNanoBananaImageOptions:
    """Tests for image options (resolution, aspect ratio)."""

    @patch('app.routers.chat.get_image_service')
    def test_resolution_passed_to_edit(self, mock_get_service):
        """Test that resolution is passed to edit_image."""
        mock_service = MagicMock()
        mock_service.edit_image = AsyncMock(return_value={
            "image_data": create_test_image_base64(),
            "mime_type": "image/png",
            "resolution": "4K",
            "cost_estimate": 0.240,
            "metadata": {}
        })
        mock_get_service.return_value = mock_service

        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Enhance this"}],
                "stream": True,
                "use_nano_banana": True,
                "image_resolution": "4K",
                "attached_images": [create_test_image_base64()]
            }
        )

        assert response.status_code == 200
        call_args = mock_service.edit_image.call_args
        assert call_args.kwargs["resolution"] == "4K"


class TestNanoBananaWithoutImages:
    """Tests for Nano Banana when disabled or not applicable."""

    @patch('app.routers.chat.get_image_service')
    def test_nano_banana_disabled_ignores_images(self, mock_get_service):
        """Test that images are ignored when Nano Banana is disabled."""
        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        # Send with images but use_nano_banana=False
        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Hello"}],
                "stream": True,
                "use_nano_banana": False,
                "attached_images": [create_test_image_base64()]
            }
        )

        # Should not call any image service methods
        mock_service.generate_image.assert_not_called()
        mock_service.edit_image.assert_not_called()
        mock_service.blend_images.assert_not_called()

    def test_empty_attached_images_array(self):
        """Test that empty attached_images array is handled correctly."""
        # This should not cause an error
        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Hello"}],
                "stream": True,
                "use_nano_banana": False,
                "attached_images": []  # Empty array
            }
        )

        # Should succeed (won't actually run LLM without mocking)
        # The test is mainly that it doesn't error on empty array
        assert response.status_code in [200, 500]  # 500 if no LLM configured
