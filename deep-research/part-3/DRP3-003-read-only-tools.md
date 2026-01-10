# DRP3-003: Read-Only Tool Access Layer

## Overview

Create a tool access control layer that filters available tools for research agents, allowing only READ operations and blocking all WRITE operations to prevent accidental side effects during research.

## Motivation

Research agents should be able to:
- Search the web and fetch pages
- Read emails, files, analytics data
- Query databases and APIs

Research agents should NOT be able to:
- Send emails or create calendar events
- Write/delete files
- Modify spreadsheets
- Execute arbitrary commands

## Requirements

### 1. Tool Access Configuration

```python
TOOL_ACCESS_CONFIG = {
    # Web Tools - FULL ACCESS
    "web_search": {"allowed": True, "access": "full"},
    "web_fetch": {"allowed": True, "access": "full"},
    
    # Google Cloud - READ ONLY
    # GA4
    "gcloud_run_ga4_report": {"allowed": True, "access": "read"},
    "gcloud_run_realtime_report": {"allowed": True, "access": "read"},
    "gcloud_list_properties": {"allowed": True, "access": "read"},
    "gcloud_get_property_details": {"allowed": True, "access": "read"},
    
    # GSC
    "gcloud_query_gsc_analytics": {"allowed": True, "access": "read"},
    "gcloud_list_gsc_sites": {"allowed": True, "access": "read"},
    
    # GMC
    "gcloud_list_gmc_products": {"allowed": True, "access": "read"},
    "gcloud_get_gmc_product": {"allowed": True, "access": "read"},
    
    # Gmail - READ ONLY (no send/reply)
    "gmail_search_messages": {"allowed": True, "access": "read"},
    "gmail_list_messages": {"allowed": True, "access": "read"},
    "gmail_get_message": {"allowed": True, "access": "read"},
    "gmail_get_thread": {"allowed": True, "access": "read"},
    "gmail_list_labels": {"allowed": True, "access": "read"},
    "gmail_send_message": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "gmail_reply_to_message": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    
    # Drive - READ ONLY (no upload/create)
    "drive_search_files": {"allowed": True, "access": "read"},
    "drive_list_files": {"allowed": True, "access": "read"},
    "drive_get_file_metadata": {"allowed": True, "access": "read"},
    "drive_read_file_content": {"allowed": True, "access": "read"},
    "drive_download_file": {"allowed": True, "access": "read"},
    "drive_upload_file": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "drive_create_folder": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    
    # Sheets - READ ONLY (no update/append)
    "sheets_get_values": {"allowed": True, "access": "read"},
    "sheets_get_multiple_ranges": {"allowed": True, "access": "read"},
    "sheets_get_metadata": {"allowed": True, "access": "read"},
    "sheets_update_values": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "sheets_append_values": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "sheets_clear_range": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    
    # Calendar - READ ONLY (no create/update/delete)
    "gcal_list_calendars": {"allowed": True, "access": "read"},
    "gcal_list_events": {"allowed": True, "access": "read"},
    "gcal_get_event": {"allowed": True, "access": "read"},
    "gcal_search_events": {"allowed": True, "access": "read"},
    "gcal_check_freebusy": {"allowed": True, "access": "read"},
    "gcal_create_event": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "gcal_update_event": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "gcal_delete_event": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    
    # Desktop Commander - READ ONLY (no write/execute)
    "read_file": {"allowed": True, "access": "read"},
    "list_directory": {"allowed": True, "access": "read"},
    "search_files": {"allowed": True, "access": "read"},
    "get_file_info": {"allowed": True, "access": "read"},
    "directory_tree": {"allowed": True, "access": "read"},
    "write_file": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "create_directory": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "move_file": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "start_process": {"allowed": False, "access": "blocked", "reason": "Command execution"},
    "execute_command": {"allowed": False, "access": "blocked", "reason": "Command execution"},
    
    # GitHub - READ ONLY
    "github_search_repositories": {"allowed": True, "access": "read"},
    "github_search_code": {"allowed": True, "access": "read"},
    "github_get_file_contents": {"allowed": True, "access": "read"},
    "github_get_repository": {"allowed": True, "access": "read"},
    "github_list_commits": {"allowed": True, "access": "read"},
    "github_create_issue": {"allowed": False, "access": "blocked", "reason": "Write operation"},
    "github_create_pull_request": {"allowed": False, "access": "blocked", "reason": "Write operation"},
}
```

### 2. Tool Filter Class

```python
class ReadOnlyToolFilter:
    """
    Filters tools to only allow read operations for research agents.
    """
    
    def __init__(self, config: Dict = TOOL_ACCESS_CONFIG):
        self.config = config
        self.allowed_tools: Set[str] = set()
        self.blocked_tools: Dict[str, str] = {}  # tool_name -> reason
        
        for tool_name, settings in config.items():
            if settings["allowed"]:
                self.allowed_tools.add(tool_name)
            else:
                self.blocked_tools[tool_name] = settings.get("reason", "Not allowed")
    
    def filter_tools(self, all_tools: List[Tool]) -> List[Tool]:
        """
        Filter tool list to only include allowed read-only tools.
        
        Args:
            all_tools: Complete list of available tools
            
        Returns:
            Filtered list with only read-only tools
        """
        filtered = []
        for tool in all_tools:
            if tool.name in self.allowed_tools:
                filtered.append(tool)
            else:
                logger.debug(f"Blocked tool {tool.name}: {self.blocked_tools.get(tool.name, 'Not in allowlist')}")
        
        return filtered
    
    def is_allowed(self, tool_name: str) -> bool:
        """Check if a specific tool is allowed."""
        return tool_name in self.allowed_tools
    
    def get_blocked_reason(self, tool_name: str) -> Optional[str]:
        """Get reason why a tool is blocked."""
        return self.blocked_tools.get(tool_name)
    
    def get_allowed_tools_by_category(self) -> Dict[str, List[str]]:
        """Get allowed tools grouped by category."""
        categories = {
            "web": [],
            "google_analytics": [],
            "gmail": [],
            "drive": [],
            "sheets": [],
            "calendar": [],
            "filesystem": [],
            "github": [],
        }
        
        for tool_name in self.allowed_tools:
            if tool_name.startswith("web_"):
                categories["web"].append(tool_name)
            elif tool_name.startswith("gcloud_") or tool_name.startswith("ga4_"):
                categories["google_analytics"].append(tool_name)
            elif tool_name.startswith("gmail_"):
                categories["gmail"].append(tool_name)
            elif tool_name.startswith("drive_"):
                categories["drive"].append(tool_name)
            elif tool_name.startswith("sheets_"):
                categories["sheets"].append(tool_name)
            elif tool_name.startswith("gcal_"):
                categories["calendar"].append(tool_name)
            elif tool_name in ["read_file", "list_directory", "search_files", "get_file_info", "directory_tree"]:
                categories["filesystem"].append(tool_name)
            elif tool_name.startswith("github_"):
                categories["github"].append(tool_name)
        
        return categories
```

### 3. Tool Execution Guard

```python
class ToolExecutionGuard:
    """
    Runtime guard that prevents execution of blocked tools even if they 
    somehow make it through the filter.
    """
    
    def __init__(self, filter: ReadOnlyToolFilter):
        self.filter = filter
        self.blocked_attempts: List[BlockedAttempt] = []
    
    async def execute_if_allowed(
        self, 
        tool_name: str, 
        tool_func: Callable,
        *args, 
        **kwargs
    ) -> ToolResult:
        """
        Execute tool only if allowed, otherwise return error.
        """
        if not self.filter.is_allowed(tool_name):
            reason = self.filter.get_blocked_reason(tool_name)
            self.blocked_attempts.append(BlockedAttempt(
                tool_name=tool_name,
                reason=reason,
                timestamp=datetime.now()
            ))
            
            logger.warning(f"Blocked attempt to execute {tool_name}: {reason}")
            
            return ToolResult(
                success=False,
                error=f"Tool '{tool_name}' is not available for research agents. Reason: {reason}",
                data=None
            )
        
        # Tool is allowed, execute it
        return await tool_func(*args, **kwargs)
    
    def get_blocked_attempts(self) -> List[BlockedAttempt]:
        """Get list of blocked tool execution attempts."""
        return self.blocked_attempts

class BlockedAttempt(BaseModel):
    tool_name: str
    reason: str
    timestamp: datetime
```

### 4. Integration with ResearcherAgent

```python
class ResearcherAgent:
    def __init__(
        self,
        agent_id: int,
        model: str,
        angle: AngleAssignment,
        all_tools: List[Tool],  # Full tool list
        config: ResearchConfig
    ):
        # Apply read-only filter
        self.tool_filter = ReadOnlyToolFilter()
        self.tools = self.tool_filter.filter_tools(all_tools)
        self.execution_guard = ToolExecutionGuard(self.tool_filter)
        
        # Log available tools
        available = self.tool_filter.get_allowed_tools_by_category()
        logger.info(f"Agent {agent_id} initialized with {len(self.tools)} read-only tools")
        for category, tools in available.items():
            if tools:
                logger.debug(f"  {category}: {len(tools)} tools")
    
    async def _execute_tool(self, tool_name: str, **kwargs) -> ToolResult:
        """Execute a tool through the guard."""
        tool_func = self._get_tool_function(tool_name)
        return await self.execution_guard.execute_if_allowed(
            tool_name, 
            tool_func, 
            **kwargs
        )
```

### 5. System Prompt Tool Instructions

Add to researcher agent prompt:

```markdown
## Available Tools

You have access to READ-ONLY tools for research. You can:

**Search & Fetch**
- `web_search`: Search the web
- `web_fetch`: Fetch webpage content

**Google Analytics**
- `gcloud_run_ga4_report`: Run analytics reports
- `gcloud_list_properties`: List GA4 properties

**Email (Read Only)**
- `gmail_search_messages`: Search emails
- `gmail_get_message`: Read email content
- ⚠️ You CANNOT send emails

**Files (Read Only)**
- `drive_search_files`: Search Google Drive
- `drive_read_file_content`: Read file content
- `read_file`: Read local files
- `list_directory`: List directory contents
- ⚠️ You CANNOT write, create, or delete files

**Spreadsheets (Read Only)**
- `sheets_get_values`: Read spreadsheet data
- ⚠️ You CANNOT modify spreadsheets

**Calendar (Read Only)**
- `gcal_list_events`: List calendar events
- `gcal_search_events`: Search events
- ⚠️ You CANNOT create, modify, or delete events

**GitHub (Read Only)**
- `github_search_repositories`: Search repos
- `github_search_code`: Search code
- `github_get_file_contents`: Read file contents
- ⚠️ You CANNOT create issues or PRs

If you attempt a blocked operation, you will receive an error. Plan your research using only read operations.
```

## Files to Create/Modify

### New Files
- `margot-backend/app/services/deep_research/tool_access.py`

### Modified Files
- `margot-backend/app/services/deep_research/researcher_agent.py` (integrate filter)
- `margot-backend/prompts/deep_research_agent.txt` (add tool instructions)

## Acceptance Criteria

- [ ] Tool filter correctly identifies 40+ read-only tools
- [ ] Tool filter blocks all write operations
- [ ] Execution guard prevents blocked tools at runtime
- [ ] Blocked attempts are logged
- [ ] Researcher agent receives filtered tool list
- [ ] System prompt documents available tools
- [ ] No false positives (legitimate read tools blocked)
- [ ] No false negatives (write tools allowed)

## Testing

```python
# Test 1: Filter produces correct count
filter = ReadOnlyToolFilter()
assert len(filter.allowed_tools) >= 40
assert len(filter.blocked_tools) >= 15

# Test 2: Specific tools correctly categorized
assert filter.is_allowed("web_search")
assert filter.is_allowed("gmail_get_message")
assert filter.is_allowed("read_file")
assert not filter.is_allowed("gmail_send_message")
assert not filter.is_allowed("write_file")
assert not filter.is_allowed("gcal_create_event")

# Test 3: Guard blocks execution
guard = ToolExecutionGuard(filter)
result = await guard.execute_if_allowed("gmail_send_message", mock_send, to="test@test.com")
assert result.success == False
assert "not available" in result.error
assert len(guard.blocked_attempts) == 1

# Test 4: Guard allows execution
result = await guard.execute_if_allowed("web_search", mock_search, query="test")
assert result.success == True
```

## Effort Estimate

**1.5 hours**
- Tool access configuration: 30 minutes
- Filter and guard classes: 30 minutes
- Integration with researcher agent: 15 minutes
- Testing: 15 minutes

## Dependencies

- DRP3-002 (ResearcherAgent class)

## Security Considerations

- Filter is allowlist-based (default deny)
- Runtime guard provides defense-in-depth
- All blocked attempts are logged for auditing
- New tools default to blocked until explicitly allowed

## Rollback Plan

Remove filter integration from ResearcherAgent to restore full tool access (not recommended for production).
