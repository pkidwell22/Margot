"""Chat completion endpoints with tool calling support."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, AsyncGenerator, cast
from app.services.llm_service import get_llm_service
from app.services.memory import MemoryManager
from app.services.context_manager import get_context_manager
from app.services.tool_summarizer import get_tool_summarizer
from app.services.coordinator_prompts import build_system_prompt
from app.database import get_db_session
from app.services.title_generator import maybe_generate_title
from app.services.conversation_service import (
    get_conversation_message_count,
    get_conversation_messages_for_title,
)
from app.config import settings
import asyncio
import json
import logging
import re
import time
import uuid
from uuid import UUID

# Skills V2 imports
from app.services.skills import (
    AgentType,
    PartitionedSkills,
    SelectedSkill,
    SkillMatchReason,
)
from app.services.skills_selector import execute_partitioned_selection
from app.services.skills.prompt_builder import (
    build_skill_context,
    format_loaded_skill_for_injection,
    build_skill_summary,
)
from app.services.skills_manager import get_skills_manager
from app.mcp.tool_definitions import get_read_skill_tool

# ── Extracted modules (IDES-002B) ──
from app.routers.chat_streaming import (
    emit_status,
    emit_done,
    with_heartbeat,
    stream_sse_response,
    build_sse_headers,
)
from app.services.trace import (
    build_reasoning_intro,
    build_result_update,
    build_tool_rationale,
    create_execution_trace,
    emit_trace,
    generate_trace_id,
    generate_call_id,
    get_tool_category,
    record_trace_event,
    summarize_reasoning_result,
    summarize_tool_input,
    summarize_tool_output,
    detect_output_type,
    classify_error,
    is_recoverable,
    TRACE_ENABLED,
)
from app.routers.chat_tools import (
    summarize_tool_arguments,
    _parse_browser_control_evidence,
    _build_browser_evidence_report,
    TOOL_DISPLAY_NAMES,
    get_tool_display_name,
    ToolExecutionMetrics,
    tool_metrics,
    SEARCH_TOOL,
    get_all_available_tools,
    initialize_tools_cache,
    get_tools_for_query,
    should_force_search,
    analyze_context,
    calculate_search_confidence,
    analyze_tool_dependencies,
    execute_tools_parallel,
    execute_tool_call,
    _execute_tool_call_impl,
    get_tools_cache,
    set_tools_cache,
    MAX_CONCURRENT_TOOLS,
    get_tool_semaphore,
)
from app.routers.chat_modes import (
    generate_image_stream,
    generate_video_stream,
    generate_sora_stream,
)

logger = logging.getLogger(__name__)

# Backward-compat re-export: external consumers import _TOOLS_CACHE from chat.
# We use module-level __getattr__ so that `from app.routers.chat import _TOOLS_CACHE`
# always resolves to the *current* value inside chat_tools (which may have been
# mutated by initialize_tools_cache after module load).
import app.routers.chat_tools as _chat_tools_module


def __getattr__(name: str):
    if name == "_TOOLS_CACHE":
        return _chat_tools_module._TOOLS_CACHE
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ─────────────────────────────────────────────────────────────────────────────
# Skills V2: Request Context for Skill Management
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class ChatRequestContext:
    """
    Request-scoped context for Skills V2 integration.

    Tracks available skills and skills read during the request to enable
    secure read_skill tool validation and skill injection.
    """

    available_skills: List[str] = field(default_factory=list)
    skills_read: List[str] = field(default_factory=list)
    partitioned_skills: Optional[Any] = None  # PartitionedSkills when Skills V2 enabled
    skill_context: str = ""
    internet_provider: str = "brave"  # "firecrawl" | "brave"


async def prepare_skills_for_request(
    task: str,
    user_id: Optional[str] = None,
    task_tags: Optional[list[str]] = None,
) -> tuple[str, ChatRequestContext]:
    """
    Prepare skills for a chat request using Skills V2 partitioning.

    Args:
        task: The user's current query/task
        user_id: Optional user ID for logging
        task_tags: Optional task tags that should influence skill selection

    Returns:
        Tuple of (skill_context string, ChatRequestContext)
    """
    if not settings.enable_skills_v2:
        logger.info("[SKILLS_V2] Skipping skill preparation (disabled)")
        return "", ChatRequestContext()

    normalized_tags: list[str] = []
    if task_tags:
        seen_tags: set[str] = set()
        for tag in task_tags:
            if not isinstance(tag, str):
                continue
            normalized = tag.strip().lower()
            if not normalized or normalized in seen_tags:
                continue
            normalized_tags.append(normalized)
            seen_tags.add(normalized)

    selection_task = task
    if normalized_tags:
        selection_task = f"{task}\n\nTask tags: {', '.join(normalized_tags)}"

    task_preview = (task[:120] + "...") if len(task) > 120 else task
    logger.info(
        "[SKILLS_V2] Preparing skills | user_id=%s | task_len=%d | tags=%s | task_preview=%r",
        user_id,
        len(selection_task),
        normalized_tags,
        task_preview,
    )

    try:
        skills_manager = get_skills_manager()

        if getattr(settings, "enable_unified_skill_runtime", False):
            from app.services.skill_inventory import list_canonical_skills

            canonical = list_canonical_skills(include_legacy_aliases=False)
            if canonical:
                logger.debug(
                    "[SKILLS_V2] Canonical inventory: version=%d hash=%s count=%d",
                    canonical[0].get("inventory_version", 0),
                    canonical[0].get("inventory_hash", "")[:12],
                    len(canonical),
                )

        # Score and partition skills via shared helper
        partitioned = execute_partitioned_selection(
            task=selection_task,
            url=None,
            agent_type=AgentType.COORDINATOR,
            budget_tokens=settings.skill_inject_budget_tokens,
            high_threshold=settings.skill_coordinator_high_threshold,
            low_threshold=settings.skill_coordinator_low_threshold,
            skills_manager=skills_manager,
            runtime="coordinator",
        )

        # Build context string for injection
        skill_context = build_skill_context(partitioned)

        # Create request context
        context = ChatRequestContext(
            available_skills=partitioned.available_names,
            skills_read=[],
            partitioned_skills=partitioned,
            skill_context=skill_context,
        )

        # Log skill selection
        summary = build_skill_summary(partitioned)
        logger.info(f"[SKILLS_V2] Prepared skills for request: {summary}")

        # LOBSTER2-012: Log runtime context when browser skills are present
        if (
            any(
                getattr(s, "agent_types", None)
                and "browser" in (getattr(s, "agent_types", None) or [])
                for s in partitioned.inject
            )
            or "browser" in task.lower()
        ):
            logger.info(
                "[LOBSTER2] runtime_context domain=browser mode=%s", _lobster2_mode()
            )

        return skill_context, context

    except Exception as e:
        logger.error(f"[SKILLS_V2] Error preparing skills: {e}")
        return "", ChatRequestContext()


def build_manual_skill_context(skill_names: Optional[List[str]]) -> str:
    """Build active skill context for explicit one-shot chat injection."""
    if not skill_names:
        return ""

    deduped_names: list[str] = []
    seen: set[str] = set()
    for skill_name in skill_names:
        normalized = skill_name.strip()
        if not normalized or normalized in seen:
            continue
        deduped_names.append(normalized)
        seen.add(normalized)

    if not deduped_names:
        return ""

    manager = get_skills_manager()
    selected: list[SelectedSkill] = []

    for skill_name in deduped_names:
        skill_data = manager.get_skill_with_content(skill_name)
        if not skill_data:
            logger.warning("[SKILLS_V2] Manual skill not found: %s", skill_name)
            continue

        selected.append(
            SelectedSkill(
                name=skill_data["name"],
                score=1000,
                reasons=[
                    SkillMatchReason(
                        kind="manual_ui_injection",
                        weight=1000,
                        detail="Explicitly queued from the desktop chat UI",
                    )
                ],
                content=skill_data["content"],
                description=skill_data["description"],
                max_context_tokens=skill_data.get("max_context_tokens") or 1500,
                allowed_tools=skill_data.get("allowed_tools"),
                force_inject=True,
                available_only=False,
            )
        )

    if not selected:
        return ""

    logger.info(
        "[SKILLS_V2] Manual one-shot skills queued: %s",
        ", ".join(skill.name for skill in selected),
    )

    return build_skill_context(
        PartitionedSkills(
            inject=selected,
            available=[],
            ignored=[],
            agent_type=AgentType.COORDINATOR,
        )
    )


def _lobster2_mode() -> str:
    """Derive LOBSTER2 rollout mode from feature flags."""
    unified = getattr(settings, "enable_unified_skill_runtime", False)
    healing = getattr(settings, "enable_browser_self_healing", False)
    upwork = getattr(settings, "enable_upwork_adapter", False)
    if not unified and not healing and not upwork:
        return "baseline"
    if unified and not healing and not upwork:
        return "staging"
    if unified and healing and not upwork:
        return "canary"
    if unified and healing and upwork:
        return "full"
    return "custom"


async def handle_read_skill(
    skill_name: str,
    request_context: ChatRequestContext,
) -> Dict[str, Any]:
    """
    Handle the read_skill tool call.

    Validates that the requested skill is in the available list, loads its
    full content, and returns it for injection into the conversation.

    Args:
        skill_name: Name of the skill to load
        request_context: Current request's ChatRequestContext

    Returns:
        Dict with success status and skill content or error message
    """
    if not settings.enable_skills_v2:
        return {
            "success": False,
            "content": "Skills V2 is not enabled. The read_skill tool is unavailable.",
        }

    logger.info(f"[TOOL_CALL] read_skill | skill_name={skill_name!r}")

    # Validate skill is in available list
    if skill_name not in request_context.available_skills:
        available = (
            ", ".join(request_context.available_skills)
            if request_context.available_skills
            else "none"
        )
        return {
            "success": False,
            "content": f"Skill '{skill_name}' is not available for this request. Available skills: {available}",
        }

    # Check if already read
    if skill_name in request_context.skills_read:
        return {
            "success": True,
            "content": f"Skill '{skill_name}' was already loaded earlier in this conversation.",
        }

    try:
        skills_manager = get_skills_manager()
        skill_data = skills_manager.get_skill_with_content(skill_name)

        if not skill_data:
            return {
                "success": False,
                "content": f"Skill '{skill_name}' could not be loaded.",
            }

        # Format skill for injection
        content = format_loaded_skill_for_injection(
            skill_name=skill_name,
            content=skill_data.get("content", ""),
            description=skill_data.get("description", ""),
        )

        # Track that we read this skill
        request_context.skills_read.append(skill_name)

        logger.info(f"[SKILLS_V2] Loaded skill '{skill_name}' via read_skill tool")

        return {"success": True, "content": content}

    except Exception as e:
        logger.error(f"[SKILLS_V2] Error loading skill '{skill_name}': {e}")
        return {"success": False, "content": f"Error loading skill: {str(e)}"}


# LOBSTER-06: Register generated-skills prompt section before building prompt
if settings.enable_generated_skills:
    try:
        from app.services.skill_registry import register_prompt_section

        register_prompt_section()
    except Exception as e:
        logger.warning(f"Could not register generated-skills prompt section: {e}")

# Load prompt once at startup
SYSTEM_PROMPT = build_system_prompt()
logger.info(f"System prompt ready: {len(SYSTEM_PROMPT)} characters")


def get_static_system_prompt() -> str:
    """
    Get the static system prompt (cacheable by OpenRouter).

    Returns:
        System prompt without any dynamic content for optimal caching.
    """
    return SYSTEM_PROMPT


def get_date_context() -> str:
    """
    Get the current date as a separate context string.

    This is kept separate from the main system prompt to enable
    OpenRouter prompt caching (system prompt stays byte-for-byte stable).

    Returns:
        Current date string for injection into context message.
    """
    from datetime import datetime

    current_date = datetime.now().strftime("%A, %B %d, %Y")
    return f"Today's date is {current_date}."


# Backward compatibility alias (deprecated)
def get_system_prompt_with_date() -> str:
    """Deprecated: Use get_static_system_prompt() + get_date_context() instead."""
    return get_static_system_prompt()


router = APIRouter(prefix="/chat", tags=["chat"])
llm_service = get_llm_service()

# Context management and summarization services
context_manager = get_context_manager()
tool_summarizer = get_tool_summarizer(llm_service)

# ReAct loop configuration
from app.config import settings as _settings

MAX_TOOL_ITERATIONS = (
    _settings.coordinator_max_tool_iterations
)  # Pattern: N tool calls + 1 text response
# Simple: 1-2 tools + response = 2-3 iterations
# Medium: 3-5 tools + response = 4-6 iterations
# Complex: 6-10 tools + response = 7-11 iterations
# Very Complex: 15-29 tools + response = 16-30 iterations
# Prevents infinite loops while allowing very complex workflows


async def _background_title_update(conversation_id: str):
    """
    Background task to potentially update conversation title.

    Triggers title generation at:
    - 2 messages: Initial title after first user/assistant exchange
    - 10 messages: Refined title with fuller context
    """
    try:
        logger.info(f"[TITLE] Starting title check for conversation {conversation_id}")
        async with get_db_session() as db:
            # Get message count
            message_count = await get_conversation_message_count(db, conversation_id)
            logger.info(
                f"[TITLE] Conversation {conversation_id} has {message_count} messages"
            )

            # Only trigger at 2 or 10 messages
            if message_count not in [2, 10]:
                logger.info(
                    f"[TITLE] Skipping - message count {message_count} not in [2, 10]"
                )
                return

            # Get recent messages for context
            messages = await get_conversation_messages_for_title(
                db, conversation_id, limit=10
            )
            logger.info(
                f"[TITLE] Retrieved {len(messages)} messages for title generation"
            )

            # Generate and update title
            new_title = await maybe_generate_title(
                conversation_id=conversation_id,
                message_count=message_count,
                messages=messages,
            )

            if new_title:
                logger.info(
                    f"[TITLE] Updated conversation {conversation_id}: {new_title}"
                )
            else:
                logger.warning(
                    f"[TITLE] Title generation returned None for conversation {conversation_id}"
                )

    except Exception as e:
        logger.exception(f"[TITLE] Background title generation failed: {e}")


class MessageAttachment(BaseModel):
    """Attachment reference sent alongside a message."""

    id: str
    filename: str
    mime_type: Optional[str] = None


class Message(BaseModel):
    """Chat message model."""

    role: str
    content: str
    attachment_ids: Optional[List[str]] = None
    attachments: Optional[List[MessageAttachment]] = None


class ChatRequest(BaseModel):
    """Chat completion request."""

    messages: list[Message]
    model: Optional[str] = None
    temperature: float = 0.3  # Lower for deterministic tool calling
    max_tokens: int = 4096
    stream: bool = True
    user_id: Optional[str] = None  # User ID for memory personalization
    conversation_id: Optional[str] = (
        None  # Existing conversation ID (creates new if None)
    )
    enable_memory: bool = True  # Enable memory context and extraction
    connection_id: Optional[str] = (
        None  # Google Cloud connection ID (uses default if None)
    )
    enable_reasoning: bool = (
        False  # Enable reasoning mode (capability-gated per model profile)
    )
    reasoning_level: Optional[str] = (
        None  # "default"|"none"|"low"|"medium"|"high"|"xhigh"
    )
    # Nano Banana image generation
    use_nano_banana: bool = False  # When true, route to ImageService instead of Grok
    image_resolution: Optional[str] = "2K"  # 1080p, 2K, or 4K
    image_aspect_ratio: Optional[str] = "16:9"  # 1:1, 16:9, 9:16, 4:3, 3:4
    num_images: int = 1  # Number of images to generate (1-4)
    attached_images: Optional[List[str]] = (
        None  # Base64-encoded images for editing (Nano Banana)
    )
    manual_skill_names: Optional[List[str]] = None
    # Research modes (mutually exclusive)
    use_light_research: bool = False  # Fast 4-agent research (~45s, ~$0.01)
    use_deep_research: bool = False  # Backward compat: maps to light_research
    use_deep_research_v2: bool = (
        False  # Premium deep research with 4 agents + cross-pollination
    )
    # Veo 3.1 video generation
    use_veo: bool = False  # When true, route to VideoService instead of Grok
    video_resolution: Optional[str] = (
        "1080p"  # 720p or 1080p (1080p is highest quality)
    )
    video_aspect_ratio: Optional[str] = "16:9"  # 16:9 or 9:16
    video_duration: int = 8  # 4, 6, or 8 seconds
    video_negative_prompt: Optional[str] = None  # What not to include
    use_fast_video_model: bool = False  # Use Veo 3.1 Fast for quicker generation
    # Sora 2 video generation
    use_sora2: bool = False  # Route to Sora 2 video generation
    sora_size: Optional[str] = "1920x1080"  # Best quality: 1920x1080 (1080p)
    sora_seconds: int = 10  # Video length in seconds
    sora_use_pro: bool = False  # Use sora-2 (faster, ~$3/video vs $5 for pro)
    # Web search provider selection
    internet_provider: Optional[str] = None  # "firecrawl" | "brave"


def resolve_attachment_content(
    attachment_ids: List[str],
    user_id: Optional[str] = None,
) -> str:
    """Look up uploaded file IDs and return formatted content blocks.

    Returns a clearly delimited attachment-context block that keeps attachment
    metadata distinct from extracted file content while preserving prompt-side
    compatibility with the existing coordinator flow.
    """
    from app.routers.uploads import _file_storage

    parts: list[str] = []
    for file_id in attachment_ids:
        entry = _file_storage.get(file_id)
        if not entry:
            logger.warning(f"[ATTACHMENT] File {file_id} not found in upload registry")
            continue
        if user_id and entry.get("user_id") != user_id:
            logger.warning(f"[ATTACHMENT] File {file_id} belongs to another user")
            continue
        resp = entry.get("response", {})
        filename = resp.get("original_filename") or resp.get("filename", "unknown")
        mime_type = resp.get("mime_type") or entry.get("mime_type") or "unknown"
        text_content = (
            entry.get("text_content")
            or resp.get("text_content")
            or resp.get("preview_text")
            or "[Unable to extract content]"
        )
        parts.append(
            f"\n\n---\n"
            f"**Attached File: {filename}**\n"
            f"MIME Type: {mime_type}\n"
            f"Attachment content:\n```\n{text_content}\n```"
        )

    return "".join(parts)


def build_tool_turn_assistant_msg(
    tool_calls_list: list[dict],
    iter_reasoning_text: str,
    iter_reasoning_details: list[dict],
) -> dict:
    """Build one assistant message for a tool-turn iteration.

    Combines all tool_calls into a single message and attaches
    provider reasoning using docs-aligned fields only.

    Applies a strict downgrade strategy for replay safety:
      1. Sanitize structured details (only keep entries with non-whitespace text)
      2. If safe structured details survive → attach as reasoning_details
      3. Otherwise collapse to plain reasoning text or omit entirely
    """
    from app.services.models.adapters.openrouter_chat import (
        _sanitize_reasoning_details,
    )

    assistant_msg: dict = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["function"]["name"],
                    "arguments": tc["function"]["arguments"],
                },
            }
            for tc in tool_calls_list
        ],
    }

    # --- Strict downgrade: structured details → plain text → omit ---
    safe_details = _sanitize_reasoning_details(iter_reasoning_details)
    if safe_details:
        assistant_msg["reasoning_details"] = safe_details
    else:
        # Collapse: try accumulated plain text, then extract from details
        plain = (iter_reasoning_text or "").strip()
        if not plain and iter_reasoning_details:
            # Salvage readable text from entries that didn't survive sanitization
            parts = []
            for entry in iter_reasoning_details:
                for key in ("text", "summary", "content"):
                    val = entry.get(key)
                    if isinstance(val, str) and val.strip():
                        parts.append(val.strip())
            plain = " ".join(parts)
        if plain:
            assistant_msg["reasoning"] = plain
    return assistant_msg


async def stream_with_tool_calling(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
    memory_manager=None,
    conv_id=None,
    user_id: Optional[str] = None,
    connection_id: Optional[str] = None,
    enable_reasoning: bool = False,
    reasoning_level: Optional[str] = None,
    request_context: Optional[ChatRequestContext] = None,
    # --- LOBSTER3-002: per-turn trace linkage ---
    user_message_id: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """Stream response with intelligent tool routing via meta-router and ReAct loop."""
    # Resolve model profile and build runtime config via catalog
    from app.services.models import get_model_catalog
    from app.services.models.adapters import get_openrouter_adapter
    from app.services.models.resilience import (
        stream_with_resilience,
        ResilienceOutcome,
    )

    catalog = get_model_catalog()
    runtime_config = catalog.build_runtime_config(
        model, reasoning_enabled=enable_reasoning, reasoning_level=reasoning_level
    )
    adapter = get_openrouter_adapter()

    # Phase 2: Enable fallback for interactive chat path only
    if settings.coordinator_fallback_enabled:
        runtime_config.allow_fallbacks = True
        runtime_config.fallback_mode = "safe"
        runtime_config.fallback_target_model = catalog.get_default_profile().model_id

    # Track resilience outcome across iterations
    resilience_outcome: ResilienceOutcome | None = None

    logger.info(
        f"[MODEL] Resolved: requested={model or '(default)'} "
        f"→ effective={runtime_config.effective_chat_model} "
        f"(tier={runtime_config.selected_profile.tier})"
    )

    # Track complete assistant response for saving to database
    complete_assistant_response = ""
    # Trace ID for interactive reasoning traces
    trace_id = generate_trace_id() if TRACE_ENABLED else ""
    persisted_trace = create_execution_trace(trace_id) if trace_id else None
    # Track search images for saving to database
    collected_search_images = []
    # Track token usage across all iterations
    total_prompt_tokens = 0
    total_completion_tokens = 0
    served_model: Optional[str] = None  # Actual model from OpenRouter provider metadata
    iteration = -1

    try:
        # PERFORMANCE: Start timing
        request_start = time.time()

        def log_timing(step: str):
            elapsed = time.time() - request_start
            msg = f"[TIMER] [{elapsed:.3f}s] {step}"
            logger.debug(msg)

        def emit_persisted_trace(
            event_name: str, data: Dict[str, Any]
        ) -> Optional[str]:
            if not trace_id:
                return None

            timestamp = datetime.now(timezone.utc).isoformat()
            record_trace_event(
                persisted_trace,
                event_name,
                data,
                timestamp=timestamp,
            )
            return emit_trace(
                event_name,
                trace_id,
                data,
                timestamp=timestamp,
            )

        log_timing("Request received")

        # Get current query and conversation history
        user_query = messages[-1]["content"] if messages else ""
        user_query_lower = user_query.lower()
        conversation_history = messages[:-1]  # All messages except current query
        browser_control_requested = "[browser control mode]" in user_query_lower
        browser_control_executed = False
        last_browser_evidence: Optional[Dict[str, Any]] = None
        last_tool_result_preview = ""
        content_seq = 0

        def emit_content_chunk(content: str) -> str:
            nonlocal content_seq
            content_seq += 1
            return f"data: {json.dumps({'type': 'content', 'content': content, 'seq': content_seq})}\n\n"

        async def refresh_title_after_stream(conversation_id) -> None:
            try:
                async with get_db_session() as db:
                    message_count = await get_conversation_message_count(
                        db, conversation_id
                    )
                    logger.info(
                        f"[TITLE] Conversation {conversation_id} has {message_count} messages"
                    )

                    if message_count not in [2, 10]:
                        logger.debug(
                            f"[TITLE] Skipping - message count {message_count} not in [2, 10]"
                        )
                        return

                    messages_for_title = await get_conversation_messages_for_title(
                        db, conversation_id, limit=10
                    )
                    logger.info(
                        f"[TITLE] Generating title for {message_count} messages"
                    )
                    await maybe_generate_title(
                        conversation_id=conversation_id,
                        message_count=message_count,
                        messages=messages_for_title,
                    )
            except Exception as title_error:
                logger.error(f"[TITLE] Title generation failed: {title_error}")

        async def persist_assistant_response(
            content: str,
            *,
            interrupted: bool = False,
            interruption_reason: Optional[str] = None,
        ) -> Optional[str]:
            if not (memory_manager and conv_id and content):
                return None

            try:
                async with get_db_session() as db:
                    # Always include model so AGNOSTIC-205 model-switch
                    # detection can compare across turns.
                    message_metadata: Dict[str, Any] = {
                        "model": runtime_config.effective_chat_model,
                    }
                    if collected_search_images:
                        message_metadata["searchImages"] = collected_search_images
                        logger.info(
                            f"[MEMORY] Saving {len(collected_search_images)} search images with response"
                        )

                    if persisted_trace and persisted_trace.get("steps"):
                        message_metadata["trace"] = persisted_trace

                    if interrupted:
                        message_metadata["streamInterrupted"] = True
                        if interruption_reason:
                            message_metadata["streamInterruptionReason"] = (
                                interruption_reason
                            )

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=content,
                        metadata=message_metadata,
                    )
                    logger.info(
                        f"[MEMORY] Stored assistant response ({len(content)} chars)"
                    )

                    if interrupted:
                        return None
                    asyncio.create_task(refresh_title_after_stream(conv_id))
            except Exception as e:
                logger.error(f"[MEMORY] Failed to store assistant message: {e}")

            return None

        log_timing("Starting tool preparation")

        # Use meta-router to intelligently select tools (NOW CACHED!)
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query, conversation_history
        )

        log_timing(f"Tools loaded ({len(tools_to_use)} tools) - CACHED")

        # Log which tools are available
        logger.debug(f"\n{'=' * 80}")
        logger.debug(f"[TOOLS] AVAILABLE FOR THIS QUERY:")
        logger.debug(f"{'=' * 80}")
        if tools_to_use:
            for i, tool in enumerate(tools_to_use, 1):
                tool_name = tool.get("function", {}).get("name", "Unknown")
                logger.debug(f"   {i}. {tool_name}")
        else:
            logger.debug("   [WARNING] NO TOOLS AVAILABLE")
        logger.debug(f"{'=' * 80}\n")

        logger.info(
            f"[START] Starting ReAct loop | Tools: {len(tools_to_use)} | tool_choice: {tool_choice_param}"
        )

        # Emit initial status
        yield emit_status("analyzing", "Understanding your request...")

        # ReAct loop: Allow multiple rounds of tool calling
        iteration = -1
        for iteration in range(MAX_TOOL_ITERATIONS):
            logger.debug(f"\n{'=' * 80}")
            logger.debug(f"[REACT] ITERATION {iteration + 1}/{MAX_TOOL_ITERATIONS}")
            logger.debug(f"{'=' * 80}")
            logger.info(f"[REACT] Iteration {iteration + 1}/{MAX_TOOL_ITERATIONS}")

            # Trace: emit step_start
            try:
                if sse := emit_persisted_trace("step_start", {"step": iteration + 1}):
                    yield sse
                if sse := emit_persisted_trace(
                    "reasoning",
                    {
                        "step": iteration + 1,
                        "text": build_reasoning_intro(user_query, iteration + 1),
                        "is_partial": False,
                    },
                ):
                    yield sse
            except Exception as e:
                logger.warning(f"[TRACE] step_start emission failed: {e}")

            # Track tool calls for this iteration
            tool_call_buffer = {}
            chunk_count = 0
            content_count = 0
            has_provider_reasoning = False
            iter_reasoning_text = ""
            iter_reasoning_details = []
            iter_reasoning_opaque = None

            # Determine tool_choice for this iteration
            if iteration == 0:
                # First iteration: Use meta-router decision
                current_tool_choice = tool_choice_param
                logger.debug(
                    f"[CONFIG] Using meta-router decision: tool_choice={current_tool_choice}"
                )
            else:
                # Subsequent iterations: Let LLM decide
                current_tool_choice = "auto"
                logger.debug(
                    f"[CONFIG] Letting LLM decide: tool_choice={current_tool_choice}"
                )
                # Emit thinking status for subsequent iterations
                yield emit_status("thinking", "Considering next steps...")

            logger.debug(f"[CONFIG] Available tools: {len(tools_to_use)}")
            logger.info(
                f"[REACT] Streaming with tools={len(tools_to_use)}, tool_choice={current_tool_choice}"
            )

            log_timing("Starting LLM request to OpenRouter")

            # Apply context window management BEFORE sending to LLM
            if context_manager.should_prune(messages):
                before_stats = context_manager.get_context_stats(messages)
                messages = context_manager.apply_sliding_window(messages)
                after_stats = context_manager.get_context_stats(messages)

                tokens_saved_this_prune = (
                    before_stats["total_tokens"] - after_stats["total_tokens"]
                )

                logger.info(
                    f"[CONTEXT] Pruned: {before_stats['message_count']} → {after_stats['message_count']} messages, "
                    f"{before_stats['total_tokens']} → {after_stats['total_tokens']} tokens "
                    f"({tokens_saved_this_prune} tokens saved)"
                )
                logger.debug(
                    f"[CONTEXT] Context pruned: {before_stats['message_count']} → {after_stats['message_count']} messages"
                )

                # Update conversation metrics in database
                if conv_id and user_id:
                    try:
                        async with get_db_session() as db:
                            from sqlalchemy import update
                            from app.models.memory import Conversation

                            stmt = (
                                update(Conversation)
                                .where(
                                    Conversation.id == UUID(conv_id),
                                    Conversation.user_id == user_id,
                                )
                                .values(
                                    tokens_saved=Conversation.tokens_saved
                                    + tokens_saved_this_prune,
                                    context_pruned_count=Conversation.context_pruned_count
                                    + 1,
                                )
                            )
                            await db.execute(stmt)
                            await db.commit()
                            logger.info(
                                f"[CONTEXT] Updated conversation {conv_id}: +{tokens_saved_this_prune} tokens saved"
                            )
                    except Exception as e:
                        logger.error(
                            f"[CONTEXT] Failed to update conversation metrics: {e}"
                        )

            # Stream LLM completion via resilient adapter wrapper
            finish_reason = None
            first_chunk_received = False
            adapter_start = time.time()
            preflight_ms = (adapter_start - request_start) * 1000
            logger.info(f"[PERF] preflight_to_adapter_ms: {preflight_ms:.1f}ms")
            resilient_stream, resilience_outcome = await stream_with_resilience(
                adapter=adapter,
                messages=messages,
                runtime_config=runtime_config,
                catalog=catalog,
                tools=tools_to_use if tools_to_use else None,
                tool_choice=current_tool_choice,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            async for chunk in resilient_stream:
                chunk_count += 1

                # Log first token time (CRITICAL METRIC)
                if not first_chunk_received:
                    first_token_ms = (time.time() - adapter_start) * 1000
                    send_to_first_ms = (time.time() - request_start) * 1000
                    log_timing("[FIRST_TOKEN] RECEIVED from OpenRouter")
                    logger.info(
                        f"[PERF] First token via adapter: {first_token_ms:.1f}ms"
                    )
                    logger.info(
                        f"[PERF] send_to_first_token_ms: {send_to_first_ms:.1f}ms model={runtime_config.effective_chat_model}"
                    )
                    first_chunk_received = True

                if chunk_count <= 3:
                    logger.info(
                        f"[CHUNK] Chunk #{chunk_count} received from OpenRouter"
                    )

                finish_reason = chunk.finish_reason

                # Debug: Log chunk structure on final chunks
                if finish_reason:
                    logger.debug(
                        f"[CHUNK_DEBUG] Final normalized chunk: finish_reason={finish_reason}"
                    )
                    logger.debug(f"[CHUNK_DEBUG] Usage: {chunk.usage}")
                    logger.debug(
                        f"[CHUNK_DEBUG] Provider metadata: {chunk.provider_metadata}"
                    )

                # Provider model verification: detect OpenRouter rerouting
                if chunk.provider_metadata:
                    xor = chunk.provider_metadata.get("x_openrouter") or {}
                    _served = None
                    if hasattr(xor, "model"):
                        _served = xor.model
                    elif isinstance(xor, dict):
                        _served = xor.get("model")
                    if _served:
                        served_model = _served
                        if _served != runtime_config.effective_chat_model:
                            logger.warning(
                                f"[MODEL_VERIFY] Requested={runtime_config.effective_chat_model} "
                                f"but OpenRouter served={_served}"
                            )

                # Capture usage from final chunk (normalized dict access)
                if chunk.usage:
                    total_prompt_tokens += chunk.usage.get("prompt_tokens", 0)
                    total_completion_tokens += chunk.usage.get("completion_tokens", 0)
                    logger.info(
                        f"[USAGE] model={runtime_config.effective_chat_model} "
                        f"prompt={chunk.usage.get('prompt_tokens', 0)}, "
                        f"completion={chunk.usage.get('completion_tokens', 0)}"
                    )

                # Emit provider reasoning via trace pipeline
                if chunk.reasoning_text:
                    has_provider_reasoning = True
                    try:
                        if sse := emit_persisted_trace(
                            "provider_reasoning",
                            {
                                "step": iteration + 1,
                                "text": chunk.reasoning_text,
                                "is_partial": True,
                            },
                        ):
                            yield sse
                    except Exception as e:
                        logger.warning(
                            f"[TRACE] provider_reasoning emission failed: {e}"
                        )

                if chunk.reasoning_details:
                    has_provider_reasoning = True
                    try:
                        if sse := emit_persisted_trace(
                            "provider_reasoning",
                            {
                                "step": iteration + 1,
                                "details": chunk.reasoning_details,
                                "is_partial": True,
                            },
                        ):
                            yield sse
                    except Exception as e:
                        logger.warning(
                            f"[TRACE] provider_reasoning details emission failed: {e}"
                        )

                if chunk.reasoning_opaque:
                    has_provider_reasoning = True
                    if iter_reasoning_opaque is None:
                        iter_reasoning_opaque = chunk.reasoning_opaque
                    try:
                        if sse := emit_persisted_trace(
                            "provider_reasoning",
                            {
                                "step": iteration + 1,
                                "has_opaque": True,
                                "is_partial": True,
                            },
                        ):
                            yield sse
                    except Exception as e:
                        logger.warning(
                            f"[TRACE] provider_reasoning opaque emission failed: {e}"
                        )

                # Accumulate reasoning for tool-turn preservation
                if chunk.reasoning_text and chunk.reasoning_text.strip():
                    iter_reasoning_text += chunk.reasoning_text
                if chunk.reasoning_details:
                    iter_reasoning_details.extend(chunk.reasoning_details)

                # Handle tool calls (accumulate in buffer) — normalized dict access
                if chunk.tool_call_deltas:
                    for tc_delta in chunk.tool_call_deltas:
                        index = tc_delta["index"]
                        if index not in tool_call_buffer:
                            tool_call_buffer[index] = {
                                "id": "",
                                "function": {"name": "", "arguments": ""},
                            }

                        # Accumulate tool call data
                        if tc_delta.get("id"):
                            tool_call_buffer[index]["id"] = tc_delta["id"]
                        func = tc_delta.get("function")
                        if func:
                            if func.get("name"):
                                tool_call_buffer[index]["function"]["name"] = func[
                                    "name"
                                ]
                            if func.get("arguments"):
                                tool_call_buffer[index]["function"]["arguments"] += (
                                    func["arguments"]
                                )

                # Handle regular content (stream to user)
                elif chunk.content_delta:
                    content_count += 1
                    if content_count == 1:
                        logger.debug(f"\n[RESPONSE] MODEL GENERATING RESPONSE...")
                        # Emit generating status on first content chunk
                        yield emit_status("generating", "Writing response...")
                    if content_count <= 5:
                        logger.info(
                            f"[CONTENT] Content #{content_count}: {chunk.content_delta[:30]}..."
                        )
                    # Accumulate complete response
                    complete_assistant_response += chunk.content_delta
                    yield emit_content_chunk(chunk.content_delta)

                # Check finish reason
                if finish_reason == "tool_calls":
                    logger.debug(f"\n{'=' * 80}")
                    logger.debug(
                        f"[TOOL_CALL] MODEL REQUESTED {len(tool_call_buffer)} TOOL CALL(S)"
                    )
                    logger.debug(f"{'=' * 80}")
                    logger.info(
                        f"[REACT] Tool calls requested: {len(tool_call_buffer)} tools"
                    )

                    # Convert buffer to list of tool calls (sorted by index)
                    tool_calls_list = [
                        tool_call_buffer[i] for i in sorted(tool_call_buffer.keys())
                    ]

                    # Log all tool calls first
                    for index, tool_call in enumerate(tool_calls_list):
                        function_name = tool_call["function"]["name"]
                        arguments_str = tool_call["function"]["arguments"]

                        logger.debug(f"\n[TOOL_CALL] #{index + 1}:")
                        logger.debug(f"   Function: {function_name}")
                        try:
                            args_dict = json.loads(arguments_str)
                            logger.debug(f"   Arguments:")
                            for key, value in args_dict.items():
                                val_str = str(value)
                                if len(val_str) > 100:
                                    val_str = val_str[:100] + "..."
                                logger.debug(f"      {key}: {val_str}")
                        except (json.JSONDecodeError, ValueError):
                            logger.debug(f"   Arguments: {arguments_str[:200]}")

                    # Analyze dependencies for parallel execution
                    dependencies = analyze_tool_dependencies(tool_calls_list)

                    # Emit tool_call status with tool names
                    if len(tool_calls_list) == 1:
                        tool_name = tool_calls_list[0]["function"]["name"]
                        display_name = get_tool_display_name(tool_name)
                        yield emit_status("tool_call", f"Using {display_name}...")
                    else:
                        tool_names = [
                            get_tool_display_name(tc["function"]["name"])
                            for tc in tool_calls_list
                        ]
                        yield emit_status(
                            "tool_call",
                            f"Using {len(tool_names)} tools: {', '.join(tool_names[:3])}{'...' if len(tool_names) > 3 else ''}",
                        )

                    # Trace: assign call IDs and emit tool_start for each tool
                    trace_call_ids = {}
                    parallel_group = (
                        f"pg_{uuid.uuid4().hex[:6]}"
                        if len(tool_calls_list) > 1 and dependencies["parallel_safe"]
                        else None
                    )
                    trace_display_names = []
                    trace_input_summaries = []
                    for tc in tool_calls_list:
                        fn = tc["function"]["name"]
                        call_id = generate_call_id()
                        trace_call_ids[tc["id"]] = call_id
                        try:
                            args = json.loads(tc["function"]["arguments"])
                        except (json.JSONDecodeError, ValueError):
                            args = {}
                        display_name = get_tool_display_name(fn)
                        input_summary = summarize_tool_input(fn, args)
                        trace_display_names.append(display_name)
                        trace_input_summaries.append(input_summary)
                        try:
                            if sse := emit_persisted_trace(
                                "tool_start",
                                {
                                    "step": iteration + 1,
                                    "call_id": call_id,
                                    "tool_name": fn,
                                    "display_name": display_name,
                                    "category": get_tool_category(fn),
                                    "input_summary": input_summary,
                                    "input_full": args,
                                    "parallel_group": parallel_group,
                                },
                            ):
                                yield sse
                        except Exception as e:
                            logger.warning(f"[TRACE] tool_start emission failed: {e}")
                    try:
                        if sse := emit_persisted_trace(
                            "reasoning",
                            {
                                "step": iteration + 1,
                                "text": build_tool_rationale(
                                    trace_display_names, trace_input_summaries
                                ),
                                "is_partial": True,
                            },
                        ):
                            yield sse
                    except Exception as e:
                        logger.warning(
                            f"[TRACE] reasoning(tool_choice) emission failed: {e}"
                        )

                    # Execute tools (parallel if safe, sequential otherwise)
                    execution_start = time.time()

                    if len(tool_calls_list) > 1 and dependencies["parallel_safe"]:
                        logger.debug(
                            f"\n[PARALLEL] Executing {len(tool_calls_list)} tools in PARALLEL"
                        )
                        logger.info(
                            f"[PARALLEL] Parallel execution of {len(tool_calls_list)} tools"
                        )

                        # Execute all tools in parallel
                        _trace_conv_id = UUID(conv_id) if conv_id else None
                        results = await execute_tools_parallel(
                            tool_calls_list,
                            user_query=user_query,
                            user_id=user_id,
                            connection_id=connection_id,
                            request_context=request_context,
                            source="coordinator",
                            conversation_id=_trace_conv_id,
                            iteration=iteration,
                            user_message_id=user_message_id,
                        )
                    else:
                        if len(tool_calls_list) > 1:
                            logger.debug(
                                f"\n[SEQUENTIAL] Executing {len(tool_calls_list)} tools SEQUENTIALLY (dependencies detected)"
                            )
                            logger.info(
                                f"[SEQUENTIAL] Sequential execution due to dependencies"
                            )
                        else:
                            logger.debug(f"\n[SEQUENTIAL] Executing single tool")

                        # Execute tools sequentially
                        results = []
                        for tool_call in tool_calls_list:
                            function_name = tool_call["function"]["name"]
                            try:
                                arguments = json.loads(
                                    tool_call["function"]["arguments"]
                                )

                                # Skills V2: Intercept read_skill tool
                                if function_name == "read_skill" and request_context:
                                    skill_name = arguments.get("skill_name", "")
                                    result = await handle_read_skill(
                                        skill_name, request_context
                                    )
                                else:
                                    _trace_conv_id = UUID(conv_id) if conv_id else None
                                    result = await execute_tool_call(
                                        function_name,
                                        arguments,
                                        user_query=user_query,
                                        user_id=user_id,
                                        connection_id=connection_id,
                                        request_context=request_context,
                                        source="coordinator",
                                        conversation_id=_trace_conv_id,
                                        iteration=iteration,
                                        tool_call_id=tool_call.get("id"),
                                        user_message_id=user_message_id,
                                    )
                                results.append(result)
                            except json.JSONDecodeError as e:
                                logger.error(
                                    f"[REACT] Failed to parse tool arguments: {e}"
                                )
                                logger.warning(
                                    "[TOOL_FAILURE] type=malformed_arguments model_attributable=True "
                                    "model=%s iteration=%d tool=%s error=%s",
                                    runtime_config.effective_chat_model,
                                    iteration + 1,
                                    function_name,
                                    str(e)[:200],
                                )
                                results.append(
                                    {
                                        "success": False,
                                        "content": f"JSON parsing error: {str(e)}",
                                        "_failure_type": "malformed_arguments",
                                        "_model_attributable": True,
                                    }
                                )
                            except Exception as e:
                                logger.error(f"[REACT] Tool execution error: {e}")
                                logger.warning(
                                    "[TOOL_FAILURE] type=execution_error model_attributable=False "
                                    "model=%s iteration=%d tool=%s error=%s",
                                    runtime_config.effective_chat_model,
                                    iteration + 1,
                                    function_name,
                                    str(e)[:200],
                                )
                                results.append(
                                    {
                                        "success": False,
                                        "content": f"Error executing {function_name}: {str(e)}",
                                        "_failure_type": "execution_error",
                                        "_model_attributable": False,
                                    }
                                )

                    execution_duration = time.time() - execution_start

                    yield emit_status("processing", "Analyzing results...")

                    # Trace: emit tool_complete / tool_error for each result
                    trace_output_summaries = []
                    for tc, result in zip(tool_calls_list, results):
                        fn = tc["function"]["name"]
                        call_id = trace_call_ids.get(tc["id"], "")
                        per_tool_ms = int(
                            execution_duration * 1000 / max(len(tool_calls_list), 1)
                        )
                        is_error = not result.get("success", True)
                        try:
                            if is_error:
                                trace_output_summaries.append(
                                    f"{get_tool_display_name(fn)} error: {str(result.get('content', 'Unknown error'))[:120]}"
                                )
                                if sse := emit_persisted_trace(
                                    "tool_error",
                                    {
                                        "call_id": call_id,
                                        "tool_name": fn,
                                        "display_name": get_tool_display_name(fn),
                                        "error": str(
                                            result.get("content", "Unknown error")
                                        )[:500],
                                        "error_type": "tool_failure",
                                        "failure_type": result.get(
                                            "_failure_type", "unknown"
                                        ),
                                        "model_attributable": result.get(
                                            "_model_attributable", False
                                        ),
                                        "duration_ms": per_tool_ms,
                                        "recoverable": False,
                                    },
                                ):
                                    yield sse
                            else:
                                try:
                                    parsed_result = (
                                        json.loads(result["content"])
                                        if isinstance(result.get("content"), str)
                                        else result
                                    )
                                except (json.JSONDecodeError, ValueError, TypeError):
                                    parsed_result = result.get("content", "")
                                output_summary = summarize_tool_output(parsed_result)
                                trace_output_summaries.append(
                                    f"{get_tool_display_name(fn)}: {summarize_reasoning_result(fn, parsed_result)}"
                                )
                                if sse := emit_persisted_trace(
                                    "tool_complete",
                                    {
                                        "call_id": call_id,
                                        "tool_name": fn,
                                        "display_name": get_tool_display_name(fn),
                                        "status": "success",
                                        "duration_ms": per_tool_ms,
                                        "output_summary": output_summary,
                                        "output_type": detect_output_type(
                                            parsed_result
                                        ),
                                    },
                                ):
                                    yield sse
                        except Exception as e:
                            logger.warning(
                                f"[TRACE] tool_complete/error emission failed: {e}"
                            )
                    try:
                        if sse := emit_persisted_trace(
                            "reasoning",
                            {
                                "step": iteration + 1,
                                "text": build_result_update(
                                    trace_output_summaries, has_more=True
                                ),
                                "is_partial": True,
                            },
                        ):
                            yield sse
                    except Exception as e:
                        logger.warning(
                            f"[TRACE] reasoning(update) emission failed: {e}"
                        )

                    # Log execution metrics
                    execution_mode = (
                        "PARALLEL"
                        if (len(tool_calls_list) > 1 and dependencies["parallel_safe"])
                        else "SEQUENTIAL"
                    )
                    logger.debug(
                        f"\n[METRICS] {execution_mode} execution completed in {execution_duration:.2f}s"
                    )
                    logger.info(
                        f"[METRICS] {execution_mode}: {len(tool_calls_list)} tools in {execution_duration:.2f}s"
                    )

                    # Record metrics for monitoring
                    is_parallel = (
                        len(tool_calls_list) > 1 and dependencies["parallel_safe"]
                    )
                    tool_metrics.log_execution(
                        tool_count=len(tool_calls_list),
                        is_parallel=is_parallel,
                        duration=execution_duration,
                    )

                    # Build one assistant message for the whole iteration's model output
                    assistant_msg = build_tool_turn_assistant_msg(
                        tool_calls_list, iter_reasoning_text, iter_reasoning_details
                    )
                    messages.append(assistant_msg)

                    # Process and append individual tool results
                    for index, (tool_call, result) in enumerate(
                        zip(tool_calls_list, results)
                    ):
                        function_name = tool_call["function"]["name"]

                        if function_name == "browser_control":
                            browser_control_executed = True
                            parsed_browser_evidence = _parse_browser_control_evidence(
                                result.get("content", "")
                            )
                            if parsed_browser_evidence:
                                last_browser_evidence = parsed_browser_evidence

                        # Log result
                        result_preview = (
                            result["content"][:200]
                            if len(result["content"]) > 200
                            else result["content"]
                        )
                        if result_preview:
                            last_tool_result_preview = result_preview
                        logger.debug(f"\n[RESULT] Tool #{index + 1}: {result_preview}")
                        if len(result["content"]) > 200:
                            logger.debug(
                                f"      ... (truncated, total length: {len(result['content'])} chars)"
                            )

                        # Emit search images via SSE if available (for frontend display)
                        if (
                            result.get("searchImages")
                            and len(result["searchImages"]) >= 2
                        ):
                            yield f"data: {json.dumps({'type': 'searchImages', 'searchImages': result['searchImages']})}\n\n"
                            logger.info(
                                f"[SSE] Emitted {len(result['searchImages'])} search images"
                            )
                            # Collect for saving to database
                            collected_search_images.extend(result["searchImages"])

                        # Process tool result through context launderer
                        from app.services.context_launderer import (
                            get_context_launderer,
                            ProcessingMode,
                        )

                        _cl = get_context_launderer()
                        tool_content = result["content"]
                        _was_summarized = False

                        # Try to parse JSON for richer tool-aware summaries;
                        # fall back to raw string so plain-text results are
                        # laundered too (not just JSON payloads).
                        if isinstance(result, dict) and result.get("success"):
                            llm_context_raw = result.get("llm_context_raw")
                            try:
                                result_data = (
                                    llm_context_raw
                                    if llm_context_raw is not None
                                    else (
                                        json.loads(tool_content)
                                        if isinstance(tool_content, str)
                                        else result
                                    )
                                )
                            except (json.JSONDecodeError, TypeError):
                                result_data = (
                                    llm_context_raw
                                    if llm_context_raw is not None
                                    else tool_content
                                )

                            laundered = await _cl.process_for_llm(
                                tool_name=function_name,
                                raw_result=result_data,
                                source_context="coordinator",
                            )
                            tool_content = laundered.content
                            _was_summarized = laundered.mode != ProcessingMode.RAW

                        # Update trace with launderer info
                        if _was_summarized and tool_call.get("id"):
                            try:
                                from app.services.learning.trace_emitter import (
                                    get_trace_id,
                                    update_trace_summarizer_fields,
                                )

                                _tid = get_trace_id(tool_call["id"])
                                if _tid:
                                    await update_trace_summarizer_fields(
                                        _tid,
                                        was_summarized=True,
                                        processing_mode=laundered.mode.value,
                                        processing_strategy=laundered.strategy,
                                        original_chars=laundered.original_size_chars,
                                        laundered_chars=laundered.laundered_size_chars,
                                    )
                            except Exception:
                                pass  # best-effort

                        # Add tool result message
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call["id"],
                                "content": tool_content,
                            }
                        )

                        logger.info(f"[REACT] Tool executed: {function_name}")

                    # Break inner loop to start next ReAct iteration
                    break

                elif finish_reason == "stop":
                    logger.debug(
                        f"\n[COMPLETE] MODEL FINISHED - Providing final answer"
                    )
                    logger.info(f"[REACT] LLM finished (no more tools needed)")
                    # LLM is done, will exit ReAct loop below
                    break
                elif finish_reason == "length":
                    logger.debug(f"\n[WARNING] MODEL HIT TOKEN LIMIT")
                    logger.warning(f"[REACT] LLM hit max_tokens limit")
                    break

            # Finalize provider reasoning for this iteration (after stream completes)
            if has_provider_reasoning:
                try:
                    if sse := emit_persisted_trace(
                        "provider_reasoning",
                        {"step": iteration + 1, "is_partial": False},
                    ):
                        yield sse
                except Exception as e:
                    logger.warning(f"[TRACE] provider_reasoning finalize failed: {e}")
                has_provider_reasoning = False

            # Check if we should exit ReAct loop
            if finish_reason == "stop":
                logger.debug(f"\n{'=' * 80}")
                logger.debug(
                    f"[SUCCESS] TASK COMPLETED in {iteration + 1} iteration(s)"
                )
                logger.debug(f"{'=' * 80}\n")
                logger.info(
                    f"[REACT] Task completed successfully in {iteration + 1} iterations"
                )
                try:
                    if sse := emit_persisted_trace(
                        "step_complete",
                        {"step": iteration + 1, "has_more": False},
                    ):
                        yield sse
                except Exception:
                    pass
                break
            elif finish_reason == "length":
                logger.warning(f"[REACT] Exiting loop: Hit token limit")
                try:
                    if sse := emit_persisted_trace(
                        "step_complete",
                        {"step": iteration + 1, "has_more": False},
                    ):
                        yield sse
                except Exception:
                    pass
                break
            elif finish_reason != "tool_calls":
                logger.info(f"[REACT] Exiting loop: finish_reason={finish_reason}")
                try:
                    if sse := emit_persisted_trace(
                        "step_complete",
                        {"step": iteration + 1, "has_more": False},
                    ):
                        yield sse
                except Exception:
                    pass
                break

            # More tools needed, continue to next iteration
            try:
                if sse := emit_persisted_trace(
                    "step_complete", {"step": iteration + 1, "has_more": True}
                ):
                    yield sse
            except Exception:
                pass
            logger.debug(f"\n{'=' * 80}")
            logger.debug(
                f"[CONTINUE] ITERATION {iteration + 1} COMPLETE - Continuing to iteration {iteration + 2}"
            )
            logger.debug(f"{'=' * 80}\n")

        # Postcondition guardrail: explicit [BROWSER CONTROL MODE] requests must execute browser_control.
        if browser_control_requested and not browser_control_executed:
            logger.warning(
                "[REACT] Browser control requested but not executed; forcing browser_control handoff"
            )
            forced_step = max(iteration + 2, 1)
            forced_call_id = generate_call_id()
            try:
                if sse := emit_persisted_trace("step_start", {"step": forced_step}):
                    yield sse
                if sse := emit_persisted_trace(
                    "reasoning",
                    {
                        "step": forced_step,
                        "text": "Switching to Browser Control to complete the requested browser task.",
                        "is_partial": False,
                    },
                ):
                    yield sse
                if sse := emit_persisted_trace(
                    "tool_start",
                    {
                        "step": forced_step,
                        "call_id": forced_call_id,
                        "tool_name": "browser_control",
                        "display_name": get_tool_display_name("browser_control"),
                        "category": get_tool_category("browser_control"),
                        "input_summary": summarize_tool_input(
                            "browser_control", {"task": user_query, "max_steps": 75}
                        ),
                        "input_full": {"task": user_query, "max_steps": 75},
                    },
                ):
                    yield sse
            except Exception:
                logger.warning("[TRACE] forced browser trace emission failed")
            yield emit_status("tool_call", "Using Browser Control...")
            _trace_conv_id = UUID(conv_id) if conv_id else None
            forced_execution_start = time.time()
            forced_browser_result = await execute_tool_call(
                "browser_control",
                {"task": user_query, "max_steps": 75},
                user_query=user_query,
                user_id=user_id,
                connection_id=connection_id,
                request_context=request_context,
                source="coordinator",
                conversation_id=_trace_conv_id,
                iteration=iteration + 1 if iteration >= 0 else 0,
                user_message_id=user_message_id,
            )
            forced_duration_ms = int((time.time() - forced_execution_start) * 1000)
            yield emit_status("processing", "Analyzing results...")
            forced_content_raw = forced_browser_result.get("content", "")
            parsed_browser_evidence = _parse_browser_control_evidence(
                forced_content_raw
            )
            if parsed_browser_evidence:
                last_browser_evidence = parsed_browser_evidence
                forced_content = _build_browser_evidence_report(parsed_browser_evidence)
            else:
                forced_content = forced_content_raw

            if not forced_content:
                forced_content = (
                    f"Browser task returned no content. "
                    f"Result: {forced_browser_result.get('error') or forced_browser_result.get('message') or forced_browser_result}"
                )
            try:
                if forced_browser_result.get("success", True):
                    if sse := emit_persisted_trace(
                        "tool_complete",
                        {
                            "call_id": forced_call_id,
                            "tool_name": "browser_control",
                            "display_name": get_tool_display_name("browser_control"),
                            "duration_ms": forced_duration_ms,
                            "output_summary": summarize_tool_output(forced_content),
                            "output_type": detect_output_type(forced_content),
                        },
                    ):
                        yield sse
                else:
                    if sse := emit_persisted_trace(
                        "tool_error",
                        {
                            "call_id": forced_call_id,
                            "tool_name": "browser_control",
                            "display_name": get_tool_display_name("browser_control"),
                            "error": str(
                                forced_browser_result.get("content")
                                or forced_browser_result.get("error")
                                or "Browser control failed"
                            )[:500],
                            "error_type": "tool_failure",
                            "duration_ms": forced_duration_ms,
                        },
                    ):
                        yield sse
                if sse := emit_persisted_trace(
                    "step_complete",
                    {"step": forced_step, "has_more": False},
                ):
                    yield sse
            except Exception:
                logger.warning(
                    "[TRACE] forced browser completion trace emission failed"
                )
            if forced_content:
                had_existing_content = bool(complete_assistant_response)
                complete_assistant_response += (
                    "\n\n" if had_existing_content else ""
                ) + forced_content
                streamed_content = (
                    "\n\n" + forced_content if had_existing_content else forced_content
                )
                yield emit_content_chunk(streamed_content)
            browser_control_executed = True

        # Check if we hit max iterations
        if iteration + 1 >= MAX_TOOL_ITERATIONS:
            logger.debug(f"\n[WARNING] REACHED MAX ITERATIONS ({MAX_TOOL_ITERATIONS})")
            logger.warning(
                f"[REACT] Reached MAX_TOOL_ITERATIONS ({MAX_TOOL_ITERATIONS})"
            )
            # Send informative warning to user
            warning_msg = (
                f"Note: Used all {MAX_TOOL_ITERATIONS} available tool iterations. "
                f"Task may be complete, but I couldn't provide my usual summary. "
                f"Please verify the results."
            )
            yield f"data: {json.dumps({'warning': warning_msg})}\n\n"
        else:
            logger.info(f"[REACT] Stream complete after {iteration + 1} iteration(s)")

        # Ensure the user always gets a textual outcome, even if the model only
        # emitted tool calls and never produced a final narrative response.
        if not complete_assistant_response:
            fallback_message = (
                "I completed tool execution but did not receive a final model summary."
            )
            if iteration + 1 >= MAX_TOOL_ITERATIONS:
                fallback_message += (
                    f" Reached max tool iterations ({MAX_TOOL_ITERATIONS})."
                )
            if last_tool_result_preview:
                fallback_message += f" Last tool output: {last_tool_result_preview}"

            complete_assistant_response = fallback_message
            yield emit_content_chunk(fallback_message)

        if browser_control_executed and last_browser_evidence:
            evidence_line = _build_browser_evidence_report(last_browser_evidence)
            if evidence_line not in complete_assistant_response:
                evidence_chunk = "\n\n" + evidence_line
                complete_assistant_response = (
                    complete_assistant_response.rstrip() + evidence_chunk
                )
                yield emit_content_chunk(evidence_chunk)

        # Save assistant's response to database (if memory enabled)
        if complete_assistant_response:
            title_sse = await persist_assistant_response(complete_assistant_response)
            if title_sse:
                yield title_sse

        # AGNOSTIC-205: Model-switch detection (backend debug only)
        # Check if the conversation previously used a different model
        if messages:
            for msg in reversed(messages):
                if msg.get("role") == "assistant" and isinstance(
                    msg.get("metadata"), dict
                ):
                    prev_model = msg["metadata"].get("model")
                    if prev_model and prev_model != runtime_config.effective_chat_model:
                        logger.warning(
                            "[CACHE] Model switch detected: %s -> %s (expect cache miss)",
                            prev_model,
                            runtime_config.effective_chat_model,
                        )
                    break

        # Send completion signal with usage stats
        done_event: Dict[str, Any] = {
            "type": "done",
            "reason": "completed",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": runtime_config.effective_chat_model,
        }
        if served_model and served_model != runtime_config.effective_chat_model:
            done_event["served_model"] = served_model
        if total_prompt_tokens > 0 or total_completion_tokens > 0:
            done_event["usage"] = {
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            }
            logger.info(
                f"[DONE] model={runtime_config.effective_chat_model} "
                f"usage: prompt={total_prompt_tokens}, completion={total_completion_tokens}"
            )
        # Phase 2: Enrich done event with resilience metadata
        if resilience_outcome is not None:
            if resilience_outcome.was_fallback:
                done_event["was_fallback"] = True
                done_event["fallback_reason"] = resilience_outcome.fallback_reason
                done_event["original_model"] = resilience_outcome.original_model
                done_event["fallback_model"] = resilience_outcome.fallback_model
            if resilience_outcome.was_retry:
                done_event["was_retry"] = True
                done_event["retry_count"] = resilience_outcome.retry_count
        # Phase 2: Emit fallback trace event
        if resilience_outcome is not None and resilience_outcome.was_fallback:
            if sse := emit_persisted_trace(
                "fallback",
                {
                    "step": iteration + 1,
                    "original_model": resilience_outcome.original_model,
                    "fallback_model": resilience_outcome.fallback_model,
                    "reason": resilience_outcome.fallback_reason,
                    "failures": [f.error_type for f in resilience_outcome.failures],
                },
            ):
                yield sse
        yield f"data: {json.dumps(done_event)}\n\n"

    except asyncio.CancelledError:
        logger.warning("[STREAM] Client disconnected before stream completed")
        interrupted_response = complete_assistant_response.strip()
        if not interrupted_response and last_tool_result_preview:
            interrupted_response = (
                "The response was interrupted before it finished. "
                f"Last tool output: {last_tool_result_preview}"
            )
        elif interrupted_response:
            interrupted_response = interrupted_response.rstrip() + (
                "\n\n[Response interrupted before completion.]"
            )

        if interrupted_response:
            await persist_assistant_response(
                interrupted_response,
                interrupted=True,
                interruption_reason="client_cancelled",
            )
        raise
    except Exception as e:
        logger.exception(f"[ERROR] Error in streaming: {e}")
        interrupted_response = complete_assistant_response.strip()
        if not interrupted_response and last_tool_result_preview:
            interrupted_response = (
                "The response ended early because of an internal error. "
                f"Last tool output: {last_tool_result_preview}"
            )
        elif interrupted_response:
            interrupted_response = interrupted_response.rstrip() + (
                "\n\n[Response interrupted by an internal error.]"
            )

        if interrupted_response:
            await persist_assistant_response(
                interrupted_response,
                interrupted=True,
                interruption_reason="internal_error",
            )
        error_data = json.dumps({"type": "error", "error": str(e)})
        yield f"data: {error_data}\n\n"
    finally:
        # LOBSTER3-001/007: Flush buffered traces, notify worker, clear correlation
        try:
            from app.services.learning.trace_emitter import (
                flush_traces,
                clear_correlation,
            )
            from app.services.learning.worker import diagnosis_worker

            flushed_ids = await flush_traces()
            for cid in flushed_ids:
                if cid is not None:
                    diagnosis_worker.notify(cid)
            if conv_id:
                clear_correlation(
                    UUID(conv_id) if isinstance(conv_id, str) else conv_id
                )
        except Exception:
            logger.exception("[TRACE] Error in conversation-end trace flush")


async def inject_memory_context(
    memory_manager: MemoryManager,
    conversation_id: str,
    current_query: str,
    messages: List[Dict[str, Any]],
    skill_context: str = "",
    user_message_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Inject memory context and skill context into conversation messages.

    Args:
        memory_manager: MemoryManager instance
        conversation_id: Current conversation ID
        current_query: User's current query
        messages: Existing messages list
        skill_context: Optional skill context from Skills V2 (active/available skills)
        user_message_id: Optional user message ID for persisting consulted_procedure_ids (LOBSTER3-002)

    Returns:
        Updated messages list with memory and skill context in system prompt
    """
    async with get_db_session() as db:
        # Get comprehensive context from all memory layers
        context = await memory_manager.get_context(
            db=db,
            conversation_id=conversation_id,
            query=current_query,
            max_messages=20,  # Last 20 messages for context
        )

        # LOBSTER3-002: Persist consulted procedure IDs on the triggering user message.
        # Stored per-message (not per-conversation) so 007 can map traces to the
        # correct consulted set deterministically, even across multi-turn backlogs.
        # Schema v1: {consulted_procedure_ids, consulted_at, consulted_schema_version}
        consulted_ids = [p["id"] for p in context.get("procedural", [])]
        if user_message_id:
            try:
                from datetime import datetime, timezone
                from sqlalchemy import text

                await db.execute(
                    text(
                        "UPDATE messages "
                        "SET metadata = COALESCE(metadata, '{}'::jsonb) "
                        "|| CAST(:new_meta AS jsonb) "
                        "WHERE id = :msg_id"
                    ),
                    {
                        "msg_id": user_message_id,
                        "new_meta": json.dumps(
                            {
                                "consulted_procedure_ids": consulted_ids,
                                "consulted_at": datetime.now(timezone.utc).isoformat(),
                                "consulted_schema_version": 1,
                            }
                        ),
                    },
                )
                await db.commit()
                logger.info(
                    f"[MEMORY] Persisted {len(consulted_ids)} consulted procedure IDs "
                    f"on message {user_message_id}"
                )
            except Exception as e:
                await db.rollback()
                logger.warning(
                    f"[MEMORY] Failed to persist consulted_procedure_ids: {e}"
                )

        # Format context for LLM
        memory_context = await memory_manager.format_context_for_llm(
            context,
            include_metadata=False,  # Don't clutter with metadata
        )

        # OPTIMIZATION: Add memory context as SEPARATE system message for better caching
        # (keeping system prompt static maximizes OpenRouter's automatic cache hits)
        has_memory = (
            memory_context and memory_context.strip() and len(memory_context) > 50
        )
        has_skills = skill_context and skill_context.strip()

        if has_memory or has_skills:
            # Find system prompt message index
            system_idx = next(
                (i for i, msg in enumerate(messages) if msg["role"] == "system"), None
            )

            # Build context message with date (date is dynamic, so it goes here not in system prompt)
            date_context = get_date_context()
            context_parts = [f"## Session Info\n{date_context}"]

            if has_memory:
                context_parts.append(f"## User Context\n{memory_context}")

            if has_skills:
                context_parts.append(skill_context)

            context_content = "\n\n".join(context_parts)

            if system_idx is not None:
                # Insert memory context as separate system message AFTER main system prompt
                messages.insert(
                    system_idx + 1, {"role": "system", "content": context_content}
                )
                logger.info(
                    f"[MEMORY] Added separate context message: {context.get('total_items', 0)} items, skills={has_skills}"
                )
            else:
                # No system prompt exists, create both (static prompt for caching + dynamic context)
                messages.insert(
                    0, {"role": "system", "content": get_static_system_prompt()}
                )
                messages.insert(1, {"role": "system", "content": context_content})
                logger.info(
                    f"[MEMORY] Created system prompt with separate context: {context.get('total_items', 0)} items, skills={has_skills}"
                )
        else:
            logger.info("[MEMORY] No significant memory context to inject")

    return messages


@router.post("/completions")
async def create_completion(request: ChatRequest, background_tasks: BackgroundTasks):
    """Create a chat completion with autonomous tool calling support and memory integration."""
    logger.info(
        f"[TARGET] POST handler called in chat.py with {len(request.messages)} messages"
    )
    logger.info(
        f"[REASONING] Reasoning mode: {'ENABLED' if request.enable_reasoning else 'DISABLED'}"
    )

    # ROUTE 1: Nano Banana Image Generation (bypass Grok entirely)
    if request.use_nano_banana:
        logger.info(
            f"[NANO_BANANA] Routing to image generation (resolution: {request.image_resolution}, aspect: {request.image_aspect_ratio})"
        )

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Persistence for Nano Banana (ALWAYS persist when user_id provided)
        nb_memory_manager = None
        nb_conv_id = None

        if request.user_id:
            try:
                nb_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[NANO_BANANA] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Image: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Image: {user_prompt}"
                            )
                            nb_conv_id = await nb_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="image",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[NANO_BANANA] Created conversation with client ID {nb_conv_id}"
                            )
                        except Exception:
                            nb_conv_id = request.conversation_id
                            logger.info(
                                f"[NANO_BANANA] Using existing conversation {nb_conv_id}"
                            )
                    else:
                        # Create new image conversation
                        title = (
                            f"Image: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Image: {user_prompt}"
                        )
                        nb_conv_id = await nb_memory_manager.create_conversation(
                            db, title=title, conversation_type="image"
                        )
                        logger.info(
                            f"[NANO_BANANA] Created new image conversation {nb_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await nb_memory_manager.add_message(
                        db,
                        nb_conv_id,
                        role="user",
                        content=user_prompt,
                        metadata={
                            "has_attached_images": bool(request.attached_images),
                            "num_attached_images": len(request.attached_images)
                            if request.attached_images
                            else 0,
                        },
                    )
                    logger.info(f"[NANO_BANANA] Stored user message")

            except Exception as e:
                logger.error(f"[NANO_BANANA] Persistence error: {e}")
                # Continue without persistence if it fails

        # Build response headers
        response_headers = build_sse_headers(nb_conv_id)
        if nb_conv_id:
            logger.info(f"[NANO_BANANA] Adding X-Conversation-ID header: {nb_conv_id}")

        return StreamingResponse(
            with_heartbeat(
                generate_image_stream(request, nb_memory_manager, nb_conv_id)
            ),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE: Sora 2 Video Generation (bypass coordinator)
    if request.use_sora2:
        logger.info("[ROUTE] Sora 2 video generation activated")

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Get/create conversation for Sora (ALWAYS persist when user_id provided)
        sora_conv_id = None
        if request.user_id:
            try:
                sora_memory_manager = MemoryManager(user_id=request.user_id)
                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Sora: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Sora: {user_prompt}"
                            )
                            sora_conv_id = (
                                await sora_memory_manager.create_conversation(
                                    db,
                                    title=title,
                                    conversation_type="video",
                                    conversation_id=request.conversation_id,
                                )
                            )
                            logger.info(
                                f"[SORA] Created conversation with client ID {sora_conv_id}"
                            )
                        except Exception:
                            sora_conv_id = request.conversation_id
                            logger.info(
                                f"[SORA] Using existing conversation {sora_conv_id}"
                            )
                    else:
                        # Create new conversation
                        title = (
                            f"Sora: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Sora: {user_prompt}"
                        )
                        sora_conv_id = await sora_memory_manager.create_conversation(
                            db, title=title, conversation_type="video"
                        )
                        logger.info(
                            f"[SORA] Created new video conversation {sora_conv_id}"
                        )

                    # Save user message (ALWAYS persist)
                    await sora_memory_manager.add_message(
                        db, sora_conv_id, role="user", content=user_prompt
                    )
                    logger.info(f"[SORA] Stored user message")
            except Exception as e:
                logger.error(f"[SORA] Failed to setup conversation: {e}")

        # Build response headers for Sora
        sora_response_headers = build_sse_headers(sora_conv_id)

        return StreamingResponse(
            with_heartbeat(generate_sora_stream(request, sora_conv_id)),
            media_type="text/event-stream",
            headers=sora_response_headers,
        )

    # ROUTE 2: Veo 3.1 Video Generation (bypass Grok entirely)
    if request.use_veo:
        logger.info(
            f"[VEO] Routing to video generation (resolution: {request.video_resolution}, duration: {request.video_duration}s)"
        )

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Persistence for Veo (ALWAYS persist when user_id provided)
        veo_memory_manager = None
        veo_conv_id = None

        if request.user_id:
            try:
                veo_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(f"[VEO] Persistence initialized for user {request.user_id}")

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Video: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Video: {user_prompt}"
                            )
                            veo_conv_id = await veo_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="video",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[VEO] Created conversation with client ID {veo_conv_id}"
                            )
                        except Exception:
                            veo_conv_id = request.conversation_id
                            logger.info(
                                f"[VEO] Using existing conversation {veo_conv_id}"
                            )
                    else:
                        # Create new video conversation
                        title = (
                            f"Video: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Video: {user_prompt}"
                        )
                        veo_conv_id = await veo_memory_manager.create_conversation(
                            db, title=title, conversation_type="video"
                        )
                        logger.info(
                            f"[VEO] Created new video conversation {veo_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await veo_memory_manager.add_message(
                        db,
                        veo_conv_id,
                        role="user",
                        content=user_prompt,
                        metadata={
                            "has_attached_images": bool(request.attached_images),
                            "num_attached_images": len(request.attached_images)
                            if request.attached_images
                            else 0,
                            "video_resolution": request.video_resolution,
                            "video_duration": request.video_duration,
                        },
                    )
                    logger.info(f"[VEO] Stored user message")

            except Exception as e:
                logger.error(f"[VEO] Persistence error: {e}")
                # Continue without persistence if it fails

        # Build response headers
        response_headers = build_sse_headers(veo_conv_id)
        if veo_conv_id:
            logger.info(f"[VEO] Adding X-Conversation-ID header: {veo_conv_id}")

        return StreamingResponse(
            with_heartbeat(
                generate_video_stream(request, veo_memory_manager, veo_conv_id)
            ),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE 3: Deep Research V2 (Premium 4-agent research with cross-pollination)
    if request.use_deep_research_v2:
        logger.info(f"[DEEP_RESEARCH_V2] Routing to premium deep research")

        # Get user message (the research query)
        user_query = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_query = msg.content
                break

        if not user_query:
            return StreamingResponse(
                iter(
                    [
                        f"data: {json.dumps({'type': 'error', 'error': 'No research query found'})}\n\n"
                    ]
                ),
                media_type="text/event-stream",
            )

        # Import Deep Research V2 system
        from app.services.deep_research_v2.main_orchestrator import (
            get_main_orchestrator,
            start_deep_research,
        )
        from app.utils.sse_helpers import safe_queue_put

        # Persistence for deep research V2 conversations (ALWAYS persist when user_id provided)
        drv2_memory_manager = None
        drv2_conv_id = None

        if request.user_id:
            try:
                drv2_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[DEEP_RESEARCH_V2] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Deep Research: {user_query[:35]}..."
                                if len(user_query) > 35
                                else f"Deep Research: {user_query}"
                            )
                            drv2_conv_id = (
                                await drv2_memory_manager.create_conversation(
                                    db,
                                    title=title,
                                    conversation_type="deep_research_v2",
                                    conversation_id=request.conversation_id,
                                )
                            )
                            logger.info(
                                f"[DEEP_RESEARCH_V2] Created conversation with client ID {drv2_conv_id}"
                            )
                        except Exception:
                            drv2_conv_id = request.conversation_id
                            logger.info(
                                f"[DEEP_RESEARCH_V2] Using existing conversation {drv2_conv_id}"
                            )
                    else:
                        # Create new research conversation
                        title = (
                            f"Deep Research: {user_query[:35]}..."
                            if len(user_query) > 35
                            else f"Deep Research: {user_query}"
                        )
                        drv2_conv_id = await drv2_memory_manager.create_conversation(
                            db, title=title, conversation_type="deep_research_v2"
                        )
                        logger.info(
                            f"[DEEP_RESEARCH_V2] Created new conversation {drv2_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await drv2_memory_manager.add_message(
                        db,
                        drv2_conv_id,
                        role="user",
                        content=user_query,
                        metadata={"research_mode": "deep_research_v2"},
                    )
                    logger.info(f"[DEEP_RESEARCH_V2] Stored user message")

            except Exception as e:
                logger.error(f"[DEEP_RESEARCH_V2] Persistence error: {e}")
                # Continue without persistence if it fails

        async def deep_research_v2_stream():
            """Stream Deep Research V2 with real-time updates"""
            nonlocal drv2_memory_manager, drv2_conv_id
            synthesis_content = ""  # Track synthesis for saving
            agent_reports = {}  # Track agent reports for essay generation
            complete_event_data = None  # Store the complete event for essay context

            try:
                # CRITICAL: Set up emit_event BEFORE calling start_deep_research()
                # The orchestrator emits events DURING start_deep_research(), not just after.
                # We need to capture events from the very beginning.
                orchestrator = get_main_orchestrator()
                event_queue = asyncio.Queue(maxsize=settings.sse_queue_maxsize)
                research_id_holder: Dict[str, Optional[str]] = {
                    "id": None
                }  # Will be set after start_deep_research returns

                async def event_handler(event: dict):
                    # Accept events that:
                    # 1. We don't have research_id yet (before start_deep_research returns)
                    # 2. Event has matching research_id
                    # 3. Event has no research_id (agent events don't know the research_id)
                    rid = research_id_holder.get("id")
                    event_rid = event.get("research_id")
                    if rid is None or event_rid is None or event_rid == rid:
                        await safe_queue_put(event_queue, event, "chat_deep_v2")
                        logger.debug(
                            f"[DEEP_V2_STREAM] Event queued: {event.get('type')}"
                        )
                    else:
                        logger.debug(
                            f"[DEEP_V2_STREAM] Event filtered: {event.get('type')} (rid={event_rid} != {rid})"
                        )

                # Register handler BEFORE starting research
                original_emit = orchestrator.emit_event

                async def wrapped_emit(event: dict):
                    await event_handler(event)
                    if original_emit:
                        await original_emit(event)

                orchestrator.emit_event = wrapped_emit

                # NOW start research - events will be captured
                result = await start_deep_research(
                    query=user_query,
                    user_id=request.user_id or "anonymous",
                    skip_clarification=False,  # Always ask clarifying questions
                )

                # Store the research_id for filtering
                research_id_holder["id"] = str(result.research_id)

                # Send initial status
                logger.info(
                    f"[DEEP_RESEARCH_V2] Sending qualifying event for {result.research_id}"
                )
                yield f"data: {json.dumps({'type': 'deep_v2_qualifying', 'research_id': result.research_id, 'query': user_query})}\n\n"

                # If clarification needed, send questions
                if result.needs_clarification and result.questions:
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Sending clarification with {len(result.questions)} questions"
                    )
                    clarification_event = {
                        "type": "deep_v2_clarification",
                        "research_id": result.research_id,
                        "questions": result.questions,
                        "message": result.message
                        or "I'd like to understand your research needs better before starting.",
                    }
                    yield f"data: {json.dumps(clarification_event)}\n\n"
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Clarification event yielded, ending stream"
                    )
                    # Note: Client should use /api/deep-research-v2/continue to respond
                    # Restore emit before returning
                    orchestrator.emit_event = original_emit
                    return

                # Send angles
                if result.angles:
                    angles_data = [
                        {
                            "angle_id": a.angle_id,
                            "title": a.title,
                            "description": a.description,
                            "assigned_agent": a.assigned_agent,
                        }
                        for a in result.angles
                    ]
                    yield f"data: {json.dumps({'type': 'deep_v2_angles_generated', 'research_id': result.research_id, 'angles': angles_data, 'reasoning': result.reasoning})}\n\n"

                try:
                    # Stream events until complete
                    while True:
                        try:
                            event = await asyncio.wait_for(
                                event_queue.get(), timeout=120.0
                            )
                            yield f"data: {json.dumps(event)}\n\n"

                            # Capture synthesis and agent reports from complete event
                            if event.get("type") == "deep_v2_complete":
                                synthesis_content = event.get("synthesis", "")
                                agent_reports = event.get("agent_reports", {})
                                complete_event_data = event
                                break
                            elif event.get("type") == "deep_v2_error":
                                break
                        except asyncio.TimeoutError:
                            # Send keepalive
                            yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"
                finally:
                    # Restore original emit
                    orchestrator.emit_event = original_emit

                    # Save synthesis to conversation if memory enabled
                    if drv2_memory_manager and drv2_conv_id and synthesis_content:
                        try:
                            async with get_db_session() as db:
                                await drv2_memory_manager.add_message(
                                    db,
                                    drv2_conv_id,
                                    role="assistant",
                                    content=synthesis_content,
                                    metadata={
                                        "research_mode": "deep_research_v2",
                                        "type": "synthesis",
                                    },
                                )
                                logger.info(
                                    f"[DEEP_RESEARCH_V2] Saved synthesis to conversation {drv2_conv_id}"
                                )
                        except Exception as save_err:
                            logger.error(
                                f"[DEEP_RESEARCH_V2] Failed to save synthesis: {save_err}"
                            )

                # =========================================================
                # GENERATE STRUCTURED ESSAY WITH IMAGES
                # =========================================================
                # After dashboard is complete, stream a comprehensive essay
                # with headers, structure, and embedded images
                if complete_event_data and agent_reports:
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Generating structured essay response"
                    )

                    # Signal that essay is starting
                    yield f"data: {json.dumps({'type': 'deep_v2_essay_start'})}\n\n"

                    # Format agent reports for the essay prompt
                    formatted_reports = []
                    for agent_key, report_data in agent_reports.items():
                        angle_title = report_data.get("angle_title", "Unknown Angle")
                        model = report_data.get("model", "Unknown")
                        report_content = report_data.get("report", "")
                        word_count = report_data.get("word_count", 0)
                        searches = report_data.get("searches_completed", 0)
                        sources = report_data.get("sources_found", 0)

                        formatted_reports.append(
                            f"**{angle_title}** (Model: {model})\n"
                            f"Searches: {searches}, Sources: {sources}, Words: {word_count}\n\n"
                            f"{report_content}"
                        )

                    compiled_reports = "\n\n---\n\n".join(formatted_reports)

                    # Get collected images from complete event
                    collected_images = complete_event_data.get("collected_images", [])
                    image_list = ""
                    if collected_images:
                        image_list = "\n".join(
                            [
                                f"- {img.get('url')} (alt: {img.get('alt', 'No description')[:50]})"
                                for img in collected_images[:8]
                            ]
                        )
                        logger.info(
                            f"[DEEP_RESEARCH_V2] Including {len(collected_images[:8])} images in essay prompt"
                        )

                    # Build the structured essay prompt
                    essay_prompt = f"""You completed deep research on this query. Write a comprehensive, visually-structured essay as your response.

## Original Query
{user_query}

## Agent Research Reports
{compiled_reports}

## Your Synthesis Dashboard
{synthesis_content}

## Available Images
{"These images were collected during research. Embed 3-5 of them at natural break points between sections:" if image_list else "No images available for this research."}
{image_list}

## Essay Structure Requirements

**Title**: Start with a compelling # H1 title (not just restating the query)

**Length**: 1200-1800 words total

**Sections**: Use 3-5 ## H2 headers to organize major themes. Headers should be descriptive, not generic like "Introduction" or "Conclusion"

**Images**: {"Embed 3-5 images using markdown format: ![Brief descriptive alt text](url). Place images between sections as visual breaks, not mid-paragraph." if image_list else "Skip images since none are available."}

**Lists**: Use bullet points sparingly (1-2 lists max) for:
- Comparing multiple options/approaches
- Key factors or considerations
- Specific data points that benefit from scanning

**Paragraphs**: Most content should be flowing prose paragraphs, not lists.

**Content Requirements**:
- Weave together findings from all research angles
- Address key tensions and disagreements
- Include specific evidence and data
- Acknowledge uncertainty where appropriate
- End with implications and forward-looking insights

**Do NOT**:
- Use ### H3 headers (only H1 title and H2 sections)
- Create more than 2 bullet lists
- Put images inside paragraphs
- Use generic headers like "Introduction", "Body", "Conclusion"
- Reference agents by name ("Agent Alpha found...")
- Use "In conclusion" or "To summarize" phrases

Write the essay:"""

                    try:
                        # Get LLM service and stream the essay
                        llm = get_llm_service()
                        essay_content = ""

                        async for chunk in llm.stream_completion(
                            messages=[{"role": "user", "content": essay_prompt}],
                            model="x-ai/grok-4.1-fast",
                            temperature=0.7,
                            max_tokens=4000,  # Increased for structured essay with images
                        ):
                            essay_content += chunk
                            # Stream as normal content chunks (matches existing frontend handler)
                            yield f"data: {json.dumps({'type': 'content', 'content': chunk})}\n\n"

                        # Signal essay complete
                        yield f"data: {json.dumps({'type': 'deep_v2_essay_complete', 'word_count': len(essay_content.split())})}\n\n"

                        logger.info(
                            f"[DEEP_RESEARCH_V2] Essay complete: {len(essay_content.split())} words"
                        )

                        # Save essay to conversation if memory enabled
                        if drv2_memory_manager and drv2_conv_id and essay_content:
                            try:
                                async with get_db_session() as db:
                                    await drv2_memory_manager.add_message(
                                        db,
                                        drv2_conv_id,
                                        role="assistant",
                                        content=essay_content,
                                        metadata={
                                            "research_mode": "deep_research_v2",
                                            "type": "essay",
                                        },
                                    )
                                    logger.info(
                                        f"[DEEP_RESEARCH_V2] Saved essay to conversation {drv2_conv_id}"
                                    )
                            except Exception as save_err:
                                logger.error(
                                    f"[DEEP_RESEARCH_V2] Failed to save essay: {save_err}"
                                )

                    except Exception as essay_err:
                        logger.error(
                            f"[DEEP_RESEARCH_V2] Essay generation error: {essay_err}",
                            exc_info=True,
                        )
                        yield f"data: {json.dumps({'type': 'deep_v2_essay_error', 'error': str(essay_err)})}\n\n"

            except Exception as e:
                logger.error(f"[DEEP_RESEARCH_V2] Stream error: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'deep_v2_error', 'error': str(e)})}\n\n"

        # Build headers with conversation ID if available
        drv2_headers = build_sse_headers(drv2_conv_id)

        return StreamingResponse(
            with_heartbeat(deep_research_v2_stream()),
            media_type="text/event-stream",
            headers=drv2_headers,
        )

    # ROUTE 5: Light Research (4 specialized agents - fast, cheap)
    # Supports both use_light_research and use_deep_research (backward compat)
    if request.use_light_research or request.use_deep_research:
        logger.info(f"[LIGHT_RESEARCH] Routing to 4-agent light research")

        # Get user message (the research query)
        user_query = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_query = msg.content
                break

        if not user_query:
            return StreamingResponse(
                iter(
                    [
                        f"data: {json.dumps({'type': 'error', 'error': 'No research query found'})}\n\n"
                    ]
                ),
                media_type="text/event-stream",
            )

        # Import Light Research V2 system
        from app.services.light_research.orchestrator_v2 import (
            LightResearchOrchestrator,
        )
        from app.services.light_research.models_v2 import OrchestrationResult
        from app.utils.sse_helpers import safe_queue_put

        # Persistence for light research conversations (ALWAYS persist when user_id provided)
        lr_memory_manager = None
        lr_conv_id = None

        if request.user_id:
            try:
                lr_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[LIGHT_RESEARCH] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Research: {user_query[:40]}..."
                                if len(user_query) > 40
                                else f"Research: {user_query}"
                            )
                            lr_conv_id = await lr_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="research",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[LIGHT_RESEARCH] Created conversation with client ID {lr_conv_id}"
                            )
                        except Exception:
                            lr_conv_id = request.conversation_id
                            logger.info(
                                f"[LIGHT_RESEARCH] Using existing conversation {lr_conv_id}"
                            )
                    else:
                        # Create new research conversation
                        title = (
                            f"Research: {user_query[:40]}..."
                            if len(user_query) > 40
                            else f"Research: {user_query}"
                        )
                        lr_conv_id = await lr_memory_manager.create_conversation(
                            db, title=title, conversation_type="research"
                        )
                        logger.info(
                            f"[LIGHT_RESEARCH] Created new research conversation {lr_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await lr_memory_manager.add_message(
                        db,
                        lr_conv_id,
                        role="user",
                        content=user_query,
                        metadata={"research_mode": "light_v2"},
                    )
                    logger.info(f"[LIGHT_RESEARCH] Stored user message")

            except Exception as e:
                logger.error(f"[LIGHT_RESEARCH] Persistence error: {e}")
                # Continue without persistence if it fails

        async def light_research_stream():
            """Stream V2 light research with real-time subtopic updates"""
            import asyncio

            nonlocal lr_memory_manager, lr_conv_id

            # Event queue for SSE streaming
            event_queue: asyncio.Queue = asyncio.Queue(
                maxsize=settings.sse_queue_maxsize
            )

            # Create event emitter for progress updates
            async def emit_event(event: dict) -> None:
                await safe_queue_put(event_queue, event, "chat_light_research")

            # Initialize V2 orchestrator
            orchestrator = LightResearchOrchestrator(
                user_id=request.user_id or "anonymous",
                connection_id=request.connection_id,
                emit_event=emit_event,
            )

            # Send initial status
            yield f"data: {json.dumps({'type': 'status', 'status': 'initializing', 'detail': 'Starting light research...'})}\n\n"

            # Start research in background task
            research_task = asyncio.create_task(orchestrator.run_parallel(user_query))

            # Stream progress events while research runs
            while not research_task.done():
                try:
                    event = await asyncio.wait_for(event_queue.get(), timeout=0.5)

                    if event.get("type") == "research_progress":
                        data = event.get("data", {})
                        # Forward progress event with correct type for frontend handler
                        progress_event = {
                            "type": "research_progress",  # Keep original type for frontend
                            "data": data,  # Forward the data payload as-is
                        }
                        yield f"data: {json.dumps(progress_event)}\n\n"
                    else:
                        # Forward other events
                        yield f"data: {json.dumps(event)}\n\n"

                except asyncio.TimeoutError:
                    # Send keepalive
                    continue

            # Get orchestration result
            orchestration_result = await research_task

            # V2 includes synthesis - use built-in to_markdown()
            report = orchestration_result.report
            if report:
                report_content = report.to_markdown()
                # Add timing footer
                duration = (
                    orchestration_result.state.duration_seconds
                    if orchestration_result.state
                    else 0
                )
                report_content += f"---\n*Research completed in {duration:.1f} seconds*"
            else:
                # Handle case where report generation failed
                report_content = "# Research Failed\n\nUnable to generate research report. Please try again."

            # Save assistant message to conversation
            if lr_memory_manager and lr_conv_id:
                try:
                    async with get_db_session() as db:
                        duration = (
                            orchestration_result.state.duration_seconds
                            if orchestration_result.state
                            else 0
                        )
                        await lr_memory_manager.add_message(
                            db,
                            lr_conv_id,
                            role="assistant",
                            content=report_content,
                            metadata={
                                "research_mode": "light_v2",
                                "sources_count": len(orchestration_result.all_sources),
                                "facts_count": len(orchestration_result.all_facts),
                                "execution_time": duration,
                            },
                        )
                        logger.info(f"[LIGHT_RESEARCH] Stored assistant response")
                except Exception as e:
                    logger.error(
                        f"[LIGHT_RESEARCH] Failed to save assistant message: {e}"
                    )

            # Send the final report as content
            yield f"data: {json.dumps({'type': 'content', 'content': report_content, 'seq': 1})}\n\n"

            # Send completion event
            yield emit_done("completed")
            yield "data: [DONE]\n\n"

        # Build response headers
        response_headers = build_sse_headers(lr_conv_id or request.conversation_id)
        if lr_conv_id:
            logger.info(
                f"[LIGHT_RESEARCH] Adding X-Conversation-ID header: {lr_conv_id}"
            )

        return StreamingResponse(
            with_heartbeat(light_research_stream()),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE 5: Standard Grok 4.1 Chat (existing flow)

    # Log and validate coordinator model selection (Phase 3/4)
    logger.info(f"[MODEL] Requested model: {request.model or '(default)'}")
    if request.model is not None:
        from app.services.models import get_model_catalog as _get_catalog

        try:
            _get_catalog().resolve(request.model)
        except KeyError:
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "unsupported_coordinator_model",
                        "message": "The selected coordinator model is not available.",
                        "model": request.model,
                    }
                },
            )

    t_route5_start = time.time()
    # Convert Pydantic models to dicts
    messages = [msg.model_dump() for msg in request.messages]

    # Resolve attachment references (new-style: attachment_ids on last message)
    last_msg = request.messages[-1] if request.messages else None
    if last_msg and last_msg.attachment_ids:
        attachment_text = resolve_attachment_content(
            last_msg.attachment_ids, user_id=request.user_id
        )
        if attachment_text and messages:
            messages[-1]["content"] += attachment_text
            logger.info(
                f"[ATTACHMENT] Resolved {len(last_msg.attachment_ids)} attachment(s) for message"
            )
    # Strip attachment metadata from downstream dicts (backend only needs content)
    for msg in messages:
        msg.pop("attachment_ids", None)
        msg.pop("attachments", None)

    # Persistence and memory integration
    # - Persistence (conversation/message storage) happens when user_id is provided
    # - Memory context injection only happens when enable_memory is also true
    memory_manager = None
    conv_id = None
    user_message_content = (
        messages[-1]["content"] if messages and messages[-1]["role"] == "user" else ""
    )

    # Skills V2: Prepare skills context for this request
    skill_context = build_manual_skill_context(request.manual_skill_names)
    request_context = ChatRequestContext()
    t_start = time.time()
    if settings.enable_skills_v2 and user_message_content:
        auto_skill_context, request_context = await prepare_skills_for_request(
            task=user_message_content,
            user_id=request.user_id,
        )
        if skill_context and auto_skill_context:
            skill_context = f"{skill_context}\n\n{auto_skill_context}"
        else:
            skill_context = skill_context or auto_skill_context
    logger.info(f"[TIMING] skills_prep: {(time.time() - t_start) * 1000:.1f}ms")

    # Wire internet provider from request to context
    request_context.internet_provider = request.internet_provider or "brave"

    user_msg_id = None  # LOBSTER3-002: captured for consulted_procedure_ids persistence
    if request.user_id:
        try:
            # Initialize memory manager for user (handles persistence)
            t_start = time.time()
            memory_manager = MemoryManager(user_id=request.user_id)
            logger.info(
                f"[TIMING] memory_manager_init: {(time.time() - t_start) * 1000:.1f}ms"
            )
            logger.info(f"[PERSISTENCE] Initialized for user {request.user_id}")

            # Get or create conversation (ALWAYS persist when user_id provided)
            t_start = time.time()
            async with get_db_session() as db:
                if request.conversation_id:
                    # Use client-provided conversation ID
                    # Check if it already exists or create with this ID
                    try:
                        # Try to create with client-provided ID
                        conv_id = await memory_manager.create_conversation(
                            db,
                            title=user_message_content[:50] + "..."
                            if len(user_message_content) > 50
                            else user_message_content,
                            conversation_id=request.conversation_id,
                        )
                        logger.info(
                            f"[PERSISTENCE] Created conversation with client ID {conv_id}"
                        )
                    except Exception:
                        # If creation fails (duplicate), use existing
                        conv_id = request.conversation_id
                        logger.info(
                            f"[PERSISTENCE] Using existing conversation {conv_id}"
                        )
                else:
                    conv_id = await memory_manager.create_conversation(
                        db,
                        title=user_message_content[:50] + "..."
                        if len(user_message_content) > 50
                        else user_message_content,
                    )
                    logger.info(f"[PERSISTENCE] Created new conversation {conv_id}")
                logger.info(
                    f"[TIMING] conversation_create_get: {(time.time() - t_start) * 1000:.1f}ms"
                )

                # Persist internet_provider in conversation metadata
                if request.internet_provider:
                    from sqlalchemy import text as sa_text

                    await db.execute(
                        sa_text(
                            "UPDATE conversations "
                            "SET metadata = COALESCE(metadata, '{}'::jsonb) "
                            "|| CAST(:new_meta AS jsonb) "
                            "WHERE id = CAST(:conv_id AS uuid)"
                        ),
                        {
                            "conv_id": str(conv_id),
                            "new_meta": json.dumps(
                                {"internet_provider": request.internet_provider}
                            ),
                        },
                    )

                # Store user message (ALWAYS persist when user_id provided)
                t_start = time.time()
                user_msg_id = await memory_manager.add_message(
                    db, conv_id, role="user", content=user_message_content
                )
                logger.info(
                    f"[TIMING] user_message_store: {(time.time() - t_start) * 1000:.1f}ms"
                )
                logger.info(f"[PERSISTENCE] Stored user message {user_msg_id}")

            # Only inject memory context if memory is enabled
            if request.enable_memory:
                t_start = time.time()
                messages = await inject_memory_context(
                    memory_manager,
                    conv_id,
                    user_message_content,
                    messages,
                    skill_context=skill_context,
                    user_message_id=user_msg_id,
                )
                logger.info(
                    f"[TIMING] memory_context_inject: {(time.time() - t_start) * 1000:.1f}ms"
                )
                logger.info(f"[MEMORY] Injected memory context")
            else:
                logger.info(f"[MEMORY] Memory disabled, skipping context injection")

        except Exception as e:
            logger.error(
                f"[PERSISTENCE] Error during persistence/memory integration: {e}"
            )
            # Continue without memory if it fails
            # BUT: preserve conv_id if it was created (needed for response header)
            logger.warning(
                f"[PERSISTENCE] Preserving conversation ID {conv_id} despite error"
            )
            memory_manager = None
            # Don't reset conv_id - we need it for the response header!

    # Fast-path: Teach Margot recording commands (bypass coordinator/tool routing)
    recording_match = re.match(
        r"^\s*(?:\[BROWSER CONTROL MODE\]\s*)?(start recording(?:\s+.*)?|stop recording)\s*$",
        user_message_content.strip(),
        flags=re.IGNORECASE,
    )
    if recording_match:
        from app.mcp.tools.browser_control import handle_browser_control

        async def recording_stream():
            result = await handle_browser_control(
                task=user_message_content,
                user_id=request.user_id,
                connection_id=request.connection_id,
            )
            response_text = (
                result.get("message")
                or result.get("error")
                or "Recording command completed."
            )
            if memory_manager and conv_id:
                try:
                    async with get_db_session() as db:
                        await memory_manager.add_message(
                            db, conv_id, role="assistant", content=response_text
                        )
                except Exception as e:
                    logger.error(
                        f"[PERSISTENCE] Failed to store recording response: {e}"
                    )
            yield f"data: {json.dumps({'type': 'content', 'content': response_text, 'seq': 1})}\n\n"
            yield emit_done("completed")
            yield "data: [DONE]\n\n"

        if request.stream:
            response_headers = build_sse_headers(conv_id)
            return StreamingResponse(
                with_heartbeat(recording_stream()),
                media_type="text/event-stream",
                headers=response_headers,
            )

        result = await handle_browser_control(
            task=user_message_content,
            user_id=request.user_id,
            connection_id=request.connection_id,
        )
        response_text = (
            result.get("message")
            or result.get("error")
            or "Recording command completed."
        )
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    await memory_manager.add_message(
                        db, conv_id, role="assistant", content=response_text
                    )
            except Exception as e:
                logger.error(f"[PERSISTENCE] Failed to store recording response: {e}")
        response_payload = {"content": response_text}
        if conv_id:
            response_payload["conversation_id"] = str(conv_id)
        return response_payload

    # Add system prompt if not present (and memory didn't add it)
    if not messages or messages[0]["role"] != "system":
        # Use static system prompt for optimal caching, add date as separate message
        messages.insert(0, {"role": "system", "content": get_static_system_prompt()})
        # Build context message with date and optional skill context
        context_parts = [f"## Session Info\n{get_date_context()}"]
        if skill_context:
            context_parts.append(skill_context)
        messages.insert(1, {"role": "system", "content": "\n\n".join(context_parts)})

    if request.stream:
        # Schedule background memory extraction (only if memory enabled AND we have persistence)
        # Note: memory_manager is initialized when user_id provided, but extraction only when enable_memory
        if memory_manager and conv_id and request.enable_memory:

            async def extract_memories_after_response():
                """Extract memories from conversation after response completes."""
                try:
                    # Wait a bit for streaming to complete and messages to be stored
                    import asyncio

                    await asyncio.sleep(2)

                    async with get_db_session() as db:
                        stats = await memory_manager.extract_and_store_memories(
                            db, conv_id
                        )
                        logger.info(
                            f"[MEMORY] Background extraction complete for {conv_id}: "
                            f"{stats['semantic_memories']} semantic, "
                            f"{stats['episodic_created']} episodic, "
                            f"{stats['procedural_created']} procedural"
                        )
                except Exception as e:
                    logger.error(f"[MEMORY] Background extraction failed: {e}")

            background_tasks.add_task(extract_memories_after_response)
            logger.info(
                f"[MEMORY] Scheduled background extraction for conversation {conv_id}"
            )
        elif memory_manager and conv_id:
            logger.info(
                f"[PERSISTENCE] Memory extraction skipped (memory disabled), conversation {conv_id} persisted"
            )

            # Note: Title generation is now triggered inside stream_with_tool_calling
            # after the assistant message is saved, ensuring accurate message count

        # Build response headers
        response_headers = build_sse_headers(conv_id)
        if conv_id:
            logger.info(f"[PERSISTENCE] Adding X-Conversation-ID header: {conv_id}")

        logger.info(
            f"[TIMING] total_pre_stream: {(time.time() - t_route5_start) * 1000:.1f}ms"
        )
        # Use tool-enabled streaming
        response = StreamingResponse(
            with_heartbeat(
                stream_with_tool_calling(
                    messages=messages,
                    model=request.model,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    memory_manager=memory_manager,
                    conv_id=conv_id,
                    user_id=request.user_id,
                    connection_id=request.connection_id,
                    enable_reasoning=request.enable_reasoning,
                    reasoning_level=request.reasoning_level,
                    request_context=request_context,
                    user_message_id=user_msg_id,
                )
            ),
            media_type="text/event-stream",
            headers=response_headers,
        )

        return response
    else:
        # Non-streaming path - use meta-router for tool selection
        from app.services.models import get_model_catalog
        from app.services.models.adapters import get_openrouter_adapter

        ns_catalog = get_model_catalog()
        ns_runtime_config = ns_catalog.build_runtime_config(
            request.model,
            reasoning_enabled=request.enable_reasoning,
            reasoning_level=request.reasoning_level,
        )
        ns_adapter = get_openrouter_adapter()

        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]

        # Use meta-router to select tools
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query, conversation_history
        )

        logger.info(
            f"Available tools: {len(tools_to_use)} tools | tool_choice: {tool_choice_param}"
        )

        # Non-streaming response via normalized adapter
        ns_result = await ns_adapter.complete(
            messages=messages,
            profile=ns_runtime_config.selected_profile,
            runtime_config=ns_runtime_config,
            tools=tools_to_use if tools_to_use else None,
            tool_choice=tool_choice_param,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )

        # Convert NormalizedLLMResult to dict for downstream compatibility
        result = {
            "content": ns_result.content,
            "model": ns_result.provider_metadata.get("model")
            if ns_result.provider_metadata
            else None,
            "usage": ns_result.usage,
            "tool_calls": ns_result.tool_calls,
        }

        # Handle tool calls in non-streaming mode — normalized dict access
        last_browser_evidence: Optional[Dict[str, Any]] = None
        if result["tool_calls"]:
            for tool_call in result["tool_calls"]:
                function_name = tool_call["function"]["name"]
                arguments = json.loads(tool_call["function"]["arguments"])

                # Skills V2: Intercept read_skill tool
                if function_name == "read_skill" and request_context:
                    skill_name = arguments.get("skill_name", "")
                    tool_result = await handle_read_skill(skill_name, request_context)
                else:
                    _trace_conv_id = UUID(conv_id) if conv_id else None
                    tool_result = await execute_tool_call(
                        function_name,
                        arguments,
                        user_query=user_query,
                        user_id=request.user_id,
                        connection_id=request.connection_id,
                        request_context=request_context,
                        source="coordinator",
                        conversation_id=_trace_conv_id,
                        tool_call_id=tool_call["id"],
                        user_message_id=user_msg_id,
                    )

                if function_name == "browser_control":
                    parsed_browser_evidence = _parse_browser_control_evidence(
                        tool_result.get("content", "")
                    )
                    if parsed_browser_evidence:
                        last_browser_evidence = parsed_browser_evidence

                # Add assistant message with tool call
                messages.append(
                    {
                        "role": "assistant",
                        "content": "",  # Empty string for Kimi API compatibility
                        "tool_calls": [
                            {
                                "id": tool_call["id"],
                                "type": "function",
                                "function": {
                                    "name": function_name,
                                    "arguments": tool_call["function"]["arguments"],
                                },
                            }
                        ],
                    }
                )

                # Process tool result through context launderer (fixes non-streaming gap)
                from app.services.context_launderer import (
                    get_context_launderer,
                    ProcessingMode,
                )

                _ns_cl = get_context_launderer()
                _ns_tool_content = tool_result["content"]

                if isinstance(tool_result, dict) and tool_result.get("success"):
                    _ns_llm_context_raw = tool_result.get("llm_context_raw")
                    # Try JSON parse for richer summaries; fall back to raw
                    # string so plain-text results are laundered too.
                    try:
                        _ns_result_data = (
                            _ns_llm_context_raw
                            if _ns_llm_context_raw is not None
                            else (
                                json.loads(_ns_tool_content)
                                if isinstance(_ns_tool_content, str)
                                else tool_result
                            )
                        )
                    except (json.JSONDecodeError, TypeError):
                        _ns_result_data = (
                            _ns_llm_context_raw
                            if _ns_llm_context_raw is not None
                            else _ns_tool_content
                        )

                    _ns_laundered = await _ns_cl.process_for_llm(
                        tool_name=function_name,
                        raw_result=_ns_result_data,
                        source_context="coordinator",
                    )
                    _ns_tool_content = _ns_laundered.content

                    # Update trace with launderer info
                    if _ns_laundered.mode != ProcessingMode.RAW and tool_call.get("id"):
                        try:
                            from app.services.learning.trace_emitter import (
                                get_trace_id,
                                update_trace_summarizer_fields,
                            )

                            _ns_tid = get_trace_id(tool_call["id"])
                            if _ns_tid:
                                await update_trace_summarizer_fields(
                                    _ns_tid,
                                    was_summarized=True,
                                    processing_mode=_ns_laundered.mode.value,
                                    processing_strategy=_ns_laundered.strategy,
                                    original_chars=_ns_laundered.original_size_chars,
                                    laundered_chars=_ns_laundered.laundered_size_chars,
                                )
                        except Exception:
                            pass

                # Add tool response
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call["id"],
                        "content": _ns_tool_content,
                    }
                )

            # Get final response with tool results via adapter
            ns_final = await ns_adapter.complete(
                messages=messages,
                profile=ns_runtime_config.selected_profile,
                runtime_config=ns_runtime_config,
                tools=[SEARCH_TOOL],
                tool_choice="auto",
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
            result = {
                "content": ns_final.content,
                "model": ns_final.provider_metadata.get("model")
                if ns_final.provider_metadata
                else None,
                "usage": ns_final.usage,
                "tool_calls": ns_final.tool_calls,
            }

        if last_browser_evidence:
            evidence_line = _build_browser_evidence_report(last_browser_evidence)
            model_content = result.get("content", "") or ""
            if evidence_line not in model_content:
                result["content"] = (
                    model_content.rstrip() + "\n\n" + evidence_line
                ).strip()

        # Store assistant response (ALWAYS persist when user_id provided)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=result.get("content", ""),
                        metadata={
                            "model": result.get("model", request.model),
                            "tokens": result.get("usage", {}),
                        },
                    )
                    logger.info(f"[PERSISTENCE] Stored assistant response")

                # Schedule background memory extraction (only if memory enabled)
                if request.enable_memory:

                    async def process_conversation_background(
                        conversation_id: str,
                    ) -> None:
                        async with get_db_session() as db:
                            await memory_manager.process_conversation(
                                db=db,
                                conversation_id=conversation_id,
                            )

                    background_tasks.add_task(process_conversation_background, conv_id)
                    logger.info(
                        f"[MEMORY] Scheduled background extraction for conversation {conv_id}"
                    )
                else:
                    logger.info(
                        f"[PERSISTENCE] Memory extraction skipped (memory disabled)"
                    )

            except Exception as e:
                logger.error(f"[PERSISTENCE] Failed to store assistant response: {e}")

        # LOBSTER3-001/007: Flush traces, notify worker, clear correlation
        try:
            from app.services.learning.trace_emitter import (
                flush_traces,
                clear_correlation,
            )
            from app.services.learning.worker import diagnosis_worker

            flushed_ids = await flush_traces()
            for cid in flushed_ids:
                if cid is not None:
                    diagnosis_worker.notify(cid)
            if conv_id:
                clear_correlation(
                    UUID(conv_id) if isinstance(conv_id, str) else conv_id
                )
        except Exception:
            logger.exception("[TRACE] Error in non-streaming trace flush")

        # Add conversation_id to result if persistence is enabled (user_id provided)
        if conv_id:
            result["conversation_id"] = str(conv_id)

        return result


# === Conversation Management Endpoints ===
# MOVED (IDES-002A): Canonical implementations now in app.routers.conversations
# Shims below forward to the new router for backward compatibility.


@router.get("/conversations", deprecated=True)
async def list_conversations_shim(
    user_id: str,
    page: int = 1,
    limit: int = 20,
    sort: str = "recent",
    pinned_only: bool = False,
    cursor: Optional[str] = None,
):
    """Deprecated: Use /api/conversations instead."""
    from app.routers.conversations import (
        list_conversations,
        get_conversation_service,
    )
    from sqlalchemy import select
    from app.models.memory import Conversation

    async with get_db_session() as db:
        response = await list_conversations(
            user_id=user_id,
            page=page,
            limit=limit,
            sort=sort,
            pinned_only=pinned_only,
            cursor=cursor,
            db=db,
            service=get_conversation_service(),
        )

        # Legacy compatibility: old /api/chat/conversations response included
        # per-conversation `metadata` in list payloads.
        response_payload = cast(
            Dict[str, Any],
            response if isinstance(response, dict) else response.model_dump(),
        )
        raw_conversations = cast(List[Any], response_payload.get("conversations", []))
        conversations_payload = [
            item.model_dump() if hasattr(item, "model_dump") else item
            for item in raw_conversations
        ]
        total = response_payload.get("total", 0)
        current_page = response_payload.get("page", page)
        current_limit = response_payload.get("limit", limit)
        has_more = response_payload.get("has_more", False)
        next_cursor = response_payload.get("next_cursor")

        conversation_ids = [item["id"] for item in conversations_payload]
        metadata_by_id: Dict[str, Dict[str, Any]] = {}

        if conversation_ids:
            stmt = select(Conversation.id, Conversation.meta).where(
                Conversation.id.in_(conversation_ids)
            )
            result = await db.execute(stmt)
            metadata_by_id = {
                str(conv_id): (meta or {}) for conv_id, meta in result.all()
            }

        for item in conversations_payload:
            item["metadata"] = metadata_by_id.get(str(item["id"]), {})

        return {
            "conversations": conversations_payload,
            "total": total,
            "page": current_page,
            "limit": current_limit,
            "has_more": has_more,
            "next_cursor": next_cursor,
        }


@router.get("/conversations/{conversation_id}", deprecated=True)
async def get_conversation_shim(conversation_id: str, user_id: str):
    """Deprecated: Use /api/conversations/{conversation_id} instead."""
    from app.routers.conversations import get_conversation, get_conversation_service

    async with get_db_session() as db:
        return await get_conversation(
            conversation_id=uuid.UUID(conversation_id),
            user_id=user_id,
            db=db,
            service=get_conversation_service(),
        )


@router.delete("/conversations/{conversation_id}", deprecated=True)
async def delete_conversation_shim(conversation_id: str, user_id: str):
    """Deprecated: Use /api/conversations/{conversation_id} instead."""
    from app.routers.conversations import delete_conversation

    async with get_db_session() as db:
        return await delete_conversation(
            conversation_id=uuid.UUID(conversation_id),
            user_id=user_id,
            db=db,
        )


# === Memory Management Endpoints ===
# MOVED (IDES-002A): Canonical implementations now in app.routers.memory
# Shims below forward to the new router for backward compatibility.


@router.get("/memory/stats", deprecated=True)
async def get_memory_stats_shim(user_id: str):
    """Deprecated: Use /api/memory/stats instead."""
    from app.routers.memory import get_memory_stats

    return await get_memory_stats(user_id=user_id)


@router.get("/memory/semantic", deprecated=True)
async def get_semantic_memories_shim(
    user_id: str, category: Optional[str] = None, limit: int = 50
):
    """Deprecated: Use /api/memory/semantic instead."""
    from app.routers.memory import get_semantic_memories

    return await get_semantic_memories(user_id=user_id, category=category, limit=limit)


@router.delete("/memory/semantic/{memory_id}", deprecated=True)
async def delete_semantic_memory_shim(memory_id: str, user_id: str):
    """Deprecated: Use /api/memory/semantic/{memory_id} instead."""
    from app.routers.memory import delete_semantic_memory

    return await delete_semantic_memory(memory_id=memory_id, user_id=user_id)
