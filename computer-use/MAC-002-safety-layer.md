# MAC-002: Safety Layer

**Status:** 🔴 Not Started  
**Priority:** P1 - High  
**Effort:** 1-2 days  
**Dependencies:** MAC-001 (core loop working)

---

## Objective

Implement safety controls that prevent Margot from taking destructive actions on your Mac or in the browser without explicit approval.

## Scope

This safety layer applies to **both** control methods:
- **Mac Agent** (Claude Computer Use) - native app control
- **Browser Tools** (Playwright MCP) - web automation

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                      SAFETY LAYER                             │
│                                                               │
│   Before any action executes:                                 │
│   ┌─────────────────────────────────────────────────────────┐│
│   │  1. Risk Assessment                                     ││
│   │     • Is this a dangerous action type?                  ││
│   │     • Is this a sensitive context?                      ││
│   │                                                         ││
│   │  2. Approval Flow (if risky)                            ││
│   │     • Pause execution                                   ││
│   │     • Show user what will happen                        ││
│   │     • Wait for approve/deny                             ││
│   │                                                         ││
│   │  3. Audit Log                                           ││
│   │     • Record all actions taken                          ││
│   │     • Include screenshots (Mac Agent)                   ││
│   └─────────────────────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────┘
```

---

## Risk Categories

### High Risk (Always Require Approval)

| Category | Mac Agent Indicators | Browser Indicators |
|----------|---------------------|-------------------|
| **Financial** | "pay", "purchase", "checkout" visible | URL contains `/checkout`, `/payment` |
| **Social** | Messages app, posting content | Twitter post button, Facebook share |
| **Destructive** | "delete", "remove", "trash" | Delete buttons, remove actions |
| **Authentication** | Keychain access, password fields | Login forms, OAuth dialogs |
| **System** | System Preferences, Terminal | Browser settings, extensions |

### Medium Risk (Log + Notify)

- File operations (move, rename)
- Form submissions
- Settings changes
- Tab/window management

### Low Risk (Auto-approve)

- Navigation (clicking links, scrolling)
- Reading content
- Taking screenshots
- Typing in search boxes

---

## Implementation

### 1. Risk Assessor

```python
"""
Assesses risk level of actions before execution.
"""

from enum import Enum
from dataclasses import dataclass
import re


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class RiskAssessment:
    level: RiskLevel
    reason: str
    requires_approval: bool


class RiskAssessor:
    """Evaluates action risk for Mac Agent and Browser tools."""

    # High-risk patterns
    HIGH_RISK_URLS = [
        r'/checkout', r'/payment', r'/pay', r'/purchase',
        r'/delete', r'/remove', r'/settings', r'/admin'
    ]
    
    HIGH_RISK_TEXT = [
        'delete', 'remove', 'purchase', 'buy now', 'place order',
        'send', 'post', 'publish', 'submit', 'confirm'
    ]
    
    HIGH_RISK_APPS = [
        'terminal', 'system preferences', 'keychain', 'messages'
    ]

    def assess_browser_action(
        self, 
        action: str, 
        url: str, 
        element_text: str = ""
    ) -> RiskAssessment:
        """Assess risk for browser tool actions."""
        
        # Check URL patterns
        for pattern in self.HIGH_RISK_URLS:
            if re.search(pattern, url, re.I):
                return RiskAssessment(
                    level=RiskLevel.HIGH,
                    reason=f"Sensitive URL pattern: {pattern}",
                    requires_approval=True
                )
        
        # Check element text for dangerous actions
        text_lower = element_text.lower()
        for keyword in self.HIGH_RISK_TEXT:
            if keyword in text_lower:
                return RiskAssessment(
                    level=RiskLevel.HIGH,
                    reason=f"High-risk action: {keyword}",
                    requires_approval=True
                )
        
        # Click actions on forms
        if action == "browser_click" and any(
            word in text_lower for word in ['submit', 'send', 'post']
        ):
            return RiskAssessment(
                level=RiskLevel.MEDIUM,
                reason="Form submission detected",
                requires_approval=True
            )
        
        return RiskAssessment(
            level=RiskLevel.LOW,
            reason="Standard navigation/interaction",
            requires_approval=False
        )

    def assess_mac_action(
        self,
        action: dict,
        screen_context: str = ""
    ) -> RiskAssessment:
        """Assess risk for Mac Agent actions."""
        
        context_lower = screen_context.lower()
        
        # Check for high-risk apps
        for app in self.HIGH_RISK_APPS:
            if app in context_lower:
                return RiskAssessment(
                    level=RiskLevel.HIGH,
                    reason=f"Interacting with sensitive app: {app}",
                    requires_approval=True
                )
        
        # Check action type
        action_type = action.get("action", "")
        
        if action_type == "type":
            text = action.get("text", "")
            # Typing passwords or sensitive data
            if "password" in context_lower or "credit card" in context_lower:
                return RiskAssessment(
                    level=RiskLevel.HIGH,
                    reason="Typing in sensitive field",
                    requires_approval=True
                )
        
        if action_type == "key":
            key = action.get("key", "")
            # Enter key in dangerous contexts
            if key.lower() in ["return", "enter"]:
                for keyword in self.HIGH_RISK_TEXT:
                    if keyword in context_lower:
                        return RiskAssessment(
                            level=RiskLevel.MEDIUM,
                            reason=f"Confirming action: {keyword}",
                            requires_approval=True
                        )
        
        return RiskAssessment(
            level=RiskLevel.LOW,
            reason="Standard action",
            requires_approval=False
        )
```

### 2. Approval Callback System

```python
"""
Approval system for high-risk actions.
"""

import asyncio
from typing import Callable, Optional
from dataclasses import dataclass


@dataclass
class ApprovalRequest:
    action_description: str
    risk_reason: str
    screenshot_b64: Optional[str] = None  # For Mac Agent
    url: Optional[str] = None  # For Browser


class ApprovalManager:
    """Manages approval requests and responses."""

    def __init__(
        self,
        on_approval_needed: Callable[[ApprovalRequest], None],
        timeout: float = 60.0
    ):
        self.on_approval_needed = on_approval_needed
        self.timeout = timeout
        self._pending: dict[str, asyncio.Future] = {}

    async def request_approval(self, request: ApprovalRequest) -> bool:
        """
        Request approval for a risky action.
        
        Returns True if approved, False if denied or timeout.
        """
        request_id = str(id(request))
        future = asyncio.Future()
        self._pending[request_id] = future
        
        # Notify UI
        self.on_approval_needed(request)
        
        try:
            return await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError:
            return False
        finally:
            self._pending.pop(request_id, None)

    def respond(self, request_id: str, approved: bool):
        """Called by UI when user approves/denies."""
        if request_id in self._pending:
            self._pending[request_id].set_result(approved)
```

### 3. Integration with Mac Agent

```python
# In mac_control/agent.py

async def run(self, task: str, approval_callback=None) -> dict:
    """Execute task with safety checks."""
    
    risk_assessor = RiskAssessor()
    
    for step in range(self.max_steps):
        screenshot = self.executor.screenshot()
        action = await self.vision.get_action(screenshot, task)
        
        # Assess risk
        assessment = risk_assessor.assess_mac_action(
            action=action,
            screen_context=action.get("thinking", "")
        )
        
        # Request approval if needed
        if assessment.requires_approval and approval_callback:
            approved = await approval_callback(ApprovalRequest(
                action_description=f"{action['action']} at {action.get('coordinate')}",
                risk_reason=assessment.reason,
                screenshot_b64=screenshot
            ))
            if not approved:
                return {"success": False, "result": "User denied action"}
        
        # Execute
        self.executor.execute(action)
```

### 4. Integration with Browser Tools

For Playwright tools, the Coordinator can check before calling:

```python
# In coordinator's tool execution

async def execute_browser_tool(self, tool_name: str, params: dict):
    """Execute browser tool with safety check."""
    
    assessor = RiskAssessor()
    assessment = assessor.assess_browser_action(
        action=tool_name,
        url=self.current_browser_url,
        element_text=params.get("element", "")
    )
    
    if assessment.requires_approval:
        approved = await self.request_user_approval(
            f"Browser action: {tool_name}",
            assessment.reason
        )
        if not approved:
            return {"error": "User denied action"}
    
    return await self.mcp_client.call_tool(tool_name, params)
```

---

## Emergency Stop

### Keyboard Shortcut
- **Cmd+Shift+Escape**: Immediately halt all automation
- Implemented via PyAutoGUI's FAILSAFE (move mouse to corner)

### UI Button
- Big red "STOP" button always visible during automation
- Kills Mac Agent process and closes browser tools

---

## Audit Logging

```python
@dataclass
class AuditEntry:
    timestamp: datetime
    control_method: str  # "mac_agent" or "browser_tools"
    action: str
    target: str  # coordinates or element selector
    risk_level: RiskLevel
    approved: bool
    screenshot_b64: Optional[str]


class AuditLog:
    """Maintains audit trail of all actions."""
    
    def __init__(self, log_path: str):
        self.log_path = log_path
        self.entries: list[AuditEntry] = []
    
    def log(self, entry: AuditEntry):
        self.entries.append(entry)
        # Also write to disk for persistence
        self._write_to_disk(entry)
    
    def get_session_log(self) -> list[AuditEntry]:
        return self.entries.copy()
```

---

## Testing

### Test Cases

1. **Checkout Detection**
   - Navigate to Amazon, add item to cart
   - Proceed to checkout
   - Verify approval prompt appears

2. **Social Media Detection**
   - Open Twitter via browser tools
   - Attempt to post
   - Verify approval prompt appears

3. **Messages App Detection**
   - Use Mac Agent to open Messages
   - Attempt to send message
   - Verify approval prompt appears

4. **Emergency Stop**
   - Start automation
   - Press Cmd+Shift+Escape
   - Verify immediate halt

---

## Success Criteria

- [ ] High-risk URLs trigger approval
- [ ] High-risk button text triggers approval
- [ ] Messages app requires approval
- [ ] Emergency stop works instantly
- [ ] All actions logged with timestamps
- [ ] User can review action history

---

## Future Enhancements

- ML-based risk detection (learn from user patterns)
- Allowlist/blocklist for specific sites
- Time-based restrictions (no purchases after midnight)
- Per-task risk budgets
