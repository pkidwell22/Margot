"""
PyAutoGUI wrapper for executing actions on macOS.
"""

import pyautogui
import base64
import io
import time
import logging
from PIL import ImageGrab
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# Safety settings
pyautogui.FAILSAFE = True  # Move mouse to corner to abort
pyautogui.PAUSE = 0.1      # Small delay between actions


def get_main_monitor_bounds(target_width: int = 3440, target_height: int = 1440) -> Tuple[int, int, int, int]:
    """
    Get the bounds of the target monitor (x, y, width, height).

    Looks for a monitor matching target dimensions (default: 3440x1440).
    Falls back to the macOS "main" display if not found.
    """
    try:
        import Quartz
        (err, display_ids, count) = Quartz.CGGetActiveDisplayList(10, None, None)

        # First, look for the target monitor by resolution
        for display_id in display_ids:
            bounds = Quartz.CGDisplayBounds(display_id)
            width = int(bounds.size.width)
            height = int(bounds.size.height)
            if width == target_width and height == target_height:
                x = int(bounds.origin.x)
                y = int(bounds.origin.y)
                logger.info(f"[COMPUTER] Found target monitor {width}x{height} at ({x}, {y})")
                return (x, y, width, height)

        # Fallback to main display
        main_display = Quartz.CGMainDisplayID()
        bounds = Quartz.CGDisplayBounds(main_display)
        x = int(bounds.origin.x)
        y = int(bounds.origin.y)
        width = int(bounds.size.width)
        height = int(bounds.size.height)
        logger.warning(f"[COMPUTER] Target monitor not found, using main: {width}x{height}")
        return (x, y, width, height)
    except ImportError:
        logger.warning("[COMPUTER] Quartz not available, using pyautogui size")
        w, h = pyautogui.size()
        return (0, 0, w, h)


class MacExecutor:
    """Executes actions on the user's Mac."""

    def __init__(self, main_monitor_only: bool = True):
        # Get main monitor bounds
        self.main_monitor_only = main_monitor_only
        self.monitor_x, self.monitor_y, self.screen_width, self.screen_height = get_main_monitor_bounds()
        # Track screenshot scaling for coordinate conversion
        self.screenshot_width = self.screen_width
        self.screenshot_height = self.screen_height
        self.scale_factor = 1.0
        logger.info(f"[COMPUTER] MacExecutor initialized. Main monitor: {self.screen_width}x{self.screen_height} at ({self.monitor_x}, {self.monitor_y})")

    def screenshot(self, region: Optional[tuple] = None) -> str:
        """
        Capture screen and return as base64 PNG.

        Args:
            region: Optional (x, y, width, height) to capture specific area

        Returns:
            Base64 encoded PNG string
        """
        try:
            if region:
                img = ImageGrab.grab(bbox=region)
            elif self.main_monitor_only:
                # Only capture the main monitor
                bbox = (
                    self.monitor_x,
                    self.monitor_y,
                    self.monitor_x + self.screen_width,
                    self.monitor_y + self.screen_height
                )
                img = ImageGrab.grab(bbox=bbox)
                logger.debug(f"[COMPUTER] Screenshot of main monitor: {img.size}")
            else:
                img = ImageGrab.grab()

            # Resize if too large (save tokens) and track scale factor
            original_width, original_height = img.size
            max_dim = 1920
            if img.width > max_dim or img.height > max_dim:
                ratio = min(max_dim / img.width, max_dim / img.height)
                new_size = (int(img.width * ratio), int(img.height * ratio))
                img = img.resize(new_size)
                self.scale_factor = 1.0 / ratio  # To scale coords back up
            else:
                self.scale_factor = 1.0

            # Track the actual screenshot dimensions (what Claude sees)
            self.screenshot_width = img.width
            self.screenshot_height = img.height
            logger.info(f"[COMPUTER] Screenshot: {original_width}x{original_height} -> {img.width}x{img.height} (scale={self.scale_factor:.2f})")

            buffer = io.BytesIO()
            img.save(buffer, format='PNG', optimize=True)
            return base64.b64encode(buffer.getvalue()).decode()
        except Exception as e:
            logger.error(f"[COMPUTER] Screenshot failed: {e}")
            raise

    def execute(self, action: dict) -> dict:
        """
        Execute an action on the computer.

        Args:
            action: Action dict with 'action' key and relevant parameters

        Returns:
            Result dict with success status and any output
        """
        action_type = action.get("action")

        try:
            if action_type == "click":
                x, y = action["coordinate"]
                # Offset for main monitor position
                abs_x, abs_y = self._to_absolute_coords(x, y)
                pyautogui.click(abs_x, abs_y)
                logger.info(f"[COMPUTER] Click at ({x}, {y}) -> absolute ({abs_x}, {abs_y})")
                return {"success": True, "action": "click", "at": [x, y]}

            elif action_type == "double_click":
                x, y = action["coordinate"]
                abs_x, abs_y = self._to_absolute_coords(x, y)
                pyautogui.doubleClick(abs_x, abs_y)
                logger.info(f"[COMPUTER] Double-click at ({x}, {y}) -> absolute ({abs_x}, {abs_y})")
                return {"success": True, "action": "double_click", "at": [x, y]}

            elif action_type == "right_click":
                x, y = action["coordinate"]
                abs_x, abs_y = self._to_absolute_coords(x, y)
                pyautogui.rightClick(abs_x, abs_y)
                logger.info(f"[COMPUTER] Right-click at ({x}, {y}) -> absolute ({abs_x}, {abs_y})")
                return {"success": True, "action": "right_click", "at": [x, y]}

            elif action_type == "type":
                text = action["text"]
                # Use write for ASCII, typewrite for special chars
                pyautogui.write(text, interval=0.02)
                logger.info(f"[COMPUTER] Typed: {text[:50]}...")
                return {"success": True, "action": "type", "text": text[:50]}

            elif action_type == "key":
                key = action["key"]
                pyautogui.press(key)
                logger.info(f"[COMPUTER] Pressed key: {key}")
                return {"success": True, "action": "key", "key": key}

            elif action_type == "hotkey":
                keys = action["keys"]  # e.g., ["command", "c"]
                pyautogui.hotkey(*keys)
                logger.info(f"[COMPUTER] Hotkey: {'+'.join(keys)}")
                return {"success": True, "action": "hotkey", "keys": keys}

            elif action_type == "scroll":
                amount = action["amount"]  # Positive = up, negative = down
                x = action.get("x")
                y = action.get("y")
                if x and y:
                    pyautogui.scroll(amount, x=x, y=y)
                else:
                    pyautogui.scroll(amount)
                logger.info(f"[COMPUTER] Scroll: {amount}")
                return {"success": True, "action": "scroll", "amount": amount}

            elif action_type == "move":
                x, y = action["coordinate"]
                abs_x, abs_y = self._to_absolute_coords(x, y)
                pyautogui.moveTo(abs_x, abs_y, duration=0.2)
                logger.info(f"[COMPUTER] Move to ({x}, {y}) -> absolute ({abs_x}, {abs_y})")
                return {"success": True, "action": "move", "to": [x, y]}

            elif action_type == "drag":
                start = action["start"]
                end = action["end"]
                abs_start = self._to_absolute_coords(start[0], start[1])
                abs_end = self._to_absolute_coords(end[0], end[1])
                pyautogui.moveTo(abs_start[0], abs_start[1])
                pyautogui.drag(
                    abs_end[0] - abs_start[0],
                    abs_end[1] - abs_start[1],
                    duration=0.3
                )
                logger.info(f"[COMPUTER] Drag from {start} to {end}")
                return {"success": True, "action": "drag", "from": start, "to": end}

            elif action_type == "wait":
                duration = action.get("duration", 1.0)
                time.sleep(duration)
                logger.info(f"[COMPUTER] Wait: {duration}s")
                return {"success": True, "action": "wait", "duration": duration}

            elif action_type == "done":
                result = action.get("result", "Task completed")
                logger.info(f"[COMPUTER] Done: {result}")
                return {"success": True, "action": "done", "result": result}

            elif action_type == "error":
                error = action.get("error", "Unknown error")
                logger.error(f"[COMPUTER] Error: {error}")
                return {"success": False, "action": "error", "error": error}

            else:
                logger.warning(f"[COMPUTER] Unknown action: {action_type}")
                return {"success": False, "error": f"Unknown action: {action_type}"}

        except Exception as e:
            logger.error(f"[COMPUTER] Action failed: {e}")
            return {"success": False, "error": str(e), "action": action_type}

    def _to_absolute_coords(self, x: int, y: int) -> Tuple[int, int]:
        """Convert screenshot-relative coords to absolute screen coords."""
        # First scale up if screenshot was resized
        scaled_x = int(x * self.scale_factor)
        scaled_y = int(y * self.scale_factor)

        # Then offset for main monitor position
        if self.main_monitor_only:
            return (scaled_x + self.monitor_x, scaled_y + self.monitor_y)
        return (scaled_x, scaled_y)

    def get_mouse_position(self) -> Tuple[int, int]:
        """Get current mouse position."""
        return pyautogui.position()

    def get_screen_size(self) -> Tuple[int, int]:
        """Get screen dimensions."""
        return self.screen_width, self.screen_height
