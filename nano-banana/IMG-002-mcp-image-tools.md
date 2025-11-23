# IMG-002: MCP Image Tools Integration

**Status**: Not Started  
**Priority**: High  
**Estimated Effort**: 2-3 hours  
**Dependencies**: IMG-001 (Image Service Backend)

## Objective

Create MCP tools that expose image generation capabilities to the Coordinator, allowing Margot to generate, edit, and blend images via natural language commands.

## Architecture

```
User Query: "Create an image of a robot in an office"
         ↓
    Coordinator (Grok 4.1 Fast)
         ↓
  Tool Decision: generate_image
         ↓
    MCP Image Tools
         ↓
    ImageService
         ↓
  Google AI Studio API
         ↓
  Nano Banana Pro Model
         ↓
  Return base64 image
         ↓
    Display in chat
```

## Phase 1: MCP Tool Definitions

### 1.1 Create Image Tools Module

Create `app/mcp/tools/image_tools.py`:

```python
"""
Image Generation Tools for MCP Server

Integrates Nano Banana Pro (Gemini 3 Pro Image) with Margot's tool system.
"""

import logging
from typing import Optional, List, Dict, Any

from app.services.image_service import get_image_service, ImageGenerationError

logger = logging.getLogger(__name__)


class ImageTools:
    """Image generation and editing tools"""
    
    def __init__(self):
        """Initialize with ImageService"""
        self.service = get_image_service()
    
    async def generate_image(
        self,
        prompt: str,
        resolution: Optional[str] = None,
        aspect_ratio: str = "16:9",
        num_images: int = 1,
        reference_images: Optional[List[str]] = None,
        enable_search_grounding: bool = False
    ) -> Dict[str, Any]:
        """
        Generate image(s) from text description.
        
        Args:
            prompt: Detailed description of desired image
            resolution: "1080p", "2K", or "4K"
            aspect_ratio: "1:1", "16:9", "9:16", "4:3", "3:4"
            num_images: Number of images (1-4)
            reference_images: Optional reference images (max 14)
            enable_search_grounding: Use Google Search for real-time data
        
        Returns:
            Dict with success status and generated images
        """
        try:
            logger.info(f"MCP: Generating {num_images} image(s) - {prompt[:50]}...")
            
            results = await self.service.generate_image(
                prompt=prompt,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                num_images=num_images,
                reference_images=reference_images,
                enable_search_grounding=enable_search_grounding
            )
            
            # Format for MCP response
            return {
                "success": True,
                "images": results,
                "count": len(results),
                "total_cost": sum(r["cost_estimate"] for r in results),
                "message": f"Generated {len(results)} image(s) successfully"
            }
        
        except ImageGenerationError as e:
            logger.error(f"MCP: Image generation failed - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Image generation failed"
            }
        except Exception as e:
            logger.error(f"MCP: Unexpected error - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Unexpected error during image generation"
            }
    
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
            edit_prompt: Description of desired edits
            resolution: Output resolution
            mask: Optional edit mask
        
        Returns:
            Dict with success status and edited image
        """
        try:
            logger.info(f"MCP: Editing image - {edit_prompt[:50]}...")
            
            result = await self.service.edit_image(
                base_image=base_image,
                edit_prompt=edit_prompt,
                resolution=resolution,
                mask=mask
            )
            
            return {
                "success": True,
                "image": result,
                "cost": result["cost_estimate"],
                "message": "Image edited successfully"
            }
        
        except ImageGenerationError as e:
            logger.error(f"MCP: Image editing failed - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Image editing failed"
            }
        except Exception as e:
            logger.error(f"MCP: Unexpected error - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Unexpected error during image editing"
            }
    
    async def blend_images(
        self,
        images: List[str],
        blend_prompt: str,
        resolution: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Blend multiple images into one.
        
        Args:
            images: List of base64-encoded images (2-14)
            blend_prompt: Description of how to blend
            resolution: Output resolution
        
        Returns:
            Dict with success status and blended image
        """
        try:
            logger.info(f"MCP: Blending {len(images)} images - {blend_prompt[:50]}...")
            
            result = await self.service.blend_images(
                images=images,
                blend_prompt=blend_prompt,
                resolution=resolution
            )
            
            return {
                "success": True,
                "image": result,
                "cost": result["cost_estimate"],
                "message": f"Blended {len(images)} images successfully"
            }
        
        except ImageGenerationError as e:
            logger.error(f"MCP: Image blending failed - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Image blending failed"
            }
        except Exception as e:
            logger.error(f"MCP: Unexpected error - {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Unexpected error during image blending"
            }
    
    async def get_image_info(self) -> Dict[str, Any]:
        """
        Get information about image generation capabilities.
        
        Returns:
            Dict with model info and capabilities
        """
        try:
            info = await self.service.get_model_info()
            return {
                "success": True,
                "info": info
            }
        except Exception as e:
            logger.error(f"MCP: Failed to get model info - {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }


# Helper function for MCP server
def get_image_tools() -> ImageTools:
    """Get ImageTools instance"""
    return ImageTools()
```

---

## Phase 2: MCP Server Integration

### 2.1 Register Tools in MCP Server

Add to `app/mcp/mcp_server.py` or create new image-specific MCP server:

```python
"""
Image MCP Server

Standalone MCP server for image generation tools.
"""

import asyncio
import logging
from typing import Dict, Any, List

from app.mcp.tools.image_tools import get_image_tools

logger = logging.getLogger(__name__)


# Tool definitions for MCP protocol
IMAGE_TOOL_DEFINITIONS = [
    {
        "name": "generate_image",
        "description": """Generate image(s) from text description using Nano Banana Pro.
        
Best for:
- Creating original images from descriptions
- Generating posters, logos, diagrams with text
- Creating photorealistic or artistic images
- Infographics with real-time data (via search grounding)

Examples:
- "A futuristic robot assistant in a modern office"
- "Create a poster with the text 'Welcome to Margot' in bold letters"
- "Generate an infographic about climate change using latest data" (with search_grounding)
        """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Detailed description of desired image. Be specific about style, colors, composition, and any text to include in quotes."
                },
                "resolution": {
                    "type": "string",
                    "enum": ["1080p", "2K", "4K"],
                    "description": "Image resolution (default: 2K)"
                },
                "aspect_ratio": {
                    "type": "string",
                    "enum": ["1:1", "16:9", "9:16", "4:3", "3:4"],
                    "description": "Image aspect ratio (default: 16:9)"
                },
                "num_images": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 4,
                    "description": "Number of images to generate (default: 1)"
                },
                "reference_images": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 14,
                    "description": "Base64-encoded reference images for style/content guidance"
                },
                "enable_search_grounding": {
                    "type": "boolean",
                    "description": "Enable Google Search for real-time data (default: false)"
                }
            },
            "required": ["prompt"]
        }
    },
    {
        "name": "edit_image",
        "description": """Edit an existing image using natural language instructions.
        
Best for:
- Changing colors, lighting, or atmosphere
- Adding/removing objects
- Modifying backgrounds
- Adjusting composition or focus

Examples:
- "Change the sky to sunset colors"
- "Remove the person in the background"
- "Add birds flying in the sky"
- "Make the lighting warmer and more dramatic"
        """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_image": {
                    "type": "string",
                    "description": "Base64-encoded source image to edit"
                },
                "edit_prompt": {
                    "type": "string",
                    "description": "Natural language description of desired edits"
                },
                "resolution": {
                    "type": "string",
                    "enum": ["1080p", "2K", "4K"],
                    "description": "Output resolution (default: 2K)"
                },
                "mask": {
                    "type": "string",
                    "description": "Optional base64-encoded mask for targeted edits"
                }
            },
            "required": ["base_image", "edit_prompt"]
        }
    },
    {
        "name": "blend_images",
        "description": """Blend multiple images into a single cohesive image.
        
Best for:
- Creating panoramas
- Combining products into scenes
- Merging design elements
- Style transfer between images

Examples:
- "Merge these images into a seamless panorama"
- "Place the product from image 1 into the scene from image 2"
- "Combine the color palette from image 1 with the composition from image 2"
        """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "images": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": 14,
                    "description": "Base64-encoded images to blend (2-14 images)"
                },
                "blend_prompt": {
                    "type": "string",
                    "description": "Description of how to blend the images"
                },
                "resolution": {
                    "type": "string",
                    "enum": ["1080p", "2K", "4K"],
                    "description": "Output resolution (default: 2K)"
                }
            },
            "required": ["images", "blend_prompt"]
        }
    },
    {
        "name": "get_image_capabilities",
        "description": """Get information about image generation capabilities and pricing.
        
Returns:
- Available resolutions and aspect ratios
- Pricing for each resolution
- Maximum number of reference images
- Supported features
        """,
        "inputSchema": {
            "type": "object",
            "properties": {}
        }
    }
]


# Tool function mapping
async def execute_image_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Execute an image tool and return results"""
    tools = get_image_tools()
    
    if tool_name == "generate_image":
        return await tools.generate_image(**arguments)
    elif tool_name == "edit_image":
        return await tools.edit_image(**arguments)
    elif tool_name == "blend_images":
        return await tools.blend_images(**arguments)
    elif tool_name == "get_image_capabilities":
        return await tools.get_image_info()
    else:
        return {
            "success": False,
            "error": f"Unknown tool: {tool_name}"
        }


# MCP Server setup
class ImageMCPServer:
    """MCP server for image generation tools"""
    
    def __init__(self):
        self.tools = IMAGE_TOOL_DEFINITIONS
        logger.info(f"Image MCP Server initialized with {len(self.tools)} tools")
    
    def list_tools(self) -> List[Dict[str, Any]]:
        """Return available tools"""
        return self.tools
    
    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool"""
        logger.info(f"Calling image tool: {name}")
        return await execute_image_tool(name, arguments)


# Global server instance
_image_server = ImageMCPServer()


def get_image_server() -> ImageMCPServer:
    """Get the global ImageMCPServer instance"""
    return _image_server
```

---

## Phase 3: Integration with Main MCP System

### 3.1 Register Image Tools in Main MCP Client

Update `app/mcp/mcp_client.py` to load image tools:

```python
# Add to tool loading section
from app.mcp.image_mcp_server import get_image_server

# In __init__ or tool loading method:
image_server = get_image_server()
self.tools.extend(image_server.list_tools())
logger.info(f"Loaded {len(image_server.list_tools())} image generation tools")
```

### 3.2 Add Tool Execution Handler

In the tool execution logic, add handling for image tools:

```python
# In execute_tool method or similar:
if tool_name in ["generate_image", "edit_image", "blend_images", "get_image_capabilities"]:
    image_server = get_image_server()
    result = await image_server.call_tool(tool_name, arguments)
    return result
```

---

## Phase 4: Coordinator Prompt Updates

### 4.1 Update System Prompt

Add to `prompts/coordinator.txt`:

```markdown
## Image Generation Tools

You have access to Nano Banana Pro (Gemini 3 Pro Image) for creating and editing images:

### When to Use Image Tools:

**generate_image**:
- User asks to "create", "generate", "make" an image
- User describes a visual scene or concept
- User wants diagrams, posters, logos with text
- User needs infographics with real-time data

**edit_image**:
- User wants to modify an existing image
- User uploads an image and asks for changes
- Examples: "change colors", "remove background", "add objects"

**blend_images**:
- User wants to combine multiple images
- Creating panoramas or composite scenes
- Style transfer between images

### Image Generation Best Practices:

1. **Detailed Prompts**: Be specific about:
   - Subject and action
   - Style (photorealistic, artistic, etc.)
   - Colors and lighting
   - Composition and framing
   - Text to include (in quotes)

2. **Text Rendering**: For text in images, specify:
   - Exact text in "quotes"
   - Position (top-left, center, etc.)
   - Style (bold, elegant, modern, etc.)
   - Language if not English

3. **Resolution Selection**:
   - 1080p: Quick drafts, social media
   - 2K: Standard use (default)
   - 4K: High-quality prints, professional use

4. **Search Grounding**: Enable for:
   - Real-time data (weather, sports, news)
   - Factual infographics
   - Current events visualization

### Example Usage:

User: "Create a poster for a tech conference with the text 'AI Summit 2025'"

Response: I'll generate a poster for you.

[Call generate_image with:
- prompt: "Professional tech conference poster with bold text 'AI Summit 2025' at the top, futuristic design with circuit board patterns, blue and purple gradient background, modern sans-serif font"
- resolution: "2K"
- aspect_ratio: "9:16"
]

### Cost Awareness:

- Inform users of estimated costs for 4K images ($0.24 vs $0.14 for 2K)
- Default to 2K unless user specifically needs higher resolution
- Batch multiple image generations when appropriate
```

---

## Phase 5: Testing

### 5.1 Unit Tests

Create `tests/test_image_tools.py`:

```python
"""
Tests for Image MCP Tools
"""

import pytest
from app.mcp.tools.image_tools import ImageTools
from app.mcp.image_mcp_server import execute_image_tool


@pytest.fixture
def image_tools():
    return ImageTools()


@pytest.mark.asyncio
async def test_generate_image_tool(image_tools):
    """Test generate_image tool"""
    result = await image_tools.generate_image(
        prompt="A simple test image",
        resolution="1080p"
    )
    
    assert result["success"] is True
    assert "images" in result
    assert result["count"] >= 1


@pytest.mark.asyncio
async def test_execute_tool_generate():
    """Test tool execution via MCP"""
    result = await execute_image_tool(
        "generate_image",
        {"prompt": "Test image", "resolution": "1080p"}
    )
    
    assert "success" in result


@pytest.mark.asyncio
async def test_get_capabilities():
    """Test get_image_capabilities tool"""
    result = await execute_image_tool("get_image_capabilities", {})
    
    assert result["success"] is True
    assert "info" in result
    assert result["info"]["model"] == "gemini-3-pro-image"
```

### 5.2 Integration Test Script

Create `scripts/test_image_mcp.py`:

```python
"""
Integration test for Image MCP tools
"""

import asyncio
from app.mcp.image_mcp_server import get_image_server


async def main():
    server = get_image_server()
    
    print("Available tools:")
    for tool in server.list_tools():
        print(f"  - {tool['name']}")
    
    print("\nTest 1: Get capabilities")
    result = await server.call_tool("get_image_capabilities", {})
    print(f"✅ Model: {result['info']['model']}")
    
    print("\nTest 2: Generate simple image")
    result = await server.call_tool(
        "generate_image",
        {
            "prompt": "A simple geometric pattern",
            "resolution": "1080p"
        }
    )
    
    if result["success"]:
        print(f"✅ Generated {result['count']} image(s)")
        print(f"   Total cost: ${result['total_cost']}")
    else:
        print(f"❌ Failed: {result['error']}")


if __name__ == "__main__":
    asyncio.run(main())
```

---

## Success Criteria

- ✅ Image tools registered in MCP server
- ✅ Tools appear in Coordinator's tool list
- ✅ `generate_image` successfully creates images
- ✅ `edit_image` successfully modifies images
- ✅ `blend_images` successfully merges images
- ✅ `get_image_capabilities` returns model info
- ✅ All unit tests pass
- ✅ Integration test successful
- ✅ Coordinator can call image tools via natural language

## Files Created/Modified

**New Files**:
- `app/mcp/tools/image_tools.py` (200+ lines)
- `app/mcp/image_mcp_server.py` (200+ lines)
- `tests/test_image_tools.py` (50+ lines)
- `scripts/test_image_mcp.py` (50+ lines)

**Modified Files**:
- `app/mcp/mcp_client.py` (add image tool loading)
- `prompts/coordinator.txt` (add image generation guidance)

## Rollback Plan

```bash
# Delete new files
rm app/mcp/tools/image_tools.py
rm app/mcp/image_mcp_server.py
rm tests/test_image_tools.py
rm scripts/test_image_mcp.py

# Revert modified files
git checkout HEAD -- app/mcp/mcp_client.py prompts/coordinator.txt
```

## Estimated Effort

**2-3 hours** for implementation and testing

## Next Steps

After completing this ticket, proceed to **IMG-003** (API Endpoints & Chat Integration) to enable image generation via the chat interface.
