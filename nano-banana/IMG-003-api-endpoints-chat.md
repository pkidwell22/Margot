# IMG-003: API Endpoints & Chat Integration

**Status**: Not Started  
**Priority**: High  
**Estimated Effort**: 1-2 hours  
**Dependencies**: IMG-001, IMG-002

## Objective

Create REST API endpoints for direct image generation and integrate image display into the chat interface, allowing users to generate and view images through the Margot chat UI.

## Architecture

```
Frontend Chat UI
      ↓
Chat Request: "Create an image of X"
      ↓
POST /api/chat (existing)
      ↓
Coordinator calls generate_image tool
      ↓
ImageService generates image
      ↓
Return base64 image in response
      ↓
Frontend displays image inline
```

---

## Phase 1: API Endpoints

### 1.1 Create Image Router

Create `app/routers/images.py`:

```python
"""
API endpoints for image generation
"""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from typing import Optional, List
import base64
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


@router.get("/download/{image_id}")
async def download_image(image_id: str):
    """
    Download a generated image as PNG file.
    
    This endpoint would typically retrieve from a database or cache.
    For now, it's a placeholder for future implementation.
    """
    # TODO: Implement image storage and retrieval
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Image download not yet implemented"
    )
```

### 1.2 Register Router in Main App

Update `app/main.py`:

```python
# Add import
from app.routers import images

# Register router
app.include_router(images.router)
```

---

## Phase 2: Chat Response Format

### 2.1 Update Chat Response Schema

Update `app/models/chat.py` to handle image responses:

```python
from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class ChatMessage(BaseModel):
    # ... existing fields ...
    
    # Add image fields
    images: Optional[List[Dict[str, Any]]] = None  # Generated images
    
    class Config:
        schema_extra = {
            "example": {
                "role": "assistant",
                "content": "I've generated the image you requested.",
                "images": [
                    {
                        "image_data": "base64_encoded_string...",
                        "mime_type": "image/png",
                        "resolution": "2K",
                        "cost_estimate": 0.139
                    }
                ]
            }
        }
```

### 2.2 Update Chat Endpoint

Update `app/routers/chat.py` to handle image tool results:

```python
# In the ReAct loop, after tool execution:

if tool_name in ["generate_image", "edit_image", "blend_images"]:
    # Extract images from tool result
    tool_result_json = json.loads(tool_result)
    
    if tool_result_json.get("success"):
        # Attach images to response
        images_data = []
        
        if "images" in tool_result_json:
            # Multiple images (generate_image)
            images_data = tool_result_json["images"]
        elif "image" in tool_result_json:
            # Single image (edit_image, blend_images)
            images_data = [tool_result_json["image"]]
        
        # Store for final response
        generated_images = images_data
```

Then in the final response:

```python
# When streaming final response:
if generated_images:
    # Send images as separate event
    yield f"data: {json.dumps({'type': 'images', 'images': generated_images})}\n\n"
```

---

## Phase 3: Frontend Integration

### 3.1 Update Chat Hook

Update `margot-ui/src/hooks/useChat.ts` to handle image responses:

```typescript
// Add to ChatMessage type
export interface ChatMessage {
  // ... existing fields ...
  images?: Array<{
    image_data: string;
    mime_type: string;
    resolution: string;
    cost_estimate: number;
  }>;
}

// In SSE event handler:
if (parsed.type === 'images') {
  // Add images to current message
  setMessages(prev => {
    const updated = [...prev];
    const lastMsg = updated[updated.length - 1];
    if (lastMsg && lastMsg.role === 'assistant') {
      lastMsg.images = parsed.images;
    }
    return updated;
  });
}
```

### 3.2 Create Image Display Component

Create `margot-ui/src/components/ImageDisplay.tsx`:

```tsx
import React from 'react';

interface ImageData {
  image_data: string;
  mime_type: string;
  resolution: string;
  cost_estimate: number;
}

interface ImageDisplayProps {
  images: ImageData[];
}

export const ImageDisplay: React.FC<ImageDisplayProps> = ({ images }) => {
  if (!images || images.length === 0) return null;

  return (
    <div className="image-gallery">
      {images.map((img, idx) => (
        <div key={idx} className="image-container">
          <img
            src={`data:${img.mime_type};base64,${img.image_data}`}
            alt={`Generated image ${idx + 1}`}
            className="generated-image"
          />
          <div className="image-metadata">
            <span>{img.resolution}</span>
            <span>${img.cost_estimate.toFixed(3)}</span>
          </div>
        </div>
      ))}
    </div>
  );
};
```

### 3.3 Update ChatMessage Component

Update `margot-ui/src/components/ChatMessage.tsx`:

```tsx
import { ImageDisplay } from './ImageDisplay';

export const ChatMessage: React.FC<ChatMessageProps> = ({ message }) => {
  return (
    <div className={`message ${message.role}`}>
      {/* Existing content rendering */}
      <div className="message-content">
        {message.content}
      </div>
      
      {/* Add image display */}
      {message.images && (
        <ImageDisplay images={message.images} />
      )}
    </div>
  );
};
```

### 3.4 Add Styles

Add to `margot-ui/src/index.css`:

```css
/* Image Gallery */
.image-gallery {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: var(--space-md);
  margin-top: var(--space-md);
}

.image-container {
  position: relative;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.generated-image {
  width: 100%;
  height: auto;
  display: block;
}

.image-metadata {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(0, 0, 0, 0.7);
  padding: var(--space-sm);
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.8);
}

.image-container:hover .image-metadata {
  background: rgba(0, 0, 0, 0.85);
}

/* Download button */
.image-container:hover::after {
  content: '↓';
  position: absolute;
  top: var(--space-sm);
  right: var(--space-sm);
  background: rgba(0, 0, 0, 0.7);
  color: white;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  font-size: 20px;
}
```

---

## Phase 4: Testing

### 4.1 API Tests

Create `tests/test_image_api.py`:

```python
"""
Tests for Image API endpoints
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_generate_image_endpoint():
    """Test /api/images/generate endpoint"""
    response = client.post(
        "/api/images/generate",
        json={
            "prompt": "A simple test image",
            "resolution": "1080p",
            "num_images": 1
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert "image_data" in data[0]


def test_get_capabilities():
    """Test /api/images/capabilities endpoint"""
    response = client.get("/api/images/capabilities")
    
    assert response.status_code == 200
    data = response.json()
    assert data["model"] == "gemini-3-pro-image"
    assert "capabilities" in data


def test_invalid_resolution():
    """Test invalid resolution handling"""
    response = client.post(
        "/api/images/generate",
        json={
            "prompt": "Test",
            "resolution": "8K"  # Invalid
        }
    )
    
    assert response.status_code == 422  # Validation error
```

### 4.2 Integration Test

Create `scripts/test_full_image_flow.py`:

```python
"""
End-to-end test for image generation flow
"""

import asyncio
import aiohttp
import json


async def test_chat_with_images():
    """Test image generation through chat interface"""
    
    async with aiohttp.ClientSession() as session:
        # Send chat request with image generation
        async with session.post(
            "http://localhost:8000/api/chat",
            json={
                "message": "Create an image of a futuristic robot",
                "user_id": "test-user",
                "enable_memory": False
            }
        ) as response:
            
            images_received = False
            
            async for line in response.content:
                if line:
                    try:
                        data = json.loads(line.decode().replace("data: ", ""))
                        
                        if data.get("type") == "images":
                            print(f"✅ Received {len(data['images'])} image(s)")
                            images_received = True
                        
                        elif data.get("type") == "content":
                            print(f"Content: {data['content'][:50]}...")
                    
                    except:
                        pass
            
            assert images_received, "No images received in response"


if __name__ == "__main__":
    asyncio.run(test_chat_with_images())
```

---

## Success Criteria

- ✅ `/api/images/generate` endpoint working
- ✅ `/api/images/edit` endpoint working
- ✅ `/api/images/blend` endpoint working
- ✅ `/api/images/capabilities` endpoint working
- ✅ Chat endpoint returns images in response
- ✅ Frontend displays generated images inline
- ✅ Image metadata visible (resolution, cost)
- ✅ All API tests pass
- ✅ End-to-end integration test successful

## Files Created/Modified

**New Files**:
- `app/routers/images.py` (150+ lines)
- `margot-ui/src/components/ImageDisplay.tsx` (50+ lines)
- `tests/test_image_api.py` (50+ lines)
- `scripts/test_full_image_flow.py` (50+ lines)

**Modified Files**:
- `app/main.py` (register images router)
- `app/models/chat.py` (add images field)
- `app/routers/chat.py` (handle image tool results)
- `margot-ui/src/hooks/useChat.ts` (handle image events)
- `margot-ui/src/components/ChatMessage.tsx` (display images)
- `margot-ui/src/index.css` (image styles)

## Rollback Plan

```bash
# Backend
rm app/routers/images.py
rm tests/test_image_api.py
rm scripts/test_full_image_flow.py
git checkout HEAD -- app/main.py app/models/chat.py app/routers/chat.py

# Frontend
rm margot-ui/src/components/ImageDisplay.tsx
git checkout HEAD -- margot-ui/src/hooks/useChat.ts
git checkout HEAD -- margot-ui/src/components/ChatMessage.tsx
git checkout HEAD -- margot-ui/src/index.css
```

## Estimated Effort

**1-2 hours** for implementation and testing

## Next Steps

After completing this ticket, proceed to **IMG-004** (Image Upload & File Handling) to enable users to upload images for editing and reference.
