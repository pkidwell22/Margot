"""
Ralph Wiggum Loop Pattern for Browser Automation.

Core principle: Fresh context each iteration. The browser IS the memory.

IMPORTANT: This integrates with existing reliability layers from BROWSER-007:
- ActionVerifier: Verifies actions had expected effect
- LoopDetector: Detects repetitive patterns and forces progress
- Fallbacks: Provides alternative approaches when actions fail
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Optional, Callable, Any, Dict, Union
from enum import Enum
from time import time

from app.mcp.playwright_client import PlaywrightMCPClient
from app.services.llm_service import get_llm_service
from .verification import ActionVerifier
from .loop_detector import LoopDetector
from .fallbacks import FallbackStrategy, get_fallback_for_verification_failure
from .visual_click import get_visual_click_assistant

logger = logging.getLogger(__name__)


class LoopExitReason(Enum):
    SUCCESS = "success"
    MAX_ITERATIONS = "max_iterations"
    TIMEOUT = "timeout"
    CANNOT_COMPLETE = "cannot_complete"
    ERROR = "error"


@dataclass
class RalphResult:
    """Result of a Ralph loop execution."""
    success: bool
    exit_reason: LoopExitReason
    iterations: int
    elapsed_seconds: float
    final_message: str
    extracted_data: Optional[dict] = None


@dataclass
class LoopConfig:
    """Configuration for a Ralph loop."""
    task: str
    success_criteria: str
    max_iterations: int = 15
    timeout_seconds: int = 300
    model: str = "openai/gpt-4o-mini"  # Fast, cheap for iterations (via OpenRouter)
    skill_context: Optional[str] = None
    use_fallbacks: bool = True  # Use existing fallback strategies
    verify_actions: bool = True  # Use existing ActionVerifier


class RalphLoop:
    """
    Ralph Wiggum Loop - iterate until success with fresh context.
    
    Each iteration:
    1. Take FRESH page snapshot (no history)
    2. Check if success criteria already met
    3. Decide ONE action based on current state + task
    4. Execute action WITH VERIFICATION (existing ActionVerifier)
    5. Apply FALLBACK if action failed (existing fallbacks.py)
    6. Repeat until success or limits reached
    
    Integrates with BROWSER-007 reliability layers - does NOT replace them.
    """
    
    def __init__(
        self,
        config: LoopConfig,
        playwright: PlaywrightMCPClient,
        tool_executor: Optional[Callable[[str, dict, str], Any]] = None
    ):
        self.config = config
        self.playwright = playwright
        self.tool_executor = tool_executor
        self.iteration = 0
        self.start_time: Optional[float] = None
        
        # Use app's LLM wrapper (includes logging, retries, config)
        self.llm = get_llm_service()

        # Integrate existing reliability layers
        self.verifier = ActionVerifier(playwright) if config.verify_actions else None
        self.loop_detector = LoopDetector()
        self.fallback_strategy = FallbackStrategy() if config.use_fallbacks else None

        # BROWSER-016: Element blacklisting for loop recovery
        self.blacklisted_refs: set = set()
        self.max_blacklisted = 5  # Hard break after this many blacklisted elements

        # BROWSER-018: Visual fallback tracking
        self.visual_assist_used_this_iteration = False
        self.failed_click_attempts: list[str] = []
    
    async def run(
        self,
        on_iteration: Optional[Callable[[int, str], None]] = None
    ) -> RalphResult:
        """
        Execute the Ralph loop with timeout enforcement.
        
        Args:
            on_iteration: Optional callback(iteration_num, action_taken)
        """
        self.start_time = time()
        
        try:
            return await asyncio.wait_for(
                self._run_loop(on_iteration),
                timeout=self.config.timeout_seconds
            )
        except asyncio.TimeoutError:
            elapsed = time() - (self.start_time or time())
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.TIMEOUT,
                iterations=self.iteration,
                elapsed_seconds=elapsed,
                final_message=f"Timeout after {self.config.timeout_seconds}s"
            )
    
    async def _run_loop(
        self,
        on_iteration: Optional[Callable]
    ) -> RalphResult:
        """Internal loop implementation."""
        
        while self.iteration < self.config.max_iterations:
            self.iteration += 1
            
            try:
                result = await self._execute_iteration(on_iteration)
                if result is not None:
                    # Fix: Ensure self.start_time is not None
                    start = self.start_time or time()
                    result.elapsed_seconds = time() - start
                    return result
            except Exception as e:
                logger.error(f"[RALPH] Iteration {self.iteration} error: {e}")
                start = self.start_time or time()
                if "connection" in str(e).lower():
                    return RalphResult(
                        success=False,
                        exit_reason=LoopExitReason.ERROR,
                        iterations=self.iteration,
                        elapsed_seconds=time() - start,
                        final_message=f"Connection error: {e}"
                    )
            
            # Brief pause between iterations
            await asyncio.sleep(0.3)
        
        start = self.start_time or time()
        return RalphResult(
            success=False,
            exit_reason=LoopExitReason.MAX_ITERATIONS,
            iterations=self.iteration,
            elapsed_seconds=time() - start,
            final_message=f"Max iterations ({self.config.max_iterations}) reached"
        )
    
    async def _execute_iteration(
        self,
        on_iteration: Optional[Callable]
    ) -> Optional[RalphResult]:
        """Execute a single iteration. Returns RalphResult if loop should exit."""

        # BROWSER-018: Reset visual assist flag for new iteration
        self.visual_assist_used_this_iteration = False

        # 1. OBSERVE: Fresh page state (NO HISTORY)
        page_state = await self._get_fresh_state()
        
        # 2. VERIFY: Check if already successful
        if await self._check_success(page_state):
            return RalphResult(
                success=True,
                exit_reason=LoopExitReason.SUCCESS,
                iterations=self.iteration,
                elapsed_seconds=0,  # Will be set by caller
                final_message="Success criteria met"
            )

        # BROWSER-016: Hard break if too many elements blacklisted
        if len(self.blacklisted_refs) >= self.max_blacklisted:
            logger.error(f"[RALPH] Hard break: {len(self.blacklisted_refs)} elements blacklisted, cannot progress")
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.CANNOT_COMPLETE,
                iterations=self.iteration,
                elapsed_seconds=0,
                final_message=f"Too many failed elements ({len(self.blacklisted_refs)}): {', '.join(self.blacklisted_refs)}"
            )

        # 3. DECIDE: What action to take (fresh reasoning, no history)
        decision = await self._decide_action(page_state)
        
        if on_iteration:
            on_iteration(self.iteration, decision.get("action", "unknown"))
        
        # 4. CHECK: Agent says done?
        if decision.get("complete"):
            # IMPORTANT: Re-verify the claim, don't blindly trust LLM
            if await self._check_success(page_state):
                return RalphResult(
                    success=True,
                    exit_reason=LoopExitReason.SUCCESS,
                    iterations=self.iteration,
                    elapsed_seconds=0,
                    final_message=decision.get("message", "Task complete"),
                    extracted_data=decision.get("data")
                )
            else:
                # LLM claimed complete but verification failed - continue
                logger.warning("[RALPH] LLM claimed complete but verification failed, continuing")
        
        # 5. CHECK: Agent says cannot complete?
        if decision.get("cannot_complete"):
            return RalphResult(
                success=False,
                exit_reason=LoopExitReason.CANNOT_COMPLETE,
                iterations=self.iteration,
                elapsed_seconds=0,
                final_message=decision.get("reason", "Cannot complete task")
            )
        
        # 6. EXECUTE: Perform the action with verification
        action = decision.get("action")
        params = decision.get("params", {})
        
        if action:
            await self._execute_with_verification(action, params, page_state.get("content", ""))
        
        return None  # Continue loop
    
    async def _execute_with_verification(self, action: str, params: dict, snapshot: str = ""):
        """
        Execute action using existing ActionVerifier and fallbacks.
        
        This integrates BROWSER-007's reliability layers.
        """
        # Capture state BEFORE action (existing pattern)
        before_state = None
        current_url = "unknown"
        if self.verifier:
            before_state = await self.verifier.capture_state()
            current_url = before_state.get("url", "unknown")
        
        # Build action dict for LoopDetector (matches existing API)
        action_dict = {"tool": action, "params": params}
        
        # Execute the action
        try:
            if self.tool_executor:
                await self.tool_executor(action, params, snapshot)
            else:
                await self.playwright.call_tool(action, params)
        except Exception as e:
            logger.warning(f"[RALPH] Action {action} failed: {e}")
            
            # Try fallback if enabled
            if self.fallback_strategy:
                # Use "generic_failure" or infer from action type
                fallback_type = "click_failed" if "click" in action else "type_failed"
                
                fallback = self.fallback_strategy.get_fallback(fallback_type, params)
                if fallback:
                    logger.info(f"[RALPH] Trying fallback: {fallback}")
                    try:
                        # Fallback action structure from strategy: {"action": {"tool":..., "params":...}}
                        fb_action = fallback["action"]
                        # Handle list of actions (e.g. key press sequence)
                        if isinstance(fb_action, list):
                            for act in fb_action:
                                if self.tool_executor:
                                    await self.tool_executor(act["tool"], act["params"], snapshot)
                                else:
                                    await self.playwright.call_tool(act["tool"], act["params"])
                        else:
                            if self.tool_executor:
                                await self.tool_executor(fb_action["tool"], fb_action["params"], snapshot)
                            else:
                                await self.playwright.call_tool(fb_action["tool"], fb_action["params"])
                    except Exception as e2:
                        logger.warning(f"[RALPH] Fallback also failed: {e2}")
            return
        
        # Record action for loop detection (existing API: record_action then check_for_loop)
        self.loop_detector.record_action(action_dict, current_url, self.iteration)

        # ALWAYS check for loops - regardless of verification status
        # This catches repeated identical actions even when clicks are "trusted"
        loop_info = self.loop_detector.check_for_loop()
        if loop_info:
            # DIAGNOSTIC: Log exactly what action is being repeated
            element_preview = str(params.get("element", ""))[:50] if params.get("element") else ""
            logger.warning(
                f"[RALPH] Loop detected: {loop_info.get('recommendation')} | "
                f"action={action} | ref={params.get('ref')} | element={element_preview}"
            )

            # BROWSER-018: Try visual assist for ANY stuck action (not just clicks)
            if not self.visual_assist_used_this_iteration:
                logger.warning(f"[RALPH] Attempting visual assist for {action}...")
                element_desc = params.get("element", params.get("ref", "unknown"))
                self.failed_click_attempts.append(f"{action}:{element_desc}")

                visual_result = await self._try_visual_assist(
                    action=action,
                    params=params,
                    failed_attempts=self.failed_click_attempts
                )

                if visual_result.get("success"):
                    logger.warning(f"[RALPH] Visual assist succeeded: {visual_result.get('action_taken')}")
                    self.loop_detector.reset()
                    self.visual_assist_used_this_iteration = False
                    return  # Action succeeded, continue to next iteration

                # Visual also failed - mark used, then continue to blacklisting
                self.visual_assist_used_this_iteration = True
                logger.warning(f"[RALPH] Visual assist failed: {visual_result.get('error')}")

            # BROWSER-016: Blacklist the element ref if this is a click action
            if action == "browser_click" and "ref" in params:
                ref = params["ref"]
                if ref not in self.blacklisted_refs:
                    self.blacklisted_refs.add(ref)
                    logger.info(f"[RALPH] Blacklisted element ref={ref} ({len(self.blacklisted_refs)}/{self.max_blacklisted})")
                    # Reset loop detector so next action gets a fresh start
                    self.loop_detector.reset()

        # Verify action had expected effect
        if self.verifier and before_state:
            verified = await self.verifier.verify_action(action, params, before_state)

            # ActionVerifier returns dict with "verified" and "assumed" keys (not .success)
            if not verified.get("verified") and not verified.get("assumed"):
                logger.warning(f"[RALPH] Action not verified: {verified.get('details', 'unknown')}")

                # Try fallback if enabled - BOTH when loop detected and when not
                # When stuck in a loop, fallback is even MORE important
                if self.fallback_strategy:
                    # Get specific failure type from verification result
                    fallback_type = get_fallback_for_verification_failure(verified)
                    if fallback_type:
                        fallback = self.fallback_strategy.get_fallback(fallback_type, params)
                        if fallback:
                            logger.info(f"[RALPH] Trying fallback after verification failure")
                            try:
                                fb_action = fallback["action"]
                                if isinstance(fb_action, list):
                                    for act in fb_action:
                                        if self.tool_executor:
                                            await self.tool_executor(act["tool"], act["params"], snapshot)
                                        else:
                                            await self.playwright.call_tool(act["tool"], act["params"])
                                else:
                                    if self.tool_executor:
                                        await self.tool_executor(fb_action["tool"], fb_action["params"], snapshot)
                                    else:
                                        await self.playwright.call_tool(fb_action["tool"], fb_action["params"])
                            except:
                                pass  # Next iteration will handle it

    async def _try_visual_assist(
        self,
        action: str,
        params: dict,
        failed_attempts: list[str]
    ) -> dict:
        """
        BROWSER-018: Vision-based assistance when stuck.

        Handles:
        - browser_click failures: Find correct element to click
        - browser_type failures: Diagnose form and fill empty fields
        - Other actions: Log and return failure
        """
        logger.warning(f"[RALPH] _try_visual_assist entered: action={action}")
        try:
            # 1. Take screenshot
            logger.warning("[RALPH] Taking screenshot for visual assist...")
            screenshot_result = await self.playwright.call_tool("browser_screenshot", {})
            logger.warning(f"[RALPH] Screenshot result: {type(screenshot_result).__name__}, success={screenshot_result.get('success') if isinstance(screenshot_result, dict) else 'N/A'}")
            # DEBUG: Log actual content structure to diagnose extraction issue
            if isinstance(screenshot_result, dict):
                content = screenshot_result.get("content", "")
                content_preview = str(content)[:200] if content else "EMPTY"
                logger.warning(f"[RALPH] Screenshot content type={type(content).__name__}, preview={content_preview}")
            if not (isinstance(screenshot_result, dict) and screenshot_result.get("success")):
                return {"success": False, "error": "Failed to take screenshot"}

            # 2. Extract base64 data
            screenshot_base64 = self._extract_screenshot_base64(screenshot_result)
            if not screenshot_base64:
                return {"success": False, "error": "Could not extract screenshot data"}

            assistant = get_visual_click_assistant()
            context = f"LinkedIn Easy Apply. Failed: {', '.join(failed_attempts)}"

            # 3. Handle browser_click - find element to click
            if action == "browser_click":
                target = params.get("element", params.get("ref", "button"))
                logger.warning(f"[RALPH] Calling Claude Vision to identify: {target}")

                result = await assistant.identify_element(
                    screenshot_base64=screenshot_base64,
                    target_description=target,
                    context=context
                )
                logger.warning(f"[RALPH] Claude Vision returned: found={result.get('found')}, element={result.get('element_text', 'N/A')}")

                if result.get("found") and result.get("element_text"):
                    logger.warning(f"[RALPH] Vision identified: {result.get('element_text')} (confidence: {result.get('confidence')})")
                    click_result = await self.playwright.call_tool("browser_click", {
                        "element": result["element_text"]
                    })
                    if isinstance(click_result, dict) and click_result.get("success"):
                        return {"success": True, "action_taken": f"clicked '{result['element_text']}'"}

                # Coordinate fallback for clicks
                coords_result = await assistant.get_click_coordinates(
                    screenshot_base64=screenshot_base64,
                    target_description=target
                )

                if coords_result.get("found"):
                    x, y = coords_result["x"], coords_result["y"]
                    js_result = await self.playwright.call_tool("browser_evaluate", {
                        "expression": f"document.elementFromPoint({x}, {y})?.click()"
                    })
                    if isinstance(js_result, dict) and js_result.get("success"):
                        return {"success": True, "action_taken": f"clicked at ({x}, {y})"}

                return {"success": False, "error": f"Could not click: {target}"}

            # 4. Handle browser_type - diagnose form and fill fields
            elif action == "browser_type":
                result = await assistant.diagnose_form(
                    screenshot_base64=screenshot_base64,
                    context="LinkedIn Easy Apply form - identify empty required fields"
                )

                if result.get("empty_fields"):
                    # Fill the first empty required field
                    field = result["empty_fields"][0]
                    logger.warning(f"[RALPH] Vision found empty field: {field.get('label')} -> suggesting '{field.get('suggested_value')}'")

                    type_result = await self.playwright.call_tool("browser_type", {
                        "element": field["label"],
                        "text": field["suggested_value"]
                    })
                    if isinstance(type_result, dict) and type_result.get("success"):
                        return {"success": True, "action_taken": f"filled '{field['label']}' with '{field['suggested_value']}'"}

                return {"success": False, "error": f"Could not fill form: {result.get('diagnosis', 'unknown issue')}"}

            # 5. Other actions - not yet supported
            else:
                return {"success": False, "error": f"Visual assist not implemented for action: {action}"}

        except Exception as e:
            import traceback
            logger.error(f"[RALPH] Visual assist error: {type(e).__name__}: {e}")
            logger.error(f"[RALPH] Traceback:\n{traceback.format_exc()}")
            return {"success": False, "error": str(e)}

    def _extract_screenshot_base64(self, screenshot_result: dict) -> Optional[str]:
        """Extract base64 data from browser_screenshot result."""
        content = screenshot_result.get("content", "")

        if isinstance(content, dict) and "data" in content:
            return content["data"]

        if isinstance(content, str):
            # Handle data URI format
            if "base64," in content:
                return content.split("base64,")[1]

            # Handle JSON-encoded content array from Playwright MCP
            # Format: [{"type": "image", "data": "base64...", "mimeType": "image/png"}]
            if content.startswith("["):
                try:
                    import json
                    parsed = json.loads(content)
                    if isinstance(parsed, list):
                        for item in parsed:
                            if item.get("type") == "image" and item.get("data"):
                                return item["data"]
                except (json.JSONDecodeError, TypeError):
                    pass

            # Might be raw base64 (long string without slashes in first portion)
            if len(content) > 100 and "/" not in content[:50]:
                return content

        return None

    async def _get_fresh_state(self) -> dict:
        """Get current page state. No history, just NOW."""
        try:
            # Parallel capture for speed (from BROWSER-009)
            snapshot_task = self.playwright.call_tool("browser_snapshot", {})
            url_task = self._get_current_url()

            snapshot_result, url = await asyncio.gather(snapshot_task, url_task)

            # Extract content from response dict (matches existing ActionVerifier pattern)
            snapshot_content = ""
            if isinstance(snapshot_result, dict):
                if snapshot_result.get("success"):
                    snapshot_content = snapshot_result.get("content", "")
            elif isinstance(snapshot_result, str):
                snapshot_content = snapshot_result

            # DEBUG: Save raw snapshot to file for modal analysis
            if snapshot_content and "dialog" in snapshot_content.lower():
                try:
                    debug_path = "/Users/user/Desktop/Margot/margot/terminal_logs/modal_snapshot.txt"
                    with open(debug_path, "w") as f:
                        f.write(f"=== SNAPSHOT ITERATION {self.iteration} ===\n")
                        f.write(f"URL: {url}\n")
                        f.write(f"LENGTH: {len(snapshot_content)} chars\n")
                        f.write("=" * 50 + "\n\n")
                        f.write(snapshot_content)
                    logger.info(f"[RALPH DEBUG] Saved modal snapshot to {debug_path}")
                except Exception as e:
                    logger.warning(f"[RALPH DEBUG] Could not save snapshot: {e}")

            return {
                "url": url,
                "content": self._truncate_snapshot(snapshot_content),
                "iteration": self.iteration
            }
        except Exception as e:
            return {"error": str(e), "iteration": self.iteration}
    
    async def _check_success(self, page_state: dict) -> bool:
        """Machine-verify if success criteria are met."""
        prompt = f"""You are checking if success criteria are met.

CURRENT PAGE STATE:
URL: {page_state.get('url', 'unknown')}
Content: {page_state.get('content', 'error')}

SUCCESS CRITERIA: {self.config.success_criteria}

Is the success criteria DEFINITELY met based on what you see?
Respond with ONLY "YES" or "NO".
"""
        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                model=self.config.model,
                temperature=0.0
            )
            # get_completion returns dict: {"content": "...", "usage": {...}}
            content = response.get("content", "") if isinstance(response, dict) else str(response)
            return "YES" in content.upper()
        except Exception as e:
            logger.error(f"[RALPH] Success check failed: {e}")
            return False
    
    async def _decide_action(self, page_state: dict) -> dict:
        """Decide what action to take. Fresh reasoning each time."""

        skill_section = ""
        if self.config.skill_context:
            skill_section = f"""

## DOMAIN KNOWLEDGE
{self.config.skill_context}
"""

        # BROWSER-016: Element blacklist - tell LLM which elements to avoid
        blacklist_section = ""
        if self.blacklisted_refs:
            refs_list = ", ".join(sorted(self.blacklisted_refs))
            blacklist_section = f"""

## ⛔ BLACKLISTED ELEMENTS - DO NOT CLICK

These elements have been tried multiple times without success:
{refs_list}

DO NOT click any element with these refs. Try alternative approaches:
- Look for a different button or link that accomplishes the same goal
- Fill in any empty form fields first
- Try scrolling to reveal other elements
- Press Enter key instead of clicking
"""

        prompt = f"""You are a browser automation agent. Take ONE action to complete the task.

## TASK
{self.config.task}

## SUCCESS LOOKS LIKE
{self.config.success_criteria}

## CURRENT PAGE STATE
URL: {page_state.get('url', 'unknown')}

Content:
{page_state.get('content', 'error getting page')}
{skill_section}{blacklist_section}
## AVAILABLE ACTIONS
- browser_click: {{"ref": "e5", "element": "Sign In button"}} - Use ref from snapshot + description
- browser_type: {{"ref": "e5", "element": "search box", "text": "what to type"}}
- browser_navigate: {{"url": "https://..."}}
- browser_press_key: {{"key": "Enter"}}
- browser_select_option: {{"ref": "e5", "element": "dropdown", "values": ["option1", "option2"]}}
- browser_scroll: {{"direction": "down", "amount": 500}}

## ELEMENT TARGETING (CRITICAL)

The page snapshot shows elements with ref IDs like: ref="e5", ref="a12"

ALWAYS provide BOTH "ref" (the ID) AND "element" (description) as separate params:
✓ CORRECT: {{"ref": "e5", "element": "Sign In button"}}
✗ WRONG: {{"element": "ref=e5"}}
✗ WRONG: {{"element": "Sign In button"}} (missing ref)

## MODAL/DIALOG PRIORITY

If you see an ACTIVE dialog or modal in the content (look for 'dialog' or 'modal' with [active]),
you MUST interact with elements INSIDE that dialog, not elements behind it.
- Dialogs contain "Dialog content start" and "Dialog content end" markers
- Forms inside dialogs have buttons like "Next", "Continue", "Submit", "Review"
- IGNORE elements outside the dialog until it's closed

## FORM FIELD PRIORITY

When filling forms, you MUST complete empty required fields BEFORE clicking submit/next/review buttons:
- Required fields are marked with * in their label
- A textbox with NO value shown after its ref (like [ref=f1e32]) is EMPTY and needs input
- A textbox with a value (like [ref=f1e45]: "1") is already filled
- Type reasonable values: for "years of experience" questions, use "3" or "5"
- Fill ALL empty required fields before proceeding

## RESPONSE FORMAT (JSON only)

To take an action:
{{"action": "browser_click", "params": {{"ref": "e5", "element": "Sign In button"}}, "reasoning": "clicking sign in to log in"}}

If task is complete:
{{"complete": true, "message": "Successfully submitted form", "data": {{...optional extracted data...}}}}

If task cannot be completed:
{{"cannot_complete": true, "reason": "Login required but no credentials available"}}

Respond with JSON only. Take ONE action.
"""
        
        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                model=self.config.model,
                max_tokens=500,
                temperature=0.1
            )
            
            # get_completion returns dict: {"content": "...", "usage": {...}}
            content = response.get("content", "") if isinstance(response, dict) else str(response)
            return self._parse_json_response(content)
            
        except Exception as e:
            logger.error(f"[RALPH] Decision failed: {e}")
            return {"cannot_complete": True, "reason": f"Decision error: {e}"}
    
    def _parse_json_response(self, content: str) -> dict:
        """
        Parse JSON response with fallback for models that don't support response_format.
        """
        # Try direct parse first
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
        
        # Fallback: extract JSON from response (handles markdown code blocks, etc.)
        # Try to find JSON object
        match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        
        # Try with nested braces
        match = re.search(r'\{.*\}', content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        
        logger.error(f"[RALPH] Could not parse JSON from: {content[:200]}")
        return {"cannot_complete": True, "reason": "Could not parse action response"}
    
    async def _get_current_url(self) -> str:
        """Get current page URL.

        API Note: browser_tabs with action="list" returns {"success": bool, "content": str}
        URLs must be extracted from content string using regex.
        """
        try:
            result = await self.playwright.call_tool("browser_tabs", {"action": "list"})
            if isinstance(result, dict) and result.get("success"):
                content = result.get("content", "")
                # Extract URLs from content (same pattern as ActionVerifier)
                urls = re.findall(r'https?://[^\s\'"\]>]+', content)
                if urls:
                    return urls[0]
        except:
            pass
        return "unknown"
    
    def _truncate_snapshot(self, snapshot: Any, max_chars: int = 40000) -> str:
        """Truncate snapshot to prevent context overflow.

        Strips console messages section which can be massive (100K+ chars of errors)
        and drowns out actual page content.

        Note: Increased from 15000 to 40000 to capture LinkedIn's Easy Apply button
        which appears around position 30000 in the accessibility tree.
        gpt-4o-mini has 128k context so this is safe.
        """
        text = str(snapshot) if not isinstance(snapshot, str) else snapshot

        # Strip console messages section - it's noise that prevents seeing actual page
        if "### New console messages" in text:
            # Find where console messages end (next ### section or end)
            console_start = text.find("### New console messages")
            # Look for the next section header after console messages
            next_section = text.find("###", console_start + 10)
            if next_section > console_start:
                # Keep everything before console messages + everything after
                text = text[:console_start] + text[next_section:]
            else:
                # No next section, just remove console messages to end
                text = text[:console_start]

        # MODAL/DIALOG FOCUS: Extract ONLY modal content if LinkedIn dialog present
        # LinkedIn Easy Apply uses: dialog "Job Title" ... Dialog content start. ... Dialog content end.
        # The [active] attribute may be on the dialog OR on an inner element (like a region)
        # We rely on the "Dialog content start/end" markers which are LinkedIn-specific
        # This prevents the LLM from seeing (and being confused by) background elements
        modal_match = re.search(
            r'(dialog\s+"[^"]+".*?Dialog content start\..*?Dialog content end\.)',
            text,
            re.DOTALL | re.IGNORECASE
        )
        if modal_match:
            modal_content = modal_match.group(1)
            # Sanity check: actual modal has significant content (not just the markers)
            if len(modal_content) > 500:
                logger.info(f"[RALPH] Modal detected, focusing on {len(modal_content)} chars of modal content (filtered {len(text) - len(modal_content)} chars of background)")
                text = f"[MODAL ACTIVE - Only showing modal content, background elements filtered]\n\n{modal_content}"

        # Now truncate if still too long
        if len(text) > max_chars:
            half = max_chars // 2
            return text[:half] + "\n\n[...truncated...]\n\n" + text[-half:]
        return text
