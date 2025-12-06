"""
SMS Router for Twilio Webhook Integration

Handles incoming SMS messages and routes them to Margot.
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Request, HTTPException, Form, Header
from fastapi.responses import Response
from pydantic import BaseModel

from app.services.sms_service import get_sms_service
from app.services.llm_service import get_llm_service
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sms", tags=["sms"])


class SMSSendRequest(BaseModel):
    """Request to send an SMS."""
    to: str
    message: str


class SMSResponse(BaseModel):
    """Response from SMS operations."""
    success: bool
    message_sid: Optional[str] = None
    error: Optional[str] = None


# Store conversation context by phone number (simple in-memory for now)
sms_conversations: dict[str, list[dict]] = {}


@router.post("/webhook")
async def receive_sms(
    request: Request,
    From: str = Form(...),
    To: str = Form(...),
    Body: str = Form(...),
    MessageSid: str = Form(...),
    x_twilio_signature: Optional[str] = Header(None, alias="X-Twilio-Signature")
):
    """
    Webhook endpoint for incoming SMS messages from Twilio.

    Twilio sends a POST request here when someone texts the Margot number.
    """
    sms_service = get_sms_service()

    # Validate webhook signature (security)
    if settings.twilio_webhook_secret and x_twilio_signature:
        # Build full URL for validation
        url = str(request.url)
        params = {
            "From": From,
            "To": To,
            "Body": Body,
            "MessageSid": MessageSid
        }

        if not sms_service.validate_webhook(url, params, x_twilio_signature):
            logger.warning(f"[SMS] Invalid webhook signature from {From}")
            raise HTTPException(status_code=403, detail="Invalid signature")

    # Check authorization
    if not sms_service.is_authorized(From):
        logger.warning(f"[SMS] Unauthorized SMS from {From}: {Body[:50]}...")
        # Send rejection message
        sms_service.send_message(
            to=From,
            body="Sorry, you're not authorized to use Margot via SMS."
        )
        return Response(content="", media_type="text/xml")

    logger.info(f"[SMS] Received from {From}: {Body[:100]}...")

    try:
        # Process the message through Margot
        response_text = await process_sms_query(From, Body)

        # Format for SMS
        sms_response = sms_service.format_for_sms(response_text)

        # Send response
        result = sms_service.send_message(to=From, body=sms_response)

        if not result["success"]:
            logger.error(f"[SMS] Failed to send response: {result.get('error')}")

    except Exception as e:
        logger.error(f"[SMS] Error processing message: {e}", exc_info=True)

        # Send error message
        sms_service.send_message(
            to=From,
            body="Sorry, I encountered an error processing your message. Please try again."
        )

    # Return empty TwiML response (we're sending via API, not TwiML)
    return Response(content="", media_type="text/xml")


async def process_sms_query(phone_number: str, query: str) -> str:
    """
    Process an SMS query through Margot's coordinator.

    Uses the same LLM, tools, and memory as the main chat endpoint.
    """
    # Get or create conversation history for this phone number
    if phone_number not in sms_conversations:
        sms_conversations[phone_number] = []

    conversation_history = sms_conversations[phone_number]

    # Add user message
    conversation_history.append({
        "role": "user",
        "content": query
    })

    # Keep last 10 messages for context (SMS conversations should be concise)
    if len(conversation_history) > 20:
        conversation_history = conversation_history[-20:]
        sms_conversations[phone_number] = conversation_history

    # Build system prompt for SMS context
    sms_system_prompt = f"""You are Margot, an AI assistant responding via SMS text message.

CRITICAL SMS FORMATTING RULES:
1. Keep responses SHORT - aim for under 300 characters when possible
2. NO markdown formatting (no **, ##, or tables)
3. Use simple punctuation and line breaks
4. For data, use simple formats like "Revenue: $124,829 (200 orders)"
5. If asked for detailed reports, give a summary and offer to email the full report
6. Be conversational but efficient

You have access to all your normal tools (GA4, Gmail, Drive, web search, etc.).
The user is texting from their phone and expects quick, digestible responses.

Current time: {datetime.now(timezone.utc).isoformat()}
"""

    # Build messages array
    messages = [{"role": "system", "content": sms_system_prompt}]
    messages.extend(conversation_history)

    # Use the LLM service with tools
    llm_service = get_llm_service()

    # Get tools for SMS (subset of main tools)
    tools = await get_sms_tools()

    # Get completion with tools (simplified ReAct loop for SMS)
    max_iterations = 5  # Fewer iterations for SMS to keep responses fast

    for iteration in range(max_iterations):
        response = await llm_service.chat_completion(
            messages=messages,
            model=settings.coordinator_model,
            temperature=0.3,
            max_tokens=500,  # Shorter responses for SMS
            tools=tools if tools else None
        )

        # Check for tool calls
        tool_calls = response.get("tool_calls", [])

        if tool_calls:
            # Execute tools
            tool_results = await execute_sms_tools(tool_calls)

            # Add assistant message with tool calls
            messages.append({
                "role": "assistant",
                "content": response.get("content") or "",
                "tool_calls": tool_calls
            })

            # Add tool results
            for tool_call, result in zip(tool_calls, tool_results):
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": str(result.get("content", result))
                })
        else:
            # No tool calls, we have the final response
            response_text = response.get("content", "I couldn't process that request.")

            # Add to conversation history
            conversation_history.append({
                "role": "assistant",
                "content": response_text
            })

            return response_text

    return "I'm still processing that request. Please try again in a moment."


async def get_sms_tools() -> list:
    """Get the subset of tools available for SMS interactions."""
    # Import from chat router to use cached tools
    from app.routers.chat import _TOOLS_CACHE

    if not _TOOLS_CACHE:
        return []

    # Tools that make sense for SMS (quick queries)
    sms_allowed_tools = {
        # Web search
        "search_web",

        # Google Analytics (quick stats)
        "gcloud_run_ga4_report",
        "gcloud_run_ga4_realtime_report",

        # Gmail (quick checks)
        "gcloud_gmail_search_messages",
        "gcloud_gmail_list_messages",
        "gcloud_gmail_send_message",

        # Calendar
        "gcloud_gcal_list_events",
        "gcloud_gcal_quick_add",

        # Drive (search only)
        "gcloud_drive_search_files",
    }

    return [
        tool for tool in _TOOLS_CACHE
        if tool.get("function", {}).get("name") in sms_allowed_tools
    ]


async def execute_sms_tools(tool_calls: list) -> list:
    """Execute tool calls for SMS context."""
    # Import the tool execution logic from chat router
    from app.routers.chat import execute_tool_call

    results = []
    for tool_call in tool_calls:
        try:
            function_name = tool_call["function"]["name"]
            arguments = tool_call["function"].get("arguments", {})

            # Parse arguments if string
            if isinstance(arguments, str):
                import json
                arguments = json.loads(arguments)

            result = await execute_tool_call(
                function_name=function_name,
                arguments=arguments
            )
            results.append(result)
        except Exception as e:
            logger.error(f"[SMS] Tool execution error: {e}")
            results.append({"error": str(e)})

    return results


@router.post("/send", response_model=SMSResponse)
async def send_sms(request: SMSSendRequest):
    """
    Send an SMS message (for testing or programmatic use).
    """
    sms_service = get_sms_service()

    if not sms_service.is_configured():
        raise HTTPException(status_code=503, detail="SMS service not configured")

    result = sms_service.send_message(
        to=request.to,
        body=request.message
    )

    return SMSResponse(
        success=result["success"],
        message_sid=result.get("message_sid"),
        error=result.get("error")
    )


@router.get("/status")
async def sms_status():
    """Check SMS service status."""
    sms_service = get_sms_service()

    return {
        "configured": sms_service.is_configured(),
        "phone_number": sms_service.phone_number if sms_service.is_configured() else None,
        "allowed_numbers_count": len(sms_service.allowed_numbers)
    }
