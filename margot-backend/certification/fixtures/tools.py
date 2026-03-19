"""Mock tool definitions in OpenAI function-calling schema (AGNOSTIC-401).

Six tools covering the common patterns used by the coordinator.
These are structural stand-ins, not full replicas of production schemas.
"""

WEB_SEARCH = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web for current information.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query.",
                }
            },
            "required": ["query"],
        },
    },
}

READ_FILE = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read a file from the local filesystem.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute path to the file.",
                },
                "encoding": {
                    "type": "string",
                    "description": "File encoding (default: utf-8).",
                },
            },
            "required": ["path"],
        },
    },
}

GMAIL_SEARCH = {
    "type": "function",
    "function": {
        "name": "gmail_search",
        "description": "Search Gmail inbox with query syntax.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Gmail search query.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return.",
                },
            },
            "required": ["query"],
        },
    },
}

RUN_GA4_REPORT = {
    "type": "function",
    "function": {
        "name": "run_ga4_report",
        "description": "Run a Google Analytics 4 report with custom dimensions and metrics.",
        "parameters": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "GA4 property ID.",
                },
                "dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Report dimensions.",
                },
                "metrics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Report metrics.",
                },
                "date_range": {
                    "type": "string",
                    "description": "Date range (e.g., 'last_7_days').",
                },
            },
            "required": ["property_id", "dimensions", "metrics"],
        },
    },
}

WRITE_FILE = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": "Write content to a file on the local filesystem.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute path to write the file.",
                },
                "content": {
                    "type": "string",
                    "description": "Content to write to the file.",
                },
            },
            "required": ["path", "content"],
        },
    },
}

LIST_DIRECTORY = {
    "type": "function",
    "function": {
        "name": "list_directory",
        "description": "List files and directories at a given path.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute path to the directory.",
                }
            },
            "required": ["path"],
        },
    },
}

# Convenience groupings
ALL_TOOLS = [WEB_SEARCH, READ_FILE, GMAIL_SEARCH, RUN_GA4_REPORT, WRITE_FILE, LIST_DIRECTORY]
FULL_TOOL_SET = [WEB_SEARCH, GMAIL_SEARCH, RUN_GA4_REPORT, READ_FILE, LIST_DIRECTORY]
