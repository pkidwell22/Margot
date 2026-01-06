"""
Anthropic Claude computer-use integration for screen understanding.
"""

import os
import logging
import anthropic
from .prompts import MAC_AGENT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class ClaudeComputerUse:
    """
    Vision model using Claude's computer-use capability.

    IMPORTANT: This class maintains conversation state across calls.
    Call reset() at the start of each new task.
    """

    def __init__(self):
        self.client = anthropic.Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-5-20250929"
        self.messages = []
        self.last_tool_use_id = None
        self.screen_width = 1920
        self.screen_height = 1080

    def reset(self):
        """Reset conversation state. Call at start of each new task."""
        self.messages = []
        self.last_tool_use_id = None
        logger.info("[COMPUTER] Conversation state reset")

    async def get_action(
        self,
        screenshot_b64: str,
        task: str,
        history: list[dict],  # Kept for compatibility but no longer used
        screen_width: int = 1920,
        screen_height: int = 1080
    ) -> dict:
        """
        Analyze screenshot and determine next action using Claude computer-use.

        Maintains conversation state - sends tool_result after first call.
        """
        self.screen_width = screen_width
        self.screen_height = screen_height

        try:
            if not self.messages:
                # First turn: send task + screenshot as user message
                logger.info(f"[COMPUTER] Starting new task: {task[:50]}...")
                self.messages.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Task: {task}\n\nPlease complete this task. Use the computer tool to interact with the screen."
                        },
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": screenshot_b64
                            }
                        }
                    ]
                })
            else:
                # Subsequent turns: send tool_result with new screenshot
                if not self.last_tool_use_id:
                    logger.error("[COMPUTER] No tool_use_id to respond to!")
                    return {
                        "action": "error",
                        "thinking": "Internal error: missing tool_use_id",
                        "error": "Missing tool_use_id for tool_result"
                    }

                logger.info(f"[COMPUTER] Sending tool_result for {self.last_tool_use_id}")
                self.messages.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": self.last_tool_use_id,
                        "content": [{
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": screenshot_b64
                            }
                        }]
                    }]
                })

            # Make API call with full conversation history
            logger.info(f"[COMPUTER] Calling Claude with {len(self.messages)} messages, screen: {screen_width}x{screen_height}")
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=1024,
                system=MAC_AGENT_SYSTEM_PROMPT,
                tools=[
                    {
                        "type": "computer_20250124",
                        "name": "computer",
                        "display_width_px": screen_width,
                        "display_height_px": screen_height,
                        "display_number": 1,
                    }
                ],
                messages=self.messages,
                betas=["computer-use-2025-01-24"]
            )

            # Verbose logging of response
            logger.info(f"[COMPUTER] Response stop_reason: {response.stop_reason}")
            for i, block in enumerate(response.content):
                if block.type == "text":
                    logger.info(f"[COMPUTER] Response block {i}: TEXT = {block.text[:200]}...")
                elif block.type == "tool_use":
                    logger.info(f"[COMPUTER] Response block {i}: TOOL_USE name={block.name} id={block.id} input={block.input}")

            # Add Claude's response to conversation history
            self.messages.append({
                "role": "assistant",
                "content": [self._block_to_dict(b) for b in response.content]
            })

            # Track tool_use_id for next tool_result
            self.last_tool_use_id = None
            for block in response.content:
                if block.type == "tool_use":
                    self.last_tool_use_id = block.id
                    logger.info(f"[COMPUTER] Got tool_use_id: {block.id}")
                    break

            return self._parse_response(response)

        except anthropic.APIError as e:
            logger.error(f"[COMPUTER] Anthropic API error: {e}")
            return {
                "action": "error",
                "thinking": f"API error: {str(e)}",
                "error": str(e)
            }
        except Exception as e:
            logger.error(f"[COMPUTER] Vision model error: {e}", exc_info=True)
            return {
                "action": "error",
                "thinking": f"Vision model failed: {str(e)}",
                "error": str(e)
            }

    def _block_to_dict(self, block) -> dict:
        """Convert response block to serializable dict for message history."""
        if block.type == "text":
            return {"type": "text", "text": block.text}
        elif block.type == "tool_use":
            return {
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input
            }
        else:
            return {"type": block.type}

    def _parse_response(self, response) -> dict:
        """Parse Claude's response into action dict."""
        try:
            # First, look for tool_use blocks (prioritize over text)
            for block in response.content:
                if block.type == "tool_use" and block.name == "computer":
                    tool_input = block.input
                    action_type = tool_input.get("action")
                    logger.info(f"[COMPUTER] Parsing tool action: {action_type}, full input: {tool_input}")

                    # Map Claude's computer-use actions to our action format
                    if action_type == "screenshot":
                        return {
                            "action": "wait",
                            "thinking": "Taking a fresh screenshot to assess the situation",
                            "duration": 0.5
                        }

                    elif action_type == "mouse_move":
                        coords = tool_input.get("coordinate", [0, 0])
                        return {
                            "action": "move",
                            "thinking": f"Moving mouse to ({coords[0]}, {coords[1]})",
                            "coordinate": coords
                        }

                    elif action_type == "left_click":
                        coords = tool_input.get("coordinate")
                        if coords:
                            return {
                                "action": "click",
                                "thinking": f"Clicking at ({coords[0]}, {coords[1]})",
                                "coordinate": coords
                            }
                        else:
                            return {
                                "action": "click",
                                "thinking": "Clicking at current position",
                                "coordinate": None
                            }

                    elif action_type == "left_click_drag":
                        start = tool_input.get("start_coordinate", [0, 0])
                        end = tool_input.get("coordinate", [0, 0])
                        return {
                            "action": "drag",
                            "thinking": f"Dragging from {start} to {end}",
                            "start": start,
                            "end": end
                        }

                    elif action_type == "right_click":
                        coords = tool_input.get("coordinate")
                        return {
                            "action": "right_click",
                            "thinking": f"Right-clicking at ({coords[0]}, {coords[1]})" if coords else "Right-clicking",
                            "coordinate": coords
                        }

                    elif action_type == "double_click":
                        coords = tool_input.get("coordinate")
                        return {
                            "action": "double_click",
                            "thinking": f"Double-clicking at ({coords[0]}, {coords[1]})" if coords else "Double-clicking",
                            "coordinate": coords
                        }

                    elif action_type == "type":
                        text = tool_input.get("text", "")
                        return {
                            "action": "type",
                            "thinking": f"Typing: {text[:50]}{'...' if len(text) > 50 else ''}",
                            "text": text
                        }

                    elif action_type == "key":
                        # Claude sends key combos as "text" like "cmd+space" or "Return"
                        key_text = tool_input.get("text", "") or tool_input.get("key", "")
                        logger.info(f"[COMPUTER] Key action with text: {key_text}")

                        # Check if it's a key combination (contains +)
                        if "+" in key_text:
                            # Parse combo like "cmd+space" -> ["command", "space"]
                            keys = []
                            for part in key_text.lower().split("+"):
                                part = part.strip()
                                # Normalize key names
                                if part in ("cmd", "command"):
                                    keys.append("command")
                                elif part in ("ctrl", "control"):
                                    keys.append("ctrl")
                                elif part in ("opt", "option", "alt"):
                                    keys.append("option")
                                elif part in ("shift",):
                                    keys.append("shift")
                                else:
                                    keys.append(part)
                            return {
                                "action": "hotkey",
                                "thinking": f"Pressing hotkey: {'+'.join(keys)}",
                                "keys": keys
                            }
                        else:
                            # Single key
                            key = key_text.lower()
                            # Normalize key names
                            if key in ("return", "enter"):
                                key = "enter"
                            elif key in ("esc", "escape"):
                                key = "escape"
                            return {
                                "action": "key",
                                "thinking": f"Pressing key: {key}",
                                "key": key
                            }

                    elif action_type == "scroll":
                        coords = tool_input.get("coordinate", [0, 0])
                        direction = tool_input.get("direction", "down")
                        amount = tool_input.get("amount", 3)
                        scroll_amount = amount if direction == "up" else -amount
                        return {
                            "action": "scroll",
                            "thinking": f"Scrolling {direction} by {amount}",
                            "amount": scroll_amount,
                            "x": coords[0],
                            "y": coords[1]
                        }

                    elif action_type == "wait":
                        return {
                            "action": "wait",
                            "thinking": "Waiting for UI to update",
                            "duration": tool_input.get("duration", 1.0)
                        }

                    else:
                        logger.warning(f"[COMPUTER] Unknown Claude action: {action_type}")
                        return {
                            "action": "error",
                            "thinking": f"Unknown action type: {action_type}",
                            "error": f"Unknown action: {action_type}"
                        }

            # No tool_use found - check for completion
            text_content = ""
            for block in response.content:
                if block.type == "text":
                    text_content += block.text

            if text_content:
                text_lower = text_content.lower()
                # Check for completion signals
                completion_signals = [
                    "task complete", "task is complete", "successfully completed",
                    "task has been completed", "i have completed", "finished the task",
                    "done with the task", "completed the task"
                ]
                if any(signal in text_lower for signal in completion_signals):
                    return {
                        "action": "done",
                        "thinking": text_content,
                        "result": text_content[:200]
                    }

            # If stop_reason is "end_turn" with no tool_use, Claude is done
            if response.stop_reason == "end_turn" and not self.last_tool_use_id:
                return {
                    "action": "done",
                    "thinking": text_content or "Task appears complete",
                    "result": text_content[:200] if text_content else "Task completed"
                }

            # Claude is explaining but we need to continue
            return {
                "action": "wait",
                "thinking": text_content or "Assessing situation",
                "duration": 0.5
            }

        except Exception as e:
            logger.error(f"[COMPUTER] Failed to parse response: {e}", exc_info=True)
            return {
                "action": "error",
                "thinking": f"Failed to parse response: {str(e)}",
                "error": str(e)
            }


# Backwards compatibility alias
GeminiVision = ClaudeComputerUse
