# Nano Banana Pro Integration - Implementation Tickets

This directory contains the complete implementation plan for integrating Google's Nano Banana Pro (Gemini 3 Pro Image) model into Margot for AI-powered image generation, editing, and blending.

## Overview

**Objective**: Add professional-grade image generation capabilities to Margot using Google AI Studio's Nano Banana Pro model while maintaining the existing OpenRouter architecture for text/chat operations.

**Model**: `gemini-3-pro-image` (Nano Banana Pro)  
**Provider**: Google AI Studio  
**Pricing**: $0.139 (1080p/2K), $0.24 (4K)

## Ticket Structure

### IMG-001: Image Generation Service (Backend Infrastructure)
**Status**: Not Started  
**Effort**: 2-3 hours  
**Dependencies**: None

**What it does**:
- Creates `ImageService` class for Google AI Studio integration
- Implements `generate_image`, `edit_image`, `blend_images` methods
- Sets up configuration, error handling, cost estimation
- Adds Pydantic schemas for request/response validation

**Key deliverables**:
- `app/services/image_service.py`
- `app/models/image.py`
- Environment configuration
- Unit tests

---

### IMG-002: MCP Image Tools Integration
**Status**: Not Started  
**Effort**: 2-3 hours  
**Dependencies**: IMG-001

**What it does**:
- Wraps ImageService in MCP tools for Coordinator access
- Registers tools in MCP server
- Updates system prompt for image generation guidance
- Enables natural language image requests

**Key deliverables**:
- `app/mcp/tools/image_tools.py`
- `app/mcp/image_mcp_server.py`
- Updated `prompts/coordinator.txt`
- MCP integration tests

---

### IMG-003: API Endpoints & Chat Integration
**Status**: Not Started  
**Effort**: 1-2 hours  
**Dependencies**: IMG-001, IMG-002

**What it does**:
- Creates REST API endpoints for image operations
- Integrates image display in chat interface
- Handles SSE streaming of generated images
- Adds frontend image display components

**Key deliverables**:
- `app/routers/images.py` (5 endpoints)
- `margot-ui/src/components/ImageDisplay.tsx`
- Updated chat response handling
- CSS styling for image gallery

---

### IMG-004: Image Upload & File Handling
**Status**: Not Started  
**Effort**: 2 hours  
**Dependencies**: IMG-001, IMG-002, IMG-003

**What it does**:
- Enables image file uploads for editing/reference
- Implements drag-and-drop upload UI
- Adds file validation, size limits, format conversion
- Integrates uploads with chat interface

**Key deliverables**:
- Upload endpoints (`/api/images/upload`, `/api/images/convert-url`)
- `margot-ui/src/components/ImageUpload.tsx`
- `app/utils/image_processing.py`
- File validation and security

---

### IMG-005: Testing, Documentation & Deployment
**Status**: Not Started  
**Effort**: 2-3 hours  
**Dependencies**: IMG-001, IMG-002, IMG-003, IMG-004

**What it does**:
- Comprehensive end-to-end testing
- Documentation (user guide, API docs, agents.md updates)
- Deployment checklist and monitoring setup
- Production readiness validation

**Key deliverables**:
- 100+ tests (unit, integration, E2E, security, performance)
- User guide (`docs/image-generation-guide.md`)
- API documentation (`docs/api/images.md`)
- Monitoring utilities
- Deployment checklist

---

## Implementation Order

```
Week 1:
└── Day 1-2: IMG-001 (Backend Service)
    └── Day 3: IMG-002 (MCP Tools)
        └── Day 4: IMG-003 (API & Chat)
            └── Day 5: IMG-004 (Upload)
                └── Day 6-7: IMG-005 (Testing & Docs)
```

**Total Effort**: 9-13 hours (approximately 2 weeks at part-time pace)

## Key Features

### Image Generation
- Text-to-image from natural language prompts
- Multiple resolutions: 1080p, 2K, 4K
- Aspect ratios: 1:1, 16:9, 9:16, 4:3, 3:4
- Multiple images per request (1-4)
- Reference images for style guidance (up to 14)
- Google Search grounding for real-time data

### Image Editing
- Natural language editing instructions
- Add/remove/modify objects
- Change colors, lighting, atmosphere
- Masked editing support
- Preserve original quality

### Image Blending
- Merge 2-14 images seamlessly
- Create panoramas
- Style transfer
- Composite scenes

### Advanced Features
- Professional text rendering in images
- Multi-language support
- Character consistency
- Camera controls (lighting, focus, depth)
- 4K resolution for print quality

## Architecture

```
┌─────────────────────────────────────────────┐
│   Margot Backend                            │
│                                             │
│  ┌────────────────┐                         │
│  │ LLM Service    │──────────►  OpenRouter  │
│  └────────────────┘     (Chat, tools, etc.) │
│                                             │
│  ┌────────────────┐                         │
│  │ Image Service  │──────────►  Google AI   │
│  └────────────────┘     (Image generation)  │
│         ▲                                   │
│         │                                   │
│  ┌──────┴─────────┐                         │
│  │ MCP Tools      │                         │
│  └────────────────┘                         │
│                                             │
└─────────────────────────────────────────────┘
```

## Prerequisites

### Backend
- Google AI Studio API key ([Get one here](https://aistudio.google.com/))
- Python packages: `google-generativeai`, `Pillow`
- PostgreSQL (existing)

### Frontend
- React/TypeScript (existing)
- No additional packages needed

### Configuration
```bash
# Add to margot-backend/.env
GOOGLE_AI_STUDIO_API_KEY=your_key_here
IMAGE_MODEL=gemini-3-pro-image
IMAGE_DEFAULT_RESOLUTION=2K
IMAGE_ENABLE_SEARCH_GROUNDING=true
```

## Success Metrics

- ✅ All 5 tickets completed
- ✅ 100+ tests passing
- ✅ <30s image generation time (p95)
- ✅ <10MB file upload limit enforced
- ✅ Cost tracking accurate
- ✅ Error rate <5%
- ✅ Documentation complete
- ✅ User feedback positive

## Testing Strategy

### Unit Tests (~40 tests)
- ImageService methods
- MCP tool wrappers
- Pydantic validation
- Image processing utilities

### Integration Tests (~15 tests)
- API endpoints
- MCP server integration
- Chat flow with images
- File upload handling

### End-to-End Tests (~5 scenarios)
- Full generation workflow
- Edit workflow with upload
- Blend workflow
- Error scenarios
- Performance benchmarks

### Security Tests (~10 tests)
- File size limits
- Type validation
- Path traversal prevention
- SQL injection (prompts)
- XSS prevention

## Cost Estimation

**Per Image**:
- 1080p/2K: $0.139
- 4K: $0.240

**Monthly Estimate** (100 images/month at 2K):
- Cost: $13.90/month
- Compare to: OpenRouter text inference is FREE (Grok 4.1 Fast)

**Budget Recommendation**: $20-50/month for moderate image generation use

## Rollback Plan

Each ticket includes a rollback section. Quick rollback:

```bash
# Disable image endpoints
# Edit app/main.py, comment out:
# app.include_router(images.router)

# Restart backend
# Image generation disabled, chat still works
```

Full rollback:
```bash
git revert <commit-range>
# OR
git checkout <previous-commit>
```

## Support & Resources

- **Google AI Studio Docs**: https://ai.google.dev/gemini-api/docs/image-generation
- **Nano Banana Pro Blog**: https://blog.google/technology/ai/nano-banana-pro/
- **API Reference**: https://ai.google.dev/api/generate-content
- **Pricing**: https://ai.google.dev/pricing

## Next Steps

1. **Get API Key**: Create account at Google AI Studio
2. **Start with IMG-001**: Backend foundation
3. **Test Thoroughly**: Each ticket has tests
4. **Deploy Incrementally**: One ticket at a time
5. **Monitor Costs**: Track usage via admin endpoint
6. **Collect Feedback**: Iterate based on real usage

## Notes

- **Hybrid Architecture**: OpenRouter for chat, Google AI Studio for images
- **No Vendor Lock-in**: Easy to swap image providers if needed
- **Cost-Effective**: Default 2K resolution balances quality and cost
- **Production-Ready**: Comprehensive error handling and monitoring
- **Extensible**: Architecture supports adding more image models

## Questions?

Refer to individual ticket files for detailed implementation steps, code examples, and troubleshooting guidance.

---

**Created**: 2025-11-23  
**Last Updated**: 2025-11-23  
**Status**: Ready for Implementation
