# IMG-005: Testing, Documentation & Deployment

**Status**: Not Started  
**Priority**: High  
**Estimated Effort**: 2-3 hours  
**Dependencies**: IMG-001, IMG-002, IMG-003, IMG-004

## Objective

Comprehensive testing of the image generation system, documentation updates, and production deployment preparation. Ensure all components work together seamlessly and the system is production-ready.

---

## Phase 1: Comprehensive Testing

### 1.1 End-to-End Test Suite

Create `tests/integration/test_image_e2e.py`:

```python
"""
End-to-end tests for complete image generation workflow
"""

import pytest
import asyncio
import base64
from io import BytesIO
from PIL import Image as PILImage
from fastapi.testclient import TestClient

from app.main import app
from app.services.image_service import get_image_service
from app.mcp.tools.image_tools import get_image_tools

client = TestClient(app)


class TestImageGenerationE2E:
    """Complete workflow tests"""
    
    def test_full_generation_workflow(self):
        """Test: User request → Tool call → Image generated → Displayed"""
        
        # 1. User sends chat message
        response = client.post(
            "/api/chat",
            json={
                "message": "Create an image of a mountain landscape",
                "user_id": "test-user",
                "enable_memory": False
            },
            stream=True
        )
        
        assert response.status_code == 200
        
        # 2. Parse SSE response for images
        images_received = False
        for line in response.iter_lines():
            if b'"type":"images"' in line:
                images_received = True
                break
        
        assert images_received, "No images in chat response"
    
    def test_full_editing_workflow(self):
        """Test: Upload → Edit → Return edited image"""
        
        # 1. Create test image
        img = PILImage.new('RGB', (512, 512), color='blue')
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_bytes = buffer.getvalue()
        
        # 2. Upload image
        upload_response = client.post(
            "/api/images/upload",
            files={"file": ("test.png", img_bytes, "image/png")}
        )
        
        assert upload_response.status_code == 200
        image_data = upload_response.json()["image_data"]
        
        # 3. Edit image
        edit_response = client.post(
            "/api/images/edit",
            json={
                "base_image": image_data,
                "edit_prompt": "Change to red color",
                "resolution": "1080p"
            }
        )
        
        assert edit_response.status_code == 200
        edited = edit_response.json()
        assert "image_data" in edited
    
    def test_full_blending_workflow(self):
        """Test: Upload multiple → Blend → Return blended image"""
        
        # 1. Create two test images
        img1 = PILImage.new('RGB', (256, 256), color='red')
        img2 = PILImage.new('RGB', (256, 256), color='blue')
        
        buffer1 = BytesIO()
        buffer2 = BytesIO()
        img1.save(buffer1, format='PNG')
        img2.save(buffer2, format='PNG')
        
        img1_b64 = base64.b64encode(buffer1.getvalue()).decode()
        img2_b64 = base64.b64encode(buffer2.getvalue()).decode()
        
        # 2. Blend images
        blend_response = client.post(
            "/api/images/blend",
            json={
                "images": [img1_b64, img2_b64],
                "blend_prompt": "Create a gradient between the two colors",
                "resolution": "1080p"
            }
        )
        
        assert blend_response.status_code == 200
        blended = blend_response.json()
        assert "image_data" in blended


class TestImageServiceIntegration:
    """Test ImageService with real API calls (requires API key)"""
    
    @pytest.mark.skip(reason="Requires Google AI Studio API key")
    async def test_real_generation(self):
        """Test actual image generation with Google AI Studio"""
        service = get_image_service()
        
        result = await service.generate_image(
            prompt="A simple geometric pattern",
            resolution="1080p",
            num_images=1
        )
        
        assert len(result) == 1
        assert result[0]["cost_estimate"] == 0.139
        
        # Verify image is valid
        img_data = base64.b64decode(result[0]["image_data"])
        img = PILImage.open(BytesIO(img_data))
        assert img.width > 0
        assert img.height > 0


class TestMCPToolIntegration:
    """Test MCP tool integration"""
    
    @pytest.mark.asyncio
    async def test_coordinator_tool_call(self):
        """Test Coordinator calling image generation tool"""
        from app.mcp.image_mcp_server import get_image_server
        
        server = get_image_server()
        
        # Simulate tool call
        result = await server.call_tool(
            "generate_image",
            {
                "prompt": "Test pattern",
                "resolution": "1080p",
                "num_images": 1
            }
        )
        
        assert result["success"] is True
        assert result["count"] >= 1


class TestErrorHandling:
    """Test error scenarios"""
    
    def test_invalid_prompt(self):
        """Test generation with invalid prompt"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "",  # Empty prompt
                "resolution": "2K"
            }
        )
        
        assert response.status_code == 422  # Validation error
    
    def test_invalid_resolution(self):
        """Test generation with invalid resolution"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Test",
                "resolution": "8K"  # Invalid
            }
        )
        
        assert response.status_code == 422
    
    def test_too_many_reference_images(self):
        """Test generation with >14 reference images"""
        response = client.post(
            "/api/images/generate",
            json={
                "prompt": "Test",
                "reference_images": ["base64data"] * 15  # Too many
            }
        )
        
        assert response.status_code == 422
    
    def test_missing_api_key(self, monkeypatch):
        """Test behavior when API key missing"""
        monkeypatch.setenv("GOOGLE_AI_STUDIO_API_KEY", "")
        
        # Should raise error during initialization
        with pytest.raises(ValueError):
            from app.services.image_service import ImageService
            ImageService()
```

### 1.2 Performance Tests

Create `tests/performance/test_image_performance.py`:

```python
"""
Performance tests for image generation
"""

import pytest
import time
from app.services.image_service import get_image_service


@pytest.mark.asyncio
@pytest.mark.skip(reason="Performance test - run manually")
async def test_generation_speed():
    """Test image generation response time"""
    service = get_image_service()
    
    # Test 1080p generation
    start = time.time()
    result = await service.generate_image(
        prompt="Simple test image",
        resolution="1080p"
    )
    duration = time.time() - start
    
    print(f"1080p generation: {duration:.2f}s")
    assert duration < 30, "Generation too slow"


@pytest.mark.asyncio
@pytest.mark.skip(reason="Performance test - run manually")
async def test_batch_generation():
    """Test multiple image generation"""
    service = get_image_service()
    
    start = time.time()
    result = await service.generate_image(
        prompt="Test images",
        resolution="1080p",
        num_images=4
    )
    duration = time.time() - start
    
    print(f"4x 1080p generation: {duration:.2f}s")
    assert len(result) == 4
```

### 1.3 Security Tests

Create `tests/security/test_image_security.py`:

```python
"""
Security tests for image endpoints
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_file_upload_size_limit():
    """Test file size validation"""
    # 11MB file (exceeds 10MB limit)
    large_file = b"x" * (11 * 1024 * 1024)
    
    response = client.post(
        "/api/images/upload",
        files={"file": ("large.png", large_file, "image/png")}
    )
    
    assert response.status_code == 413


def test_malicious_file_upload():
    """Test upload of non-image file"""
    response = client.post(
        "/api/images/upload",
        files={"file": ("script.js", b"alert('xss')", "application/javascript")}
    )
    
    assert response.status_code == 400


def test_sql_injection_in_prompt():
    """Test SQL injection attempt in prompt"""
    response = client.post(
        "/api/images/generate",
        json={
            "prompt": "'; DROP TABLE images; --",
            "resolution": "1080p"
        }
    )
    
    # Should not cause error, just treat as normal prompt
    # (SQL injection not possible since we don't use SQL in prompts)
    assert response.status_code in [200, 400]


def test_path_traversal_in_filename():
    """Test path traversal attempt"""
    response = client.post(
        "/api/images/upload",
        files={"file": ("../../etc/passwd", b"test", "image/png")}
    )
    
    # Filename sanitization should prevent this
    # At minimum, should not cause server error
    assert response.status_code in [200, 400]
```

---

## Phase 2: Documentation

### 2.1 Update agents.md

Add to `agents.md`:

```markdown
### 11. Nano Banana Pro Image Generation

**Purpose**: AI image generation and editing using Google's Gemini 3 Pro Image model

**Status**: ✅ **FULLY IMPLEMENTED** (2025-11-23)

**When to Use**:
- User asks to create, generate, or make an image
- User wants to edit an existing image
- User needs to blend multiple images
- User requests diagrams, posters, or infographics with text

**Architecture**:
- **Module**: `app/services/image_service.py`
- **Class**: `ImageService`
- **MCP Integration**: `app/mcp/image_mcp_server.py`
- **Tools**: `generate_image`, `edit_image`, `blend_images`
- **API Endpoints**: `/api/images/*`

**Core Methods** (3 tools):

**Image Generation**:
- ✅ `generate_image`: Create images from text prompts
  - Resolutions: 1080p ($0.139), 2K ($0.139), 4K ($0.240)
  - Aspect ratios: 1:1, 16:9, 9:16, 4:3, 3:4
  - Multiple images: 1-4 per request
  - Reference images: Up to 14 for style guidance
  - Search grounding: Real-time data via Google Search
  
**Image Editing**:
- ✅ `edit_image`: Modify existing images with natural language
  - Change colors, lighting, atmosphere
  - Add/remove objects
  - Modify backgrounds
  - Masked editing support

**Image Blending**:
- ✅ `blend_images`: Merge 2-14 images into one
  - Create panoramas
  - Combine design elements
  - Style transfer

**Key Features**:
- Text rendering in images (posters, logos, diagrams)
- Multiple languages support
- Google Search grounding for real-time data
- Character consistency across images
- Professional camera controls (lighting, focus, depth)

**Pricing**:
- 1080p/2K: $0.139 per image
- 4K: $0.24 per image
- Always inform users of estimated costs for 4K

**Usage Examples**:
```python
# Generate image
result = await image_service.generate_image(
    prompt="A futuristic AI robot in a modern office, photorealistic",
    resolution="2K",
    aspect_ratio="16:9"
)

# Edit image
edited = await image_service.edit_image(
    base_image=base64_image,
    edit_prompt="Change sky to sunset colors",
    resolution="2K"
)

# Blend images
blended = await image_service.blend_images(
    images=[img1_b64, img2_b64],
    blend_prompt="Merge into seamless panorama",
    resolution="2K"
)
```

**Safety Rules**:
- Validate file types (JPG, PNG, GIF, WebP only)
- Enforce 10MB file size limit
- Limit reference images to 14 maximum
- Sanitize user-provided prompts
- Default to 2K resolution (cost-effective)

**Error Handling**:
- All methods raise `ImageGenerationError` on failures
- API endpoints return proper HTTP status codes
- Comprehensive logging for debugging
- Graceful degradation on API failures
```

### 2.2 Create User Guide

Create `docs/image-generation-guide.md`:

```markdown
# Image Generation User Guide

## Overview

Margot can generate, edit, and blend images using Google's Nano Banana Pro (Gemini 3 Pro Image) model. This guide shows you how to use image generation effectively.

## Getting Started

### Generating Images

Simply describe what you want:

```
Create an image of a futuristic robot in a modern office
```

### For Better Results

Be specific about:
- **Subject**: What's in the image
- **Style**: Photorealistic, artistic, cartoon, etc.
- **Colors**: Dominant colors or palette
- **Composition**: Layout, framing, perspective
- **Text**: Put text in "quotes" and specify position

Example:
```
Create a professional poster with bold text "AI Summit 2025" at the top, 
futuristic design with circuit board patterns, blue and purple gradient 
background, modern sans-serif font, photorealistic style
```

## Image Editing

### Upload an Image

1. Click the 📎 attachment button
2. Select or drag an image file
3. Describe desired changes

Example:
```
Change the sky to sunset colors and add birds flying
```

## Advanced Features

### Multiple Images

Generate variations:
```
Create 4 different logo designs for a tech startup
```

### Reference Images

Upload reference images for style guidance:
```
Create a product photo similar to this style [upload reference]
```

### Search Grounding

For real-time data:
```
Create an infographic about current weather in San Francisco
```

### High Resolution

For professional use:
```
Create a 4K landscape photo of mountains at sunrise
```
(Note: 4K costs $0.24 vs $0.14 for 2K)

## Image Blending

Combine multiple images:
```
Blend these two images into a seamless panorama
```

## Tips for Best Results

1. **Be Specific**: More detail = better results
2. **Text in Quotes**: "Welcome" ensures exact text
3. **Specify Position**: "Text at top-left corner"
4. **Choose Right Resolution**:
   - 1080p: Social media, drafts
   - 2K: Standard use (recommended)
   - 4K: Professional prints
5. **Use Search Grounding**: For factual infographics
6. **Reference Images**: Show don't tell for style

## Limitations

- Maximum 14 reference images
- 10MB file size limit per upload
- Text rendering works best in Latin scripts
- Complex scenes may need iteration

## Pricing

- 1080p/2K: $0.139 per image
- 4K: $0.240 per image

Margot will inform you of estimated costs before generating 4K images.

## Troubleshooting

**Image not generating?**
- Check prompt is clear and specific
- Verify image uploads are <10MB
- Try simpler prompts first

**Text looks wrong?**
- Put text in "quotes"
- Specify font style
- Try shorter text phrases

**Colors not right?**
- Be specific: "sky blue" vs "blue"
- Reference hex codes if needed
- Use reference images

## Examples

### Logo Design
```
Create a modern minimalist logo for "TechCorp" startup, 
geometric shapes, blue and green colors, professional, 
simple, memorable, suitable for app icon
```

### Infographic
```
Create an educational infographic about solar system planets, 
show relative sizes, orbital distances, include fun facts, 
colorful, suitable for middle school students
```

### Product Photo
```
Create a professional product photo of wireless earbuds on 
white background, studio lighting, soft shadows, commercial 
photography style, 4K resolution
```

### Poster
```
Create a concert poster with text "Jazz Night 2025" in bold 
vintage typography, art deco style, gold and black colors, 
elegant, centered layout, 9:16 aspect ratio
```
```

### 2.3 API Documentation

Create `docs/api/images.md`:

```markdown
# Image Generation API

## Endpoints

### POST /api/images/generate

Generate image(s) from text prompt.

**Request Body**:
```json
{
  "prompt": "A mountain landscape at sunset",
  "resolution": "2K",
  "aspect_ratio": "16:9",
  "num_images": 1,
  "reference_images": ["base64..."],
  "enable_search_grounding": false
}
```

**Response**:
```json
[
  {
    "image_data": "base64_encoded_png...",
    "mime_type": "image/png",
    "resolution": "2K",
    "aspect_ratio": "16:9",
    "cost_estimate": 0.139,
    "metadata": {
      "prompt": "A mountain landscape at sunset",
      "model": "gemini-3-pro-image",
      "search_grounding": false,
      "reference_images_count": 0
    }
  }
]
```

### POST /api/images/edit

Edit existing image.

**Request Body**:
```json
{
  "base_image": "base64_encoded_image...",
  "edit_prompt": "Change sky to sunset colors",
  "resolution": "2K",
  "mask": "base64_encoded_mask..."
}
```

### POST /api/images/blend

Blend multiple images.

**Request Body**:
```json
{
  "images": ["base64_img1...", "base64_img2..."],
  "blend_prompt": "Merge into panorama",
  "resolution": "2K"
}
```

### GET /api/images/capabilities

Get model capabilities and pricing.

**Response**:
```json
{
  "model": "gemini-3-pro-image",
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
```

### POST /api/images/upload

Upload image file for editing.

**Request**: multipart/form-data with file

**Response**:
```json
{
  "success": true,
  "image_data": "base64...",
  "mime_type": "image/png",
  "size": 245678,
  "filename": "image.png"
}
```

## Error Codes

- `400`: Invalid request (bad prompt, resolution, etc.)
- `413`: File too large (>10MB)
- `422`: Validation error
- `500`: Server error (API failure)

## Rate Limits

Google AI Studio enforces rate limits. Monitor usage to avoid throttling.

## Best Practices

1. Use 2K by default (cost-effective)
2. Batch multiple images when possible
3. Compress reference images before upload
4. Cache generated images for reuse
5. Handle errors gracefully with retries
```

---

## Phase 3: Deployment Preparation

### 3.1 Environment Configuration Checklist

Create `deployment/image-generation-checklist.md`:

```markdown
# Image Generation Deployment Checklist

## Pre-Deployment

- [ ] Google AI Studio API key obtained
- [ ] API key added to production `.env`
- [ ] `google-generativeai` package installed
- [ ] All environment variables configured
- [ ] Database migrations run (if any)
- [ ] All tests passing (100+ tests)

## Configuration

- [ ] `GOOGLE_AI_STUDIO_API_KEY` set
- [ ] `IMAGE_MODEL=gemini-3-pro-image`
- [ ] `IMAGE_DEFAULT_RESOLUTION=2K`
- [ ] `IMAGE_ENABLE_SEARCH_GROUNDING=true`
- [ ] File upload limits configured (10MB)
- [ ] CORS settings updated (if needed)

## Testing

- [ ] Unit tests pass (40+ tests)
- [ ] Integration tests pass (15+ tests)
- [ ] End-to-end tests pass (5+ scenarios)
- [ ] Performance tests acceptable (<30s generation)
- [ ] Security tests pass (file validation, size limits)
- [ ] Manual smoke tests completed

## Monitoring

- [ ] Logging configured for image service
- [ ] Cost tracking enabled
- [ ] Error alerting set up
- [ ] API usage monitoring
- [ ] Performance metrics tracked

## Documentation

- [ ] User guide published
- [ ] API documentation updated
- [ ] agents.md updated
- [ ] README updated with image features
- [ ] Changelog entry added

## Rollback Plan

- [ ] Backup of current deployment
- [ ] Rollback script tested
- [ ] Database rollback plan (if needed)
- [ ] Monitoring for post-deployment issues

## Post-Deployment

- [ ] Verify image generation works
- [ ] Test all resolutions (1080p, 2K, 4K)
- [ ] Check cost tracking
- [ ] Monitor error rates
- [ ] Collect user feedback
- [ ] Update documentation as needed
```

### 3.2 Monitoring Setup

Create `app/utils/image_monitoring.py`:

```python
"""
Monitoring utilities for image generation
"""

import logging
from typing import Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ImageGenerationMetrics:
    """Track image generation metrics"""
    
    def __init__(self):
        self.total_generations = 0
        self.total_edits = 0
        self.total_blends = 0
        self.total_cost = 0.0
        self.error_count = 0
        self.generation_times = []
    
    def record_generation(self, count: int, cost: float, duration: float):
        """Record successful generation"""
        self.total_generations += count
        self.total_cost += cost
        self.generation_times.append(duration)
        logger.info(f"Generated {count} image(s) in {duration:.2f}s (${cost:.3f})")
    
    def record_edit(self, cost: float, duration: float):
        """Record successful edit"""
        self.total_edits += 1
        self.total_cost += cost
        logger.info(f"Edited image in {duration:.2f}s (${cost:.3f})")
    
    def record_blend(self, count: int, cost: float, duration: float):
        """Record successful blend"""
        self.total_blends += 1
        self.total_cost += cost
        logger.info(f"Blended {count} images in {duration:.2f}s (${cost:.3f})")
    
    def record_error(self, error: str):
        """Record error"""
        self.error_count += 1
        logger.error(f"Image generation error: {error}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics"""
        avg_time = sum(self.generation_times) / len(self.generation_times) if self.generation_times else 0
        
        return {
            "total_operations": self.total_generations + self.total_edits + self.total_blends,
            "total_generations": self.total_generations,
            "total_edits": self.total_edits,
            "total_blends": self.total_blends,
            "total_cost": round(self.total_cost, 2),
            "error_count": self.error_count,
            "avg_generation_time": round(avg_time, 2),
            "success_rate": round((1 - (self.error_count / max(1, self.total_generations + self.total_edits + self.total_blends))) * 100, 2)
        }


# Global metrics instance
_metrics = ImageGenerationMetrics()


def get_metrics() -> ImageGenerationMetrics:
    """Get global metrics instance"""
    return _metrics
```

Add monitoring endpoint in `app/routers/admin.py`:

```python
@router.get("/image-stats")
async def get_image_stats():
    """Get image generation statistics"""
    from app.utils.image_monitoring import get_metrics
    
    return get_metrics().get_stats()
```

---

## Success Criteria

- ✅ All unit tests pass (40+ tests)
- ✅ All integration tests pass (15+ tests)
- ✅ End-to-end tests successful (5+ scenarios)
- ✅ Security tests pass (file validation, limits)
- ✅ Performance acceptable (<30s for generation)
- ✅ Documentation complete and accurate
- ✅ agents.md updated with image features
- ✅ Deployment checklist verified
- ✅ Monitoring configured and working
- ✅ Manual smoke tests successful

## Files Created/Modified

**New Files**:
- `tests/integration/test_image_e2e.py` (150+ lines)
- `tests/performance/test_image_performance.py` (50+ lines)
- `tests/security/test_image_security.py` (80+ lines)
- `docs/image-generation-guide.md` (200+ lines)
- `docs/api/images.md` (150+ lines)
- `deployment/image-generation-checklist.md` (80+ lines)
- `app/utils/image_monitoring.py` (80+ lines)

**Modified Files**:
- `agents.md` (add image generation section)
- `README.md` (mention image capabilities)
- `app/routers/admin.py` (add image stats endpoint)
- `CHANGELOG.md` (add image generation feature)

## Rollback Plan

If critical issues found:

```bash
# 1. Disable image endpoints
# Comment out in app/main.py:
# app.include_router(images.router)

# 2. Remove from coordinator prompt
git checkout HEAD~5 -- prompts/coordinator.txt

# 3. Restart server
# Backend will work without image generation

# Full rollback:
git revert <commit-range>
```

## Estimated Effort

**2-3 hours** for comprehensive testing and documentation

## Production Checklist

Before marking as complete:

1. [ ] All 5 tickets (IMG-001 through IMG-005) completed
2. [ ] 100+ tests passing
3. [ ] Documentation published
4. [ ] Deployment checklist verified
5. [ ] Monitoring active
6. [ ] Manual testing by 2+ users
7. [ ] Performance benchmarks met
8. [ ] Security audit complete
9. [ ] Cost tracking validated
10. [ ] Rollback plan tested

## Next Steps

After all tickets complete:
1. Deploy to production
2. Monitor metrics for 24 hours
3. Collect user feedback
4. Iterate based on feedback
5. Consider additional features:
   - Image history/gallery
   - Saved prompts/templates
   - Batch processing UI
   - Style presets
   - Animation support (future Nano Banana updates)
