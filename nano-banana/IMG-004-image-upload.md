# IMG-004: Image Upload & File Handling

**Status**: Not Started  
**Priority**: Medium  
**Estimated Effort**: 2 hours  
**Dependencies**: IMG-001, IMG-002, IMG-003

## Objective

Enable users to upload images for editing, blending, and as reference images. Implement secure file handling, image processing, and base64 conversion for seamless integration with Nano Banana Pro.

## Architecture

```
User uploads image file
      ↓
Frontend: Read file as base64
      ↓
Include in chat message
      ↓
Backend: Validate and process
      ↓
Pass to ImageService
      ↓
Nano Banana Pro processes
      ↓
Return edited/blended image
```

---

## Phase 1: Backend File Handling

### 1.1 Create Upload Endpoint

Add to `app/routers/images.py`:

```python
from fastapi import UploadFile, File
from PIL import Image as PILImage
from io import BytesIO
import base64


@router.post("/upload")
async def upload_image(file: UploadFile = File(...)):
    """
    Upload an image file and convert to base64.
    
    Accepts: JPG, PNG, GIF, WebP
    Max size: 10MB
    
    Returns base64-encoded image data.
    """
    try:
        # Validate file type
        allowed_types = ["image/jpeg", "image/png", "image/gif", "image/webp"]
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type. Allowed: {', '.join(allowed_types)}"
            )
        
        # Read file
        contents = await file.read()
        
        # Validate size (10MB limit)
        max_size = 10 * 1024 * 1024  # 10MB
        if len(contents) > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File too large. Maximum size: 10MB"
            )
        
        # Validate image format
        try:
            img = PILImage.open(BytesIO(contents))
            img.verify()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid image file"
            )
        
        # Convert to base64
        img_base64 = base64.b64encode(contents).decode('utf-8')
        
        return {
            "success": True,
            "image_data": img_base64,
            "mime_type": file.content_type,
            "size": len(contents),
            "filename": file.filename
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Image upload failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Image upload failed"
        )


@router.post("/convert-url")
async def convert_image_url(url: str):
    """
    Download image from URL and convert to base64.
    
    Useful for converting web images to editable format.
    """
    try:
        import aiohttp
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as response:
                if response.status != 200:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Failed to download image from URL"
                    )
                
                # Read image data
                image_data = await response.read()
                
                # Validate size
                if len(image_data) > 10 * 1024 * 1024:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Image too large. Maximum size: 10MB"
                    )
                
                # Validate image
                try:
                    img = PILImage.open(BytesIO(image_data))
                    img.verify()
                except Exception:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid image at URL"
                    )
                
                # Convert to base64
                img_base64 = base64.b64encode(image_data).decode('utf-8')
                
                return {
                    "success": True,
                    "image_data": img_base64,
                    "mime_type": response.headers.get('content-type', 'image/png'),
                    "size": len(image_data),
                    "url": url
                }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"URL conversion failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to convert image from URL"
        )
```

### 1.2 Image Processing Utilities

Create `app/utils/image_processing.py`:

```python
"""
Image processing utilities
"""

from PIL import Image as PILImage
from io import BytesIO
import base64
from typing import Tuple, Optional


def resize_image(
    image_data: bytes,
    max_width: int = 2048,
    max_height: int = 2048,
    maintain_aspect: bool = True
) -> bytes:
    """
    Resize image to fit within max dimensions.
    
    Args:
        image_data: Original image bytes
        max_width: Maximum width
        max_height: Maximum height
        maintain_aspect: Keep aspect ratio
    
    Returns:
        Resized image bytes
    """
    img = PILImage.open(BytesIO(image_data))
    
    if maintain_aspect:
        img.thumbnail((max_width, max_height), PILImage.Resampling.LANCZOS)
    else:
        img = img.resize((max_width, max_height), PILImage.Resampling.LANCZOS)
    
    # Save to bytes
    buffer = BytesIO()
    img.save(buffer, format=img.format or 'PNG')
    return buffer.getvalue()


def get_image_info(image_data: bytes) -> dict:
    """
    Extract image metadata.
    
    Returns:
        Dict with width, height, format, mode, size
    """
    img = PILImage.open(BytesIO(image_data))
    
    return {
        "width": img.width,
        "height": img.height,
        "format": img.format,
        "mode": img.mode,
        "size_bytes": len(image_data)
    }


def validate_image(image_data: bytes) -> Tuple[bool, Optional[str]]:
    """
    Validate image data.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    try:
        img = PILImage.open(BytesIO(image_data))
        img.verify()
        
        # Check dimensions
        if img.width > 4096 or img.height > 4096:
            return False, "Image dimensions exceed 4096x4096"
        
        # Check file size
        if len(image_data) > 10 * 1024 * 1024:
            return False, "Image size exceeds 10MB"
        
        return True, None
    
    except Exception as e:
        return False, f"Invalid image: {str(e)}"


def convert_to_png(image_data: bytes) -> bytes:
    """
    Convert image to PNG format.
    
    Ensures consistent format for processing.
    """
    img = PILImage.open(BytesIO(image_data))
    
    # Convert RGBA to RGB if necessary
    if img.mode == 'RGBA':
        background = PILImage.new('RGB', img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[3])
        img = background
    elif img.mode != 'RGB':
        img = img.convert('RGB')
    
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return buffer.getvalue()
```

---

## Phase 2: Frontend Image Upload

### 2.1 Create Image Upload Component

Create `margot-ui/src/components/ImageUpload.tsx`:

```tsx
import React, { useRef, useState } from 'react';

interface ImageUploadProps {
  onImageSelected: (imageData: string) => void;
  maxSize?: number; // in MB
}

export const ImageUpload: React.FC<ImageUploadProps> = ({
  onImageSelected,
  maxSize = 10
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (file: File) => {
    setError(null);
    setUploading(true);

    try {
      // Validate file type
      if (!file.type.startsWith('image/')) {
        throw new Error('Please select an image file');
      }

      // Validate file size
      const maxSizeBytes = maxSize * 1024 * 1024;
      if (file.size > maxSizeBytes) {
        throw new Error(`Image must be smaller than ${maxSize}MB`);
      }

      // Read file as base64
      const reader = new FileReader();
      reader.onload = (e) => {
        const base64 = e.target?.result as string;
        // Remove data URL prefix (data:image/png;base64,)
        const imageData = base64.split(',')[1];
        onImageSelected(imageData);
      };
      reader.onerror = () => {
        throw new Error('Failed to read image file');
      };
      reader.readAsDataURL(file);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const file = e.dataTransfer.files[0];
    if (file) {
      handleFile(file);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      handleFile(file);
    }
  };

  return (
    <div className="image-upload-container">
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        onChange={handleFileSelect}
        style={{ display: 'none' }}
      />
      
      <div
        className={`image-upload-dropzone ${isDragging ? 'dragging' : ''}`}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onClick={handleClick}
      >
        {uploading ? (
          <div className="upload-status">
            <div className="spinner" />
            <p>Uploading...</p>
          </div>
        ) : (
          <div className="upload-prompt">
            <span className="upload-icon">📁</span>
            <p>Click or drag image here</p>
            <span className="upload-hint">Max {maxSize}MB</span>
          </div>
        )}
      </div>

      {error && (
        <div className="upload-error">
          {error}
        </div>
      )}
    </div>
  );
};
```

### 2.2 Add Upload Styles

Add to `margot-ui/src/index.css`:

```css
/* Image Upload */
.image-upload-container {
  margin: var(--space-md) 0;
}

.image-upload-dropzone {
  border: 2px dashed rgba(255, 255, 255, 0.3);
  border-radius: var(--radius-md);
  padding: var(--space-xl);
  text-align: center;
  cursor: pointer;
  transition: all 0.2s ease;
  background: rgba(255, 255, 255, 0.02);
}

.image-upload-dropzone:hover {
  border-color: rgba(255, 255, 255, 0.5);
  background: rgba(255, 255, 255, 0.05);
}

.image-upload-dropzone.dragging {
  border-color: #4CAF50;
  background: rgba(76, 175, 80, 0.1);
}

.upload-prompt {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-sm);
}

.upload-icon {
  font-size: 48px;
}

.upload-hint {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.5);
}

.upload-status {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-sm);
}

.upload-error {
  margin-top: var(--space-sm);
  padding: var(--space-sm);
  background: rgba(244, 67, 54, 0.1);
  border: 1px solid rgba(244, 67, 54, 0.3);
  border-radius: var(--radius-sm);
  color: #f44336;
  font-size: 14px;
}

.spinner {
  width: 24px;
  height: 24px;
  border: 3px solid rgba(255, 255, 255, 0.3);
  border-top-color: white;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
```

### 2.3 Integrate with Chat Input

Update `margot-ui/src/components/ChatInput.tsx`:

```tsx
import { ImageUpload } from './ImageUpload';

export const ChatInput: React.FC<ChatInputProps> = ({ onSend, disabled }) => {
  const [attachedImages, setAttachedImages] = useState<string[]>([]);
  const [showImageUpload, setShowImageUpload] = useState(false);

  const handleImageSelected = (imageData: string) => {
    setAttachedImages(prev => [...prev, imageData]);
    setShowImageUpload(false);
  };

  const handleSend = () => {
    if (attachedImages.length > 0) {
      // Include images in message metadata
      onSend(inputValue, { images: attachedImages });
      setAttachedImages([]);
    } else {
      onSend(inputValue);
    }
  };

  return (
    <div className="chat-input-container">
      {/* Image upload toggle button */}
      <button
        className="attach-button"
        onClick={() => setShowImageUpload(!showImageUpload)}
        title="Attach image"
      >
        📎
      </button>

      {/* Show upload component when toggled */}
      {showImageUpload && (
        <ImageUpload onImageSelected={handleImageSelected} />
      )}

      {/* Show attached images preview */}
      {attachedImages.length > 0 && (
        <div className="attached-images-preview">
          {attachedImages.map((img, idx) => (
            <div key={idx} className="attached-image-thumb">
              <img src={`data:image/png;base64,${img}`} alt="Attached" />
              <button
                className="remove-image"
                onClick={() => setAttachedImages(prev => prev.filter((_, i) => i !== idx))}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Rest of chat input... */}
    </div>
  );
};
```

---

## Phase 3: Chat Integration with Images

### 3.1 Update Chat Request to Include Images

Update `margot-ui/src/hooks/useChat.ts`:

```typescript
const sendMessage = async (content: string, metadata?: { images?: string[] }) => {
  // Build request
  const request = {
    message: content,
    user_id: userId,
    conversation_id: conversationId,
    enable_memory: true,
    // Add images if provided
    ...(metadata?.images && { attached_images: metadata.images })
  };

  // Send to backend...
};
```

### 3.2 Backend Processing

Update `app/routers/chat.py`:

```python
class ChatRequest(BaseModel):
    # ... existing fields ...
    attached_images: Optional[List[str]] = None  # Base64 images


async def chat_endpoint(request: ChatRequest):
    # If images attached, include context for Coordinator
    if request.attached_images:
        # Add to conversation history as user uploaded images
        conversation_messages.append({
            "role": "user",
            "content": f"I've uploaded {len(request.attached_images)} image(s) for editing/reference."
        })
        
        # Store images in metadata for tool use
        # Coordinator can access via tool arguments
```

---

## Phase 4: Testing

### 4.1 Upload Tests

Create `tests/test_image_upload.py`:

```python
"""
Tests for image upload functionality
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app
from io import BytesIO
from PIL import Image as PILImage
import base64

client = TestClient(app)


def create_test_image() -> bytes:
    """Create a simple test image"""
    img = PILImage.new('RGB', (100, 100), color='red')
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return buffer.getvalue()


def test_upload_image():
    """Test image upload endpoint"""
    img_bytes = create_test_image()
    
    response = client.post(
        "/api/images/upload",
        files={"file": ("test.png", img_bytes, "image/png")}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "image_data" in data


def test_upload_invalid_type():
    """Test upload with invalid file type"""
    response = client.post(
        "/api/images/upload",
        files={"file": ("test.txt", b"not an image", "text/plain")}
    )
    
    assert response.status_code == 400


def test_upload_too_large():
    """Test upload with oversized file"""
    # Create 11MB image (exceeds 10MB limit)
    large_data = b"x" * (11 * 1024 * 1024)
    
    response = client.post(
        "/api/images/upload",
        files={"file": ("large.png", large_data, "image/png")}
    )
    
    assert response.status_code == 413
```

---

## Success Criteria

- ✅ `/api/images/upload` endpoint working
- ✅ `/api/images/convert-url` endpoint working
- ✅ Frontend image upload component functional
- ✅ Drag-and-drop upload working
- ✅ File validation (type, size) working
- ✅ Base64 conversion correct
- ✅ Images included in chat requests
- ✅ Coordinator can access uploaded images
- ✅ All tests pass

## Files Created/Modified

**New Files**:
- `app/utils/image_processing.py` (150+ lines)
- `margot-ui/src/components/ImageUpload.tsx` (150+ lines)
- `tests/test_image_upload.py` (50+ lines)

**Modified Files**:
- `app/routers/images.py` (add upload endpoints)
- `app/routers/chat.py` (handle attached images)
- `margot-ui/src/components/ChatInput.tsx` (integrate upload)
- `margot-ui/src/hooks/useChat.ts` (send images)
- `margot-ui/src/index.css` (upload styles)

## Rollback Plan

```bash
# Backend
rm app/utils/image_processing.py
rm tests/test_image_upload.py
git checkout HEAD -- app/routers/images.py app/routers/chat.py

# Frontend
rm margot-ui/src/components/ImageUpload.tsx
git checkout HEAD -- margot-ui/src/components/ChatInput.tsx
git checkout HEAD -- margot-ui/src/hooks/useChat.ts
git checkout HEAD -- margot-ui/src/index.css
```

## Estimated Effort

**2 hours** for implementation and testing

## Next Steps

After completing this ticket, proceed to **IMG-005** (Testing, Documentation & Deployment) for final validation and production readiness.
