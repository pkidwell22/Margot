# IMG-002 (REVISED): Direct Nano Banana Chat Integration

**Status**: Not Started  
**Priority**: High  
**Estimated Effort**: 1 hour  
**Dependencies**: IMG-001 (ImageService)

## Objective

Wire up the existing Nano Banana toggle in the chat UI to send requests directly to the ImageService instead of routing through Grok 4.1 Fast. Simplify the architecture by removing MCP tool complexity.

## Current State

✅ **Frontend**: Nano Banana toggle exists but is a dummy button  
✅ **Backend**: ImageService fully implemented (IMG-001)  
❌ **Integration**: Toggle doesn't actually route to Nano Banana

## Architecture Change

**OLD PLAN** (complex):
```
User → Chat UI → Backend → Grok 4.1 → MCP Tools → ImageService → Response
```

**NEW PLAN** (simple):
```
User → Chat UI (toggle ON) → Backend → ImageService → Response
User → Chat UI (toggle OFF) → Backend → Grok 4.1 → Response
```

---

## Phase 1: Update Chat Request Schema

### 1.1 Add `use_nano_banana` Flag

Update `app/models/chat.py`:

```python
class ChatRequest(BaseModel):
    message: str
    user_id: str
    conversation_id: Optional[str] = None
    enable_memory: bool = True
    
    # NEW: Nano Banana toggle
    use_nano_banana: bool = False  # When true, route to ImageService
    
    # Image generation parameters (optional, for advanced users)
    image_resolution: Optional[str] = "2K"
    image_aspect_ratio: Optional[str] = "16:9"
    num_images: int = 1
```

---

## Phase 2: Update Chat Endpoint Router

### 2.1 Add Conditional Routing

Update `app/routers/chat.py`:

```python
from app.services.image_service import get_image_service, ImageGenerationError

@router.post("")
async def chat_endpoint(request: ChatRequest):
    """
    Chat endpoint with conditional routing:
    - use_nano_banana=True → ImageService
    - use_nano_banana=False → Grok 4.1 Fast (existing flow)
    """
    
    try:
        # ROUTE 1: Nano Banana Image Generation
        if request.use_nano_banana:
            return StreamingResponse(
                generate_image_stream(request),
                media_type="text/event-stream"
            )
        
        # ROUTE 2: Standard Grok 4.1 Chat (existing code)
        else:
            return StreamingResponse(
                chat_stream(request),  # Your existing function
                media_type="text/event-stream"
            )
    
    except Exception as e:
        logger.error(f"Chat endpoint error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


async def generate_image_stream(request: ChatRequest):
    """
    Stream image generation response (Nano Banana route)
    """
    try:
        # Send status update
        yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating image with Nano Banana Pro...'})}\n\n"
        
        # Get ImageService
        image_service = get_image_service()
        
        # Generate image(s)
        results = await image_service.generate_image(
            prompt=request.message,
            resolution=request.image_resolution,
            aspect_ratio=request.image_aspect_ratio,
            num_images=request.num_images
        )
        
        # Send images
        yield f"data: {json.dumps({'type': 'images', 'images': results})}\n\n"
        
        # Send completion message
        completion_msg = f"Generated {len(results)} image(s) at {request.image_resolution} resolution."
        if len(results) > 0:
            total_cost = sum(r['cost_estimate'] for r in results)
            completion_msg += f" Estimated cost: ${total_cost:.3f}"
        
        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"
        
        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
    
    except ImageGenerationError as e:
        logger.error(f"Image generation failed: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Image generation failed'})}\n\n"
```

---

## Phase 3: Update Frontend Toggle

### 3.1 Wire Up Existing Toggle

Update `margot-ui/src/hooks/useChat.ts` (or wherever the toggle state lives):

```typescript
// Add state for Nano Banana toggle (if not already present)
const [useNanoBanana, setUseNanoBanana] = useState(false);

// Update sendMessage to include flag
const sendMessage = async (content: string) => {
  const request = {
    message: content,
    user_id: userId,
    conversation_id: conversationId,
    enable_memory: !useNanoBanana, // Disable memory for image gen
    use_nano_banana: useNanoBanana,  // NEW FLAG
    
    // Optional: Advanced image settings
    ...(useNanoBanana && {
      image_resolution: '2K',
      image_aspect_ratio: '16:9',
      num_images: 1
    })
  };

  // Rest of existing code...
};
```

### 3.2 Update Toggle UI Feedback

Update the toggle component to show active state:

```typescript
// In your toggle component
<button
  className={`nano-banana-toggle ${useNanoBanana ? 'active' : ''}`}
  onClick={() => setUseNanoBanana(!useNanoBanana)}
  title={useNanoBanana ? 'Using Nano Banana Pro' : 'Using Grok 4.1 Fast'}
>
  {useNanoBanana ? '🍌 Nano Banana' : '🤖 Grok 4.1'}
</button>
```

Add CSS for active state:

```css
.nano-banana-toggle.active {
  background: linear-gradient(135deg, #FFD700, #FFA500);
  color: #000;
  font-weight: 600;
}
```

---

## Phase 4: Handle Image Display

### 4.1 Reuse Existing ImageDisplay Component

Your frontend should already handle `type: 'images'` events from IMG-001 testing. Just ensure it works:

```typescript
// In SSE handler (useChat.ts)
if (parsed.type === 'images') {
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

---

## Phase 5: Optional Enhancements

### 5.1 Advanced Settings Panel

Create `margot-ui/src/components/ImageSettings.tsx` (optional):

```tsx
interface ImageSettingsProps {
  visible: boolean;
  onSettingsChange: (settings: ImageSettings) => void;
}

export const ImageSettings: React.FC<ImageSettingsProps> = ({ visible, onSettingsChange }) => {
  if (!visible) return null;

  return (
    <div className="image-settings-panel">
      <h3>Nano Banana Settings</h3>
      
      <label>
        Resolution
        <select onChange={(e) => onSettingsChange({ resolution: e.target.value })}>
          <option value="1080p">1080p ($0.139)</option>
          <option value="2K" selected>2K ($0.139)</option>
          <option value="4K">4K ($0.240)</option>
        </select>
      </label>
      
      <label>
        Aspect Ratio
        <select onChange={(e) => onSettingsChange({ aspectRatio: e.target.value })}>
          <option value="16:9" selected>16:9 (Landscape)</option>
          <option value="1:1">1:1 (Square)</option>
          <option value="9:16">9:16 (Portrait)</option>
          <option value="4:3">4:3</option>
          <option value="3:4">3:4</option>
        </select>
      </label>
      
      <label>
        Number of Images
        <input 
          type="number" 
          min="1" 
          max="4" 
          defaultValue="1"
          onChange={(e) => onSettingsChange({ numImages: parseInt(e.target.value) })}
        />
      </label>
    </div>
  );
};
```

---

## Testing

### Test Cases

1. **Toggle Off → Grok Chat**
   - Send: "What's the weather?"
   - Expect: Normal Grok response

2. **Toggle On → Image Generation**
   - Send: "A mountain landscape"
   - Expect: Generated image displayed

3. **Toggle On → Multiple Images**
   - Settings: num_images = 2
   - Send: "Abstract art"
   - Expect: 2 images generated

4. **Toggle On → 4K Image**
   - Settings: resolution = 4K
   - Send: "Professional photo"
   - Expect: 4K image + cost warning

5. **Error Handling**
   - Toggle On, send empty message
   - Expect: Validation error

---

## Success Criteria

- ✅ Toggle changes routing (Grok vs Nano Banana)
- ✅ Nano Banana generates images from chat input
- ✅ Images display correctly in chat
- ✅ Cost estimation shown to user
- ✅ Error messages handled gracefully
- ✅ Toggle state persists during conversation
- ✅ Memory disabled during image generation (optional)
- ✅ Toggle visual feedback clear

---

## Files Modified

**Backend**:
- `app/models/chat.py` (add use_nano_banana field)
- `app/routers/chat.py` (add conditional routing)

**Frontend**:
- `margot-ui/src/hooks/useChat.ts` (wire up toggle)
- `margot-ui/src/components/[ToggleComponent].tsx` (update styling)
- `margot-ui/src/index.css` (active state styles)

**Optional**:
- `margot-ui/src/components/ImageSettings.tsx` (advanced settings)

---

## Rollback Plan

```bash
# Backend
git checkout HEAD -- app/models/chat.py app/routers/chat.py

# Frontend
git checkout HEAD -- margot-ui/src/hooks/useChat.ts
```

---

## Estimated Effort

**1 hour** total:
- Backend routing: 20 min
- Frontend toggle wiring: 20 min
- Testing: 20 min

---

## Benefits of This Approach

✅ **Simpler**: No MCP tools, no Grok coordination  
✅ **Faster**: Direct route to ImageService  
✅ **User Control**: Explicit toggle, no ambiguity  
✅ **Lower Latency**: Skip tool-calling overhead  
✅ **Easier Debugging**: Clear separation of concerns  
✅ **Cost Efficient**: No Grok tokens used for image requests

---

## Next Steps After IMG-002

1. **IMG-003**: Skip or simplify (API endpoints only for direct access)
2. **IMG-004**: Image upload for editing (still valuable)
3. **IMG-005**: Testing and documentation
