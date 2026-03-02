"""Media generation streaming modes extracted from chat.py (IDES-002B).

Contains:
- generate_image_stream  (Nano Banana Pro)
- generate_video_stream  (Veo 3.1)
- generate_sora_stream   (Sora 2)
"""

from __future__ import annotations

import json
import logging
from typing import Optional, Dict, Any, AsyncGenerator, TYPE_CHECKING

from app.database import get_db_session
from app.services.image_service import get_image_service, ImageGenerationError
from app.services.video_service import get_video_service, VideoGenerationError
from app.services.sora_service import get_sora_service, SoraGenerationError
from app.services.memory import MemoryManager

if TYPE_CHECKING:
    from app.routers.chat import ChatRequest

logger = logging.getLogger(__name__)


async def generate_image_stream(
    request: "ChatRequest",
    memory_manager: Optional[MemoryManager] = None,
    conv_id: Optional[str] = None,
):
    """
    Stream image generation response (Nano Banana route).

    This generator yields SSE events for:
    - status: Progress updates
    - images: Generated image data
    - content: Completion message
    - done: End of stream
    - error: Error messages

    Behavior:
    - If attached_images provided: Edit the first image using the prompt
    - If no attached_images: Generate new image(s) from prompt

    Args:
        request: ChatRequest with user message and image options
        memory_manager: Optional memory manager for conversation persistence
        conv_id: Optional conversation ID for existing conversations
    """
    try:
        # Get user prompt from last message
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No user message found'})}\n\n"
            return

        # Get ImageService
        try:
            image_service = get_image_service()
        except ValueError as e:
            logger.error(f"ImageService not configured: {e}")
            yield f"data: {json.dumps({'type': 'error', 'error': 'Image generation not configured. Please set GOOGLE_AI_STUDIO_API_KEY.'})}\n\n"
            return

        # Check if this is an edit operation (images attached) or generation
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        result: Optional[Dict[str, Any]] = None
        completion_msg = ""

        if has_attached_images:
            # EDIT MODE: Use first image as base, prompt as edit instructions
            num_attached = len(attached_images)
            logger.info(f"[NANO_BANANA] EDIT MODE: {num_attached} image(s) attached")

            # Send status update for editing
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Editing image with Nano Banana Pro...'})}\n\n"

            if num_attached == 1:
                # Single image: Edit it
                logger.info(
                    f"[NANO_BANANA] Editing single image with prompt: {user_prompt[:100]}..."
                )

                result = await image_service.edit_image(
                    base_image=attached_images[0],
                    edit_prompt=user_prompt,
                    resolution=request.image_resolution or "2K",
                )
                results = [result]
                completion_msg = (
                    f"Edited image at {request.image_resolution} resolution."
                )

            else:
                # Multiple images: Blend them
                logger.info(
                    f"[NANO_BANANA] Blending {num_attached} images with prompt: {user_prompt[:100]}..."
                )

                result = await image_service.blend_images(
                    images=attached_images,
                    blend_prompt=user_prompt,
                    resolution=request.image_resolution or "2K",
                )
                results = [result]
                completion_msg = f"Blended {num_attached} images at {request.image_resolution} resolution."

        else:
            # GENERATE MODE: Create new image(s) from prompt
            # Send status update for generation
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating image with Nano Banana Pro...'})}\n\n"

            logger.info(
                f"[NANO_BANANA] GENERATE MODE: {request.num_images} image(s) at {request.image_resolution}"
            )
            logger.info(f"[NANO_BANANA] Prompt: {user_prompt[:100]}...")

            results = await image_service.generate_image(
                prompt=user_prompt,
                resolution=request.image_resolution or "2K",
                aspect_ratio=request.image_aspect_ratio or "16:9",
                num_images=request.num_images,
            )
            completion_msg = f"Generated {len(results)} image(s) at {request.image_resolution} resolution."

        # Send images
        yield f"data: {json.dumps({'type': 'images', 'images': results})}\n\n"

        # Add cost to completion message
        total_cost = 0.0
        if len(results) > 0:
            total_cost = sum(r["cost_estimate"] for r in results)
            completion_msg += f" Estimated cost: ${total_cost:.3f}"

        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save assistant response to conversation (if memory enabled)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    # Build metadata with image info INCLUDING the base64 image data
                    # so images can be restored when conversation is loaded
                    image_metadata = {
                        "image_count": len(results),
                        "resolution": request.image_resolution or "2K",
                        "aspect_ratio": request.image_aspect_ratio or "16:9",
                        "mode": "edit" if has_attached_images else "generate",
                        "total_cost": total_cost if results else 0,
                        # Store the full image results including base64 data
                        "images": results,
                    }

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=image_metadata,
                    )
                    logger.info(
                        f"[NANO_BANANA] Saved assistant response with {len(results)} image(s) to conversation {conv_id}"
                    )
            except Exception as e:
                logger.error(f"[NANO_BANANA] Failed to save assistant response: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

        logger.info(f"[NANO_BANANA] Successfully processed {len(results)} image(s)")

    except ImageGenerationError as e:
        logger.error(f"[NANO_BANANA] Image operation failed: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[NANO_BANANA] Unexpected error: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Image operation failed. Please try again.'})}\n\n"


async def generate_video_stream(
    request: "ChatRequest",
    memory_manager: Optional[MemoryManager] = None,
    conv_id: Optional[str] = None,
):
    """
    Stream video generation response (Veo 3.1 route).

    This generator yields SSE events for:
    - status: Progress updates (including polling status)
    - video: Generated video data
    - content: Completion message
    - done: End of stream
    - error: Error messages

    Args:
        request: ChatRequest with user message and video options
        memory_manager: Optional memory manager for conversation persistence
        conv_id: Optional conversation ID for existing conversations
    """
    try:
        # Get user prompt from last message
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No user message found'})}\n\n"
            return

        # Get VideoService
        try:
            video_service = get_video_service()
        except ValueError as e:
            logger.error(f"VideoService not configured: {e}")
            yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation not configured. Please set GOOGLE_AI_STUDIO_API_KEY.'})}\n\n"
            return

        # Check if this is an image-to-video operation (images attached)
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        if has_attached_images:
            # IMAGE-TO-VIDEO MODE
            num_attached = len(attached_images)
            logger.info(f"[VEO] IMAGE-TO-VIDEO MODE: {num_attached} image(s) attached")

            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from image with Veo 3.1... This may take 1-3 minutes.'})}\n\n"

            # Use first image as start frame, second (if present) as end frame for interpolation
            first_image = attached_images[0]
            last_image = attached_images[1] if num_attached > 1 else None

            result = await video_service.generate_video_from_image(
                prompt=user_prompt,
                image_base64=first_image,
                resolution=request.video_resolution or "1080p",
                aspect_ratio=request.video_aspect_ratio or "16:9",
                duration_seconds=request.video_duration or 8,
                last_frame_base64=last_image,
                negative_prompt=request.video_negative_prompt,
                use_fast_model=request.use_fast_video_model,
            )

            mode_desc = "interpolation" if last_image else "image-to-video"
            completion_msg = f"Generated {result['duration']}s video from image ({mode_desc}) at {result['resolution']}."

        else:
            # TEXT-TO-VIDEO MODE
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video with Veo 3.1... This may take 1-3 minutes.'})}\n\n"

            logger.info(
                f"[VEO] TEXT-TO-VIDEO MODE: {request.video_duration}s at {request.video_resolution}"
            )
            logger.info(f"[VEO] Prompt: {user_prompt[:100]}...")

            result = await video_service.generate_video(
                prompt=user_prompt,
                resolution=request.video_resolution or "1080p",
                aspect_ratio=request.video_aspect_ratio or "16:9",
                duration_seconds=request.video_duration or 8,
                negative_prompt=request.video_negative_prompt,
                use_fast_model=request.use_fast_video_model,
            )

            completion_msg = f"Generated {result['duration']}s video at {result['resolution']} with audio."

        if not result:
            raise VideoGenerationError("Video generation returned no result")

        # Send video data
        yield f"data: {json.dumps({'type': 'video', 'video': result})}\n\n"

        # Add cost to completion message
        completion_msg += f" Estimated cost: ${result['cost_estimate']:.3f}"

        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save assistant response to conversation (if memory enabled)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    # Build metadata with video info INCLUDING the base64 video data
                    video_metadata = {
                        "video_duration": result["duration"],
                        "resolution": result["resolution"],
                        "aspect_ratio": result["aspect_ratio"],
                        "has_audio": result["has_audio"],
                        "mode": "image_to_video"
                        if has_attached_images
                        else "text_to_video",
                        "cost": result["cost_estimate"],
                        # Store the full video result including base64 data
                        "video": result,
                    }

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=video_metadata,
                    )
                    logger.info(
                        f"[VEO] Saved assistant response with video to conversation {conv_id}"
                    )
            except Exception as e:
                logger.error(f"[VEO] Failed to save assistant response: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

        logger.info(f"[VEO] Successfully generated video")

    except VideoGenerationError as e:
        logger.error(f"[VEO] Video generation failed: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[VEO] Unexpected error: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation failed. Please try again.'})}\n\n"


async def generate_sora_stream(
    request: "ChatRequest", conv_id: Optional[str] = None
) -> AsyncGenerator[str, None]:
    """
    Stream handler for Sora 2 video generation.

    This bypasses the coordinator and directly generates video via Sora.
    """
    try:
        sora_service = get_sora_service()

        # Extract user prompt
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No prompt provided'})}\n\n"
            return

        logger.info(f"[SORA] Starting video generation: {user_prompt[:50]}...")

        # Send initial status
        yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Starting Sora 2 video generation...'})}\n\n"

        # Check if we have attached images for image-to-video
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        if has_attached_images:
            # Image-to-video mode
            logger.info(
                f"[SORA] Image-to-video mode with {len(attached_images)} image(s)"
            )
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from image...'})}\n\n"

            result = await sora_service.generate_video_from_image(
                prompt=user_prompt,
                image_base64=attached_images[0],
                size=request.sora_size or "1280x720",
                duration_seconds=request.sora_seconds or 8,
                use_pro_model=request.sora_use_pro,
            )
        else:
            # Text-to-video mode
            logger.info(f"[SORA] Text-to-video mode")
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from prompt...'})}\n\n"

            result = await sora_service.generate_video(
                prompt=user_prompt,
                size=request.sora_size or "1280x720",
                duration_seconds=request.sora_seconds or 8,
                use_pro_model=request.sora_use_pro,
            )

        if not result:
            raise ValueError("Sora returned no result")

        # Extract response data (service returns base64 directly)
        video_base64 = result["video_data"]
        duration = result["duration"]
        resolution = result["size"]
        cost = result["cost_estimate"]
        video_id = result.get("video_id", "")
        metadata = result.get("metadata") or {}
        model = metadata.get("model", "unknown")
        mode = metadata.get("mode", "text_to_video")

        mode_str = "from your image" if mode == "image_to_video" else "from prompt"
        completion_msg = (
            f"Generated {duration}s video {mode_str} at {resolution} using {model}."
        )

        # Parse resolution for aspect ratio
        width, height = resolution.split("x") if "x" in resolution else ("1280", "720")
        aspect_ratio = "16:9" if int(width) > int(height) else "9:16"

        # Send video result in same format as Veo (base64 encoded)
        video_response = {
            "type": "video",
            "video": {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "duration": duration,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
                "has_audio": False,  # Sora videos don't have audio
                "cost_estimate": cost,
                "metadata": {"model": model, "mode": mode, "video_id": video_id},
            },
        }
        yield f"data: {json.dumps(video_response)}\n\n"

        # Send completion message as text
        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save to conversation if enabled
        if request.enable_memory and conv_id and request.user_id:
            try:
                async with get_db_session() as db:
                    # Save video metadata in format frontend expects for restoration
                    video_metadata = {
                        "video": {
                            "video_data": video_base64,
                            "mime_type": "video/mp4",
                            "duration": duration,
                            "resolution": resolution,
                            "aspect_ratio": aspect_ratio,
                            "has_audio": False,
                            "cost_estimate": cost,
                            "metadata": {
                                "model": model,
                                "mode": mode,
                                "video_id": video_id,
                            },
                        }
                    }
                    memory_manager = MemoryManager(request.user_id)
                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=video_metadata,
                    )
                    logger.info(f"[SORA] Saved video to conversation {conv_id}")
            except Exception as e:
                logger.error(f"[SORA] Failed to save to conversation: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
        logger.info(f"[SORA] Video generation complete: {video_id}")

    except SoraGenerationError as e:
        logger.error(f"[SORA] Generation error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[SORA] Unexpected error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation failed. Please try again.'})}\n\n"
