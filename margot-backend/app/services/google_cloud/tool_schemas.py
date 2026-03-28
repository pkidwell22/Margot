"""Google tool schema definitions — single source of truth.

Every Google tool exposed to the LLM is defined here as a dict with
name, description, and inputSchema. Both the direct runtime and the
subprocess MCP server import from this module.

To add a new tool: add its schema dict to the TOOLS list below,
then register its handler in marketing_tools.py or productivity_tools.py.
"""  # noqa: E501

TOOLS = [
    # GA4 - Account & Property Management
    {
        "name": "get_account_summaries",
        "description": "Get all GA4 account summaries accessible to the user. Returns accounts with their properties.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_property_details",
        "description": "Get detailed metadata for a GA4 property including timezone, currency, industry category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "GA4 property ID (e.g., '[CLIENT_PROPERTY_ID]')",
                }
            },
            "required": ["property_id"],
        },
    },
    {
        "name": "find_ga4_property",
        "description": "Find GA4 property by fuzzy search across all accessible properties. Useful when user mentions property by name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search term (e.g., 'gatedepot', 'gate depot', '[CLIENT_PROPERTY_ID]')",
                }
            },
            "required": ["query"],
        },
    },
    # GA4 - Data Streams
    {
        "name": "list_data_streams",
        "description": "List all data streams for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_data_stream",
        "description": "Get detailed info for a specific data stream.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
            },
            "required": ["property_id", "stream_id"],
        },
    },
    # GA4 - Google Ads
    {
        "name": "list_google_ads_links",
        "description": "List Google Ads links for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "find_google_ads_link",
        "description": "Find Google Ads links (alias for list_google_ads_links).",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    # GA4 - Custom Dimensions & Metrics
    {
        "name": "get_custom_dimensions_and_metrics",
        "description": "Get all custom dimensions and metrics for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "list_custom_dimensions",
        "description": "List all custom dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "list_custom_metrics",
        "description": "List all custom metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_custom_dimension",
        "description": "Get specific custom dimension details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "dimension_name": {"type": "string"},
            },
            "required": ["property_id", "dimension_name"],
        },
    },
    {
        "name": "get_custom_metric",
        "description": "Get specific custom metric details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "metric_name": {"type": "string"},
            },
            "required": ["property_id", "metric_name"],
        },
    },
    # GA4 - Conversions & Key Events
    {
        "name": "list_conversion_events",
        "description": "List all conversion events for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_conversion_event",
        "description": "Get specific conversion event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"},
            },
            "required": ["property_id", "event_name"],
        },
    },
    {
        "name": "list_key_events",
        "description": "List all key events (formerly conversions).",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_key_event",
        "description": "Get specific key event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"},
            },
            "required": ["property_id", "event_name"],
        },
    },
    # GA4 - Measurement Protocol
    {
        "name": "list_measurement_protocol_secrets",
        "description": "List Measurement Protocol secrets for server-side tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
            },
            "required": ["property_id", "stream_id"],
        },
    },
    {
        "name": "get_measurement_protocol_secret",
        "description": "Get specific Measurement Protocol secret.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
                "secret_name": {"type": "string"},
            },
            "required": ["property_id", "stream_id", "secret_name"],
        },
    },
    # GA4 - Reporting (Enhanced + New)
    {
        "name": "run_ga4_report",
        "description": """Run basic GA4 report. Returns pre-calculated metric totals to avoid LLM arithmetic errors.

CRITICAL REVENUE METRICS:
- Use 'totalRevenue' for revenue queries (NOT 'revenue'!)
- Use 'purchaseRevenue' for e-commerce purchase revenue specifically
- Use 'transactions' for transaction counts (returns count, not $)

VALID GA4 METRICS (use these exact names):
- totalRevenue: Total revenue in USD (all sources)
- purchaseRevenue: E-commerce purchase revenue
- transactions: Number of completed transactions (count)
- ecommercePurchases: Count of purchase events (count)
- sessions: Number of sessions
- activeUsers: Number of active users
- screenPageViews: Number of page views
- eventCount: Number of events
- averageSessionDuration: Average session length in seconds

PARAMETER FORMATS:
- start_date: YYYY-MM-DD format (e.g., '2025-10-25') or 'yesterday'/'today'/'NdaysAgo'
- end_date: YYYY-MM-DD format (e.g., '2025-11-13') or 'yesterday'/'today'/'NdaysAgo'
- dimensions: Array of dimension names (e.g., ['date', 'pagePath'])
- metrics: Array of metric names from the list above

DIMENSION EXAMPLES (for dimensions parameter):
- date: Daily breakdown (API returns YYYYMMDD format)
- pagePath: By page URL
- eventName: By event type
- country: By geographic region

For full GA4 API schema: https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "property_id",
                "start_date",
                "end_date",
                "dimensions",
                "metrics",
            ],
        },
    },
    {
        "name": "run_report",
        "description": """Run advanced GA4 report with filtering, sorting, and multiple date ranges. Pre-calculates all metric totals server-side.

REVENUE METRICS: Use 'totalRevenue' for revenue (NOT 'revenue'!), 'purchaseRevenue' for e-commerce only.
COMMON METRICS: totalRevenue, purchaseRevenue, transactions (count!), sessions, activeUsers, screenPageViews
See run_ga4_report for full metric list.""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "date_ranges": {"type": "array", "items": {"type": "object"}},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "dimension_filter": {"type": "object"},
                "metric_filter": {"type": "object"},
                "order_bys": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer"},
            },
            "required": ["property_id", "date_ranges", "dimensions", "metrics"],
        },
    },
    {
        "name": "run_realtime_report",
        "description": "Get real-time GA4 data (last 30 minutes). Shows active users right now.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer"},
            },
            "required": ["property_id", "dimensions", "metrics"],
        },
    },
    {
        "name": "list_ga4_properties",
        "description": "List all accessible GA4 properties.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_ga4_top_pages",
        "description": "Get top-performing pages from GA4.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["property_id", "start_date", "end_date"],
        },
    },
    # GSC Tools
    {
        "name": "query_gsc_analytics",
        "description": "Query Google Search Console analytics (basic).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["site_url", "start_date", "end_date"],
        },
    },
    {
        "name": "list_gsc_sites",
        "description": "List all verified Google Search Console sites.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_gsc_top_queries",
        "description": "Get top search queries from GSC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["site_url", "start_date", "end_date"],
        },
    },
    {
        "name": "gsc_search_analytics_query",
        "description": "Run advanced Search Console analytics query with multiple dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "row_limit": {"type": "integer", "default": 1000},
            },
            "required": ["site_url", "start_date", "end_date", "dimensions"],
        },
    },
    {
        "name": "gsc_sitemaps_list",
        "description": "List all sitemaps for a GSC property.",
        "inputSchema": {
            "type": "object",
            "properties": {"site_url": {"type": "string"}},
            "required": ["site_url"],
        },
    },
    {
        "name": "find_gsc_site",
        "description": "Find GSC site by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    # GMC Tools
    {
        "name": "gmc_accounts_list",
        "description": "List all Google Merchant Center accounts.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "gmc_accounts_get",
        "description": "Get detailed metadata for GMC account.",
        "inputSchema": {
            "type": "object",
            "properties": {"merchant_id": {"type": "string"}},
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_accounts_issues_list",
        "description": "List all account-level issues for GMC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100},
            },
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_products_list",
        "description": "List products in GMC with pagination support.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100},
                "page_token": {"type": "string"},
            },
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_products_get",
        "description": "Get detailed info for specific GMC product.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "product_id": {"type": "string"},
            },
            "required": ["merchant_id", "product_id"],
        },
    },
    {
        "name": "find_gmc_account",
        "description": "Find GMC account by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    # Gmail Tools - Search & Listing
    {
        "name": "gmail_search_messages",
        "description": "Search Gmail messages using Gmail query syntax (e.g., 'from:support@example.com is:unread').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Gmail search query"},
                "max_results": {"type": "integer", "default": 10},
                "include_spam_trash": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "gmail_list_messages",
        "description": "List Gmail messages in mailbox or by label.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label_ids": {"type": "array", "items": {"type": "string"}},
                "max_results": {"type": "integer", "default": 10},
                "page_token": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "gmail_list_threads",
        "description": "List Gmail email threads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "label_ids": {"type": "array", "items": {"type": "string"}},
                "max_results": {"type": "integer", "default": 10},
            },
            "required": [],
        },
    },
    # Gmail Tools - Message Reading
    {
        "name": "gmail_get_message",
        "description": "Get full Gmail message details including body and attachments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string", "description": "Gmail message ID"},
                "format": {
                    "type": "string",
                    "default": "full",
                    "enum": ["full", "metadata", "minimal"],
                },
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "gmail_get_thread",
        "description": "Get all messages in a Gmail thread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thread_id": {"type": "string", "description": "Gmail thread ID"},
                "format": {"type": "string", "default": "full"},
            },
            "required": ["thread_id"],
        },
    },
    {
        "name": "gmail_get_attachment",
        "description": "Download a Gmail attachment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "attachment_id": {"type": "string"},
            },
            "required": ["message_id", "attachment_id"],
        },
    },
    # Gmail Tools - Message Sending
    {
        "name": "gmail_send_message",
        "description": "Send a new Gmail message with optional file attachments. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipient email addresses",
                },
                "subject": {"type": "string"},
                "body": {
                    "type": "string",
                    "description": "Email body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "cc": {"type": "array", "items": {"type": "string"}},
                "bcc": {"type": "array", "items": {"type": "string"}},
                "reply_to": {"type": "string"},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
                "attachments": {
                    "type": "array",
                    "description": "List of file attachments. Three modes: local path, base64 content, or Drive file ID.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Local file path to attach",
                            },
                            "content": {
                                "type": "string",
                                "description": "Base64-encoded file content (alternative to path)",
                            },
                            "drive_file_id": {
                                "type": "string",
                                "description": "Google Drive file ID to attach. Google Workspace files (Docs/Sheets/Slides) are exported automatically.",
                            },
                            "export_format": {
                                "type": "string",
                                "description": "Export format for Google Workspace files: pdf, docx, xlsx, csv, pptx, txt, html. Defaults to pdf for Docs/Slides, xlsx for Sheets.",
                            },
                            "filename": {
                                "type": "string",
                                "description": "Override filename (required if using content)",
                            },
                            "content_type": {
                                "type": "string",
                                "description": "MIME type override (optional)",
                            },
                        },
                    },
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "gmail_create_draft",
        "description": "Create a Gmail draft message without sending, with optional attachments. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipient email addresses",
                },
                "subject": {"type": "string", "description": "Email subject"},
                "body": {
                    "type": "string",
                    "description": "Email body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "cc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "CC recipients",
                },
                "bcc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "BCC recipients",
                },
                "reply_to": {"type": "string", "description": "Reply-to address"},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
                "attachments": {
                    "type": "array",
                    "description": "List of file attachments. Three modes: local path, base64 content, or Drive file ID.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Local file path to attach",
                            },
                            "content": {
                                "type": "string",
                                "description": "Base64-encoded file content (alternative to path)",
                            },
                            "drive_file_id": {
                                "type": "string",
                                "description": "Google Drive file ID to attach. Google Workspace files are exported automatically.",
                            },
                            "export_format": {
                                "type": "string",
                                "description": "Export format for Google Workspace files: pdf, docx, xlsx, csv, pptx, txt, html.",
                            },
                            "filename": {
                                "type": "string",
                                "description": "Override filename (required if using content)",
                            },
                            "content_type": {
                                "type": "string",
                                "description": "MIME type override (optional)",
                            },
                        },
                    },
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "gmail_reply_to_message",
        "description": "Reply to an existing Gmail message. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "body": {
                    "type": "string",
                    "description": "Reply body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "reply_all": {"type": "boolean", "default": False},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
            },
            "required": ["message_id", "body"],
        },
    },
    # Gmail Tools - Labels & Organization
    {
        "name": "gmail_list_labels",
        "description": "List all Gmail labels (folders).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "gmail_modify_labels",
        "description": "Add or remove labels from Gmail messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}},
                "add_labels": {"type": "array", "items": {"type": "string"}},
                "remove_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_mark_as_read",
        "description": "Mark Gmail messages as read.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_mark_as_unread",
        "description": "Mark Gmail messages as unread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    # Gmail Tools - Batch Operations
    {
        "name": "gmail_batch_delete",
        "description": "Delete multiple Gmail messages (move to trash or permanently delete).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}},
                "permanent": {"type": "boolean", "default": False},
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_batch_archive",
        "description": "Archive multiple Gmail messages (remove from INBOX).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    # Drive Tools - File Search & Listing
    {
        "name": "drive_search_files",
        "description": "Search files in Google Drive using Drive API query syntax (name contains 'X', mimeType='Y', starred = true, etc.).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Drive API query syntax"},
                "max_results": {"type": "integer", "default": 20},
                "order_by": {"type": "string", "default": "modifiedTime desc"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "drive_list_files_in_folder",
        "description": "List files in a specific Google Drive folder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder_id": {"type": "string"},
                "max_results": {"type": "integer", "default": 20},
                "order_by": {"type": "string", "default": "name"},
            },
            "required": ["folder_id"],
        },
    },
    {
        "name": "drive_list_recent_files",
        "description": "List recently modified files in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_results": {"type": "integer", "default": 20},
                "days": {"type": "integer", "default": 7},
            },
            "required": [],
        },
    },
    # Drive Tools - File Reading & Metadata
    {
        "name": "drive_get_file_metadata",
        "description": "Get detailed metadata for a Google Drive file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "include_permissions": {"type": "boolean", "default": False},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "drive_read_file_content",
        "description": "Read content of a Google Drive file (Docs, Sheets, text files, PDFs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "mime_type": {"type": "string"},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "drive_export_google_doc",
        "description": "Export a Google Doc as text, HTML, PDF, or DOCX.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "format": {
                    "type": "string",
                    "default": "text",
                    "enum": ["text", "html", "pdf", "docx"],
                },
            },
            "required": ["file_id"],
        },
    },
    # Drive Tools - File Operations
    {
        "name": "drive_download_file",
        "description": "Download a file from Google Drive to local filesystem.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "destination_path": {"type": "string"},
            },
            "required": ["file_id", "destination_path"],
        },
    },
    {
        "name": "drive_upload_file",
        "description": "Upload a file to Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "name": {"type": "string"},
                "parent_folder_id": {"type": "string"},
                "mime_type": {"type": "string"},
            },
            "required": ["file_path"],
        },
    },
    # Drive Tools - Folder Operations
    {
        "name": "drive_list_folders",
        "description": "List folders in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_folder_id": {"type": "string"},
                "max_results": {"type": "integer", "default": 20},
            },
            "required": [],
        },
    },
    {
        "name": "drive_create_folder",
        "description": "Create a new folder in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "parent_folder_id": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    # Google Sheets Tools
    {
        "name": "sheets_get_values",
        "description": "Get values from a Google Sheets range. Supports A1 notation (Sheet1!A1:C10, Sheet1, A:A, 1:1).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The spreadsheet ID from the URL",
                },
                "range": {
                    "type": "string",
                    "description": "A1 notation range (e.g., 'Sheet1!A1:C10', 'Sheet1', 'A:A')",
                },
                "value_render_option": {
                    "type": "string",
                    "description": "FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA",
                },
            },
            "required": ["spreadsheet_id", "range"],
        },
    },
    {
        "name": "sheets_get_multiple_ranges",
        "description": "Get values from multiple ranges in one efficient request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "ranges": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of A1 notation ranges",
                },
                "value_render_option": {
                    "type": "string",
                    "description": "FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA",
                },
            },
            "required": ["spreadsheet_id", "ranges"],
        },
    },
    {
        "name": "sheets_get_metadata",
        "description": "Get spreadsheet metadata (sheet names, dimensions, etc.).",
        "inputSchema": {
            "type": "object",
            "properties": {"spreadsheet_id": {"type": "string"}},
            "required": ["spreadsheet_id"],
        },
    },
    {
        "name": "sheets_update_values",
        "description": "Update values in a spreadsheet range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "A1 notation (e.g., 'Sheet1!A1:C3')",
                },
                "values": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": "2D array of values [[row1], [row2], ...]",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "sheets_append_values",
        "description": "Append rows to the end of a sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "Range to append to (e.g., 'Sheet1!A:C')",
                },
                "values": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": "2D array of values to append",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "sheets_batch_update",
        "description": "Perform multiple range updates in one efficient request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "updates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "range": {"type": "string"},
                            "values": {
                                "type": "array",
                                "items": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                    "description": "List of {range, values} update objects",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "updates"],
        },
    },
    {
        "name": "sheets_clear_range",
        "description": "Clear values from a range (keeps formatting).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "A1 notation range to clear",
                },
            },
            "required": ["spreadsheet_id", "range"],
        },
    },
    {
        "name": "sheets_copy_paste",
        "description": "Copy data from one range to another.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "source_range": {
                    "type": "string",
                    "description": "Source range in A1 notation",
                },
                "destination_range": {
                    "type": "string",
                    "description": "Destination range in A1 notation",
                },
                "paste_type": {
                    "type": "string",
                    "description": "NORMAL, VALUES, or FORMAT",
                },
            },
            "required": ["spreadsheet_id", "source_range", "destination_range"],
        },
    },
    {
        "name": "sheets_spreadsheet_batch_update",
        "description": "Execute batch update requests for spreadsheet formatting, structure, and validation. Use for creating sheets, adding dropdowns, setting column widths, formatting cells, freezing rows. NOT for writing values - use sheets_update_values or sheets_batch_update instead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The spreadsheet ID",
                },
                "requests": {
                    "type": "array",
                    "description": "List of request objects per Sheets API batchUpdate spec. Common types: addSheet, deleteSheet, updateSheetProperties, setDataValidation, updateDimensionProperties, repeatCell, mergeCells, updateBorders, autoResizeDimensions",
                    "items": {"type": "object"},
                },
            },
            "required": ["spreadsheet_id", "requests"],
        },
    },
    # Google Calendar Tools
    {
        "name": "gcal_list_calendars",
        "description": "List user's Google Calendars (primary and secondary calendars).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "show_deleted": {
                    "type": "boolean",
                    "description": "Include deleted calendars",
                },
                "show_hidden": {
                    "type": "boolean",
                    "description": "Include hidden calendars",
                },
            },
        },
    },
    {
        "name": "gcal_get_primary_calendar",
        "description": "Get details of the user's primary Google Calendar.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "gcal_list_events",
        "description": "List calendar events in a date range. Defaults to upcoming events from now.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format, e.g., '2025-01-20T00:00:00Z')",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format)",
                },
                "max_results": {
                    "type": "number",
                    "description": "Maximum events to return (1-2500, default: 10)",
                },
                "order_by": {
                    "type": "string",
                    "description": "'startTime' or 'updated'",
                },
                "single_events": {
                    "type": "boolean",
                    "description": "Expand recurring events into instances (default: true)",
                },
                "q": {"type": "string", "description": "Free text search query"},
            },
        },
    },
    {
        "name": "gcal_get_event",
        "description": "Get details of a specific calendar event by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_search_events",
        "description": "Search calendar events by text query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text search query"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format)",
                },
                "max_results": {
                    "type": "number",
                    "description": "Maximum results (1-2500, default: 25)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "gcal_create_event",
        "description": "Create a new calendar event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Event title (required)"},
                "start": {
                    "type": "string",
                    "description": "Start datetime (RFC3339, e.g., '2025-01-20T10:00:00-08:00') or date (YYYY-MM-DD for all-day)",
                },
                "end": {
                    "type": "string",
                    "description": "End datetime (RFC3339) or date",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "description": {"type": "string", "description": "Event description"},
                "location": {"type": "string", "description": "Event location"},
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of attendee email addresses",
                },
                "all_day": {
                    "type": "boolean",
                    "description": "Whether this is an all-day event",
                },
                "timezone": {
                    "type": "string",
                    "description": "Timezone (e.g., 'America/Los_Angeles')",
                },
            },
            "required": ["summary", "start", "end"],
        },
    },
    {
        "name": "gcal_quick_add",
        "description": "Create event from natural language (e.g., 'Lunch with John tomorrow at noon', 'Team meeting next Tuesday 2-3pm').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Natural language event description",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "gcal_update_event",
        "description": "Update an existing calendar event. Only specified fields will be changed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID (required)"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "summary": {"type": "string", "description": "New event title"},
                "start": {
                    "type": "string",
                    "description": "New start datetime (RFC3339) or date",
                },
                "end": {
                    "type": "string",
                    "description": "New end datetime (RFC3339) or date",
                },
                "description": {
                    "type": "string",
                    "description": "New description (empty string to clear)",
                },
                "location": {
                    "type": "string",
                    "description": "New location (empty string to clear)",
                },
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "New attendee list (replaces existing)",
                },
                "all_day": {
                    "type": "boolean",
                    "description": "Change to/from all-day event",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_delete_event",
        "description": "Delete a calendar event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID (required)"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "send_notifications": {
                    "type": "boolean",
                    "description": "Send cancellation emails to attendees (default: true)",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_create_recurring_event",
        "description": "Create a recurring calendar event with customizable patterns (daily, weekly, monthly, yearly, or custom RRULE).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Event title (required)"},
                "start": {
                    "type": "string",
                    "description": "Start datetime of first occurrence (RFC3339, e.g., '2025-01-20T10:00:00-05:00')",
                },
                "end": {
                    "type": "string",
                    "description": "End datetime of first occurrence (RFC3339)",
                },
                "recurrence_rule": {
                    "type": "string",
                    "description": "Recurrence pattern: 'DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY', or custom RRULE string",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "description": {"type": "string", "description": "Event description"},
                "location": {"type": "string", "description": "Event location"},
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of attendee email addresses",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of occurrences (e.g., 10 for 10 repetitions)",
                },
                "until": {
                    "type": "string",
                    "description": "End date for recurrence (YYYYMMDD format, e.g., '20250131')",
                },
                "timezone": {
                    "type": "string",
                    "description": "Timezone (e.g., 'America/New_York')",
                },
            },
            "required": ["summary", "start", "end", "recurrence_rule"],
        },
    },
    {
        "name": "gcal_list_recurring_instances",
        "description": "List all instances of a recurring event within a time range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {
                    "type": "string",
                    "description": "Recurring event ID (required)",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Lower bound (RFC3339 format)",
                },
                "time_max": {
                    "type": "string",
                    "description": "Upper bound (RFC3339 format)",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum instances to return (default: 10, max: 2500)",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_check_freebusy",
        "description": "Check free/busy status for one or more calendars in a time range. Useful for finding when someone is available.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format, required)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format, required)",
                },
                "calendar_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Calendar IDs to check (default: ['primary'])",
                },
            },
            "required": ["time_min", "time_max"],
        },
    },
    {
        "name": "gcal_find_available_slots",
        "description": "Find available time slots in a date range, respecting working hours and existing events. Useful for scheduling meetings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "time_min": {
                    "type": "string",
                    "description": "Start of search range (RFC3339 format, required)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End of search range (RFC3339 format, required)",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Required slot duration in minutes (default: 60)",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID to check (default: 'primary')",
                },
                "working_hours_start": {
                    "type": "integer",
                    "description": "Start of working hours (24h format, default: 9)",
                },
                "working_hours_end": {
                    "type": "integer",
                    "description": "End of working hours (24h format, default: 17)",
                },
            },
            "required": ["time_min", "time_max"],
        },
    },
    # PageSpeed Insights Tools
    {
        "name": "pagespeed_run_analysis",
        "description": """Run Google PageSpeed Insights analysis on a URL.

    Analyzes website performance using Lighthouse and returns comprehensive metrics including:
    - Core Web Vitals (LCP, FID, CLS)
    - Performance score (0-100)
    - Accessibility, Best Practices, and SEO scores
    - Optimization opportunities with potential savings
    - Real user experience data (CrUX) when available

    Use cases:
    - Performance auditing for client websites
    - SEO optimization analysis
    - Core Web Vitals monitoring
    - Mobile vs desktop comparison
    - Before/after optimization validation

    Note: URL must be publicly accessible (not localhost or private networks).
    Rate limit: 25 queries per 100 seconds per user.
    """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to analyze (must be publicly accessible, starting with http:// or https://)",
                },
                "strategy": {
                    "type": "string",
                    "enum": ["mobile", "desktop"],
                    "description": "Analysis strategy: 'mobile' (default) or 'desktop'",
                },
                "categories": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "PERFORMANCE",
                            "ACCESSIBILITY",
                            "BEST_PRACTICES",
                            "SEO",
                        ],
                    },
                    "description": "Categories to analyze (default: ['PERFORMANCE']). Options: PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO",
                },
                "locale": {
                    "type": "string",
                    "description": "Locale for formatted results (default: 'en'). Examples: 'en', 'es', 'fr', 'de'",
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "pagespeed_compare_mobile_desktop",
        "description": """Run PageSpeed analysis for both mobile and desktop strategies.

    Returns side-by-side comparison of:
    - Category scores (Performance, Accessibility, Best Practices, SEO)
    - Core Web Vitals for both mobile and desktop
    - Score differences to identify mobile/desktop gaps
    - Optimization opportunities for each platform

    Use cases:
    - Responsive design validation
    - Mobile-first optimization
    - Cross-device performance analysis
    - Identifying platform-specific issues

    Note: This executes two separate API calls (mobile + desktop).
    Rate limit applies: 25 queries per 100 seconds per user.
    """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to analyze (must be publicly accessible)",
                },
                "categories": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "PERFORMANCE",
                            "ACCESSIBILITY",
                            "BEST_PRACTICES",
                            "SEO",
                        ],
                    },
                    "description": "Categories to analyze (default: ['PERFORMANCE'])",
                },
            },
            "required": ["url"],
        },
    },
    # === SHEETS SEMANTIC TOOLS ===
    {
        "name": "sheets_find_rows",
        "description": "Find rows in a Google Sheet by header-name + value filters. Returns matching rows with their row numbers and data. Use this to discover rows before updating with sheets_update_cell_by_lookup or sheets_update_row_by_lookup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab (e.g., 'Sheet1').",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "filters": {
                    "type": "object",
                    "description": 'Filter criteria as {header_name: expected_value}. All filters must match (AND). Example: {"Status": "Not Started", "Owner": "Patrick"}.',
                },
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "sheets_update_cell_by_lookup",
        "description": "Update a single cell in a Google Sheet by header-based row lookup + column name. Fails if 0 or 2+ rows match the filter — narrow your filter for exactly one match.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab.",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "row_match": {
                    "type": "object",
                    "description": "Filter to find the target row: {header_name: value}. Must match exactly one row.",
                },
                "column_name": {
                    "type": "string",
                    "description": "Header name of the column to update.",
                },
                "new_value": {
                    "type": "string",
                    "description": "New value to write to the cell.",
                },
            },
            "required": [
                "spreadsheet_id",
                "sheet_name",
                "row_match",
                "column_name",
                "new_value",
            ],
        },
    },
    {
        "name": "sheets_update_row_by_lookup",
        "description": "Update multiple cells in a single row by header-based lookup. Fails if 0 or 2+ rows match. Provide updates as {column_name: new_value} for each cell to change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab.",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "row_match": {
                    "type": "object",
                    "description": "Filter to find the target row: {header_name: value}. Must match exactly one row.",
                },
                "updates": {
                    "type": "object",
                    "description": 'Cells to update: {column_name: new_value}. Example: {"Status": "Done", "Owner": "Patrick"}.',
                },
            },
            "required": ["spreadsheet_id", "sheet_name", "row_match", "updates"],
        },
    },
    # === DOCS TOOLS ===
    {
        "name": "docs_create_document",
        "description": "Create a native Google Doc from generated text. Prefer this over drive_upload_file when turning chat/report content into a Google Doc. Optionally place the document in a Drive folder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title for the new Google Doc.",
                },
                "content": {
                    "type": "string",
                    "description": "Initial content to insert into the new document.",
                },
                "parent_folder_id": {
                    "type": "string",
                    "description": "Optional Drive folder ID to move the new document into.",
                },
            },
            "required": ["title"],
        },
    },
    {
        "name": "docs_get_document_structure",
        "description": "Get the block-level structure of a Google Doc. Returns blocks with synthetic block_index, text content, character index ranges, and heading/paragraph/list classification. Use this before docs_edit_block to discover block targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID (from the URL after /d/).",
                },
            },
            "required": ["document_id"],
        },
    },
    {
        "name": "docs_replace_text",
        "description": "Global find-and-replace across an entire Google Doc. Replaces all occurrences of old_text with new_text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "old_text": {
                    "type": "string",
                    "description": "Text to find in the document.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text.",
                },
                "match_case": {
                    "type": "boolean",
                    "description": "Whether the search is case-sensitive (default: true).",
                },
            },
            "required": ["document_id", "old_text", "new_text"],
        },
    },
    {
        "name": "docs_edit_block",
        "description": "Edit a single block in a Google Doc using anchored patch. Requires expected_text to match current content (safety check). Always call docs_get_document_structure first to get block targets. Table cells are read-only in v1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "anchor": {
                    "type": "object",
                    "description": "Block selector: {block_index: N} for ordinal lookup or {contains_text: '...'} for text search. Use block_index from docs_get_document_structure.",
                },
                "expected_text": {
                    "type": "string",
                    "description": "Text expected at the anchor location. Must match current content exactly (after normalization). Prevents stale edits.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text for the block.",
                },
            },
            "required": ["document_id", "anchor", "expected_text", "new_text"],
        },
    },
    {
        "name": "docs_insert_section_after_heading",
        "description": "Insert a new report/document section after an existing heading section in a Google Doc. This is a higher-level helper for updating docs without manually resolving anchors. Optionally runs docs_format_markdown afterward.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "after_heading": {
                    "type": "string",
                    "description": "Heading text to insert after. Matches a unique existing heading section.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text for the new inserted section.",
                },
                "content": {
                    "type": "string",
                    "description": "Body content for the new section. Markdown/report text is allowed.",
                },
                "heading_level": {
                    "type": "integer",
                    "description": "Heading level for the new section (1-6, default: 2).",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Whether to run docs_format_markdown after insertion (default: true).",
                },
            },
            "required": ["document_id", "after_heading", "section_heading", "content"],
        },
    },
    {
        "name": "docs_replace_section_by_heading",
        "description": "Replace an existing heading section in a Google Doc by heading text. By default this keeps the existing heading and replaces only the section body. Optionally provide new_heading to rewrite the full section heading too.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text of the section to replace.",
                },
                "content": {
                    "type": "string",
                    "description": "New body content for the section. Markdown/report text is allowed.",
                },
                "new_heading": {
                    "type": "string",
                    "description": "Optional replacement heading text. If omitted, the existing heading is preserved.",
                },
                "heading_level": {
                    "type": "integer",
                    "description": "Optional heading level to use when new_heading is provided (1-6).",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Whether to run docs_format_markdown after replacement (default: true).",
                },
            },
            "required": ["document_id", "section_heading", "content"],
        },
    },
    # === DOCS FORMATTING TOOLS ===
    {
        "name": "docs_format_text",
        "description": "Apply text-level formatting (bold, italic, underline, font size, color, links) to targeted text in a Google Doc. Only the properties you specify are changed; other styles are preserved. Use docs_get_document_structure first to identify targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index} for explicit range, {block_index: N} for a block, {text: '...', occurrence: 1, section_heading: '...'} for exact substring match, or {heading_section: '...'} for a heading and its content.",
                },
                "bold": {
                    "type": "boolean",
                    "description": "Set bold on (true) or off (false).",
                },
                "italic": {
                    "type": "boolean",
                    "description": "Set italic on (true) or off (false).",
                },
                "underline": {
                    "type": "boolean",
                    "description": "Set underline on (true) or off (false).",
                },
                "strikethrough": {
                    "type": "boolean",
                    "description": "Set strikethrough on (true) or off (false).",
                },
                "font_size": {
                    "type": "integer",
                    "description": "Font size in points (e.g. 12, 14, 18).",
                },
                "foreground_color": {
                    "type": "string",
                    "description": "Text color as hex string (e.g. '#FF0000' for red).",
                },
                "link_url": {
                    "type": "string",
                    "description": "URL to apply as hyperlink. Empty string removes existing link.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_format_paragraph",
        "description": "Apply paragraph-level formatting (heading style, alignment, spacing, indentation) to targeted paragraphs in a Google Doc. Use namedStyleType to set heading levels (HEADING_1 through HEADING_6, TITLE, SUBTITLE, NORMAL_TEXT). Only specified properties are changed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index}, {block_index: N}, {text: '...'}, or {heading_section: '...'}.",
                },
                "named_style": {
                    "type": "string",
                    "description": "Named style type: NORMAL_TEXT, HEADING_1, HEADING_2, HEADING_3, HEADING_4, HEADING_5, HEADING_6, TITLE, SUBTITLE.",
                },
                "alignment": {
                    "type": "string",
                    "description": "Paragraph alignment: START, CENTER, END, JUSTIFIED.",
                },
                "line_spacing": {
                    "type": "number",
                    "description": "Line spacing multiplier (e.g. 1.0 for single, 1.15, 1.5, 2.0 for double).",
                },
                "space_above": {
                    "type": "integer",
                    "description": "Space above paragraph in points.",
                },
                "space_below": {
                    "type": "integer",
                    "description": "Space below paragraph in points.",
                },
                "indent_start": {
                    "type": "integer",
                    "description": "Start indentation in points.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_apply_list",
        "description": "Apply or remove bullet/numbered list formatting on targeted paragraphs in a Google Doc. Flat lists only (no nesting).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index}, {block_index: N}, {text: '...'}, or {heading_section: '...'}.",
                },
                "list_type": {
                    "type": "string",
                    "description": "List type: BULLET (default), NUMBER, or REMOVE to clear list formatting.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_format_markdown",
        "description": "Deterministic post-create cleanup for documents containing markdown text. Converts heading markers (# ## ###) to native heading styles, removes --- horizontal rules, converts markdown bullet/numbered lists to native lists, and converts **bold**/*italic* markers to native formatting. Call this immediately after docs_create_document when the source content is markdown or report text. Does NOT handle markdown tables (pipe syntax) — those remain as-is.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID to clean up.",
                },
            },
            "required": ["document_id"],
        },
    },
    # === DOCS IMAGE TOOLS ===
    {
        "name": "docs_insert_image",
        "description": "Insert an image from an HTTPS URL into a Google Doc. Use insert_at to specify where (same contract as docs_insert_table). Only publicly fetchable HTTPS URLs are supported.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "insert_at": {
                    "type": "object",
                    "description": "Insertion target: {index: N}, {after_block: N}, {after_heading: '...'}, or {end: true}.",
                },
                "image_url": {
                    "type": "string",
                    "description": "Publicly accessible HTTPS image URL.",
                },
                "width": {
                    "type": "integer",
                    "description": "Optional image width in points.",
                },
                "height": {
                    "type": "integer",
                    "description": "Optional image height in points.",
                },
            },
            "required": ["document_id", "insert_at", "image_url"],
        },
    },
    # === DOCS REPORT COMPOSITION ===
    {
        "name": "docs_compose_report",
        "description": "Create a polished Google Doc report from structured section data. Produces native formatting (headings, tables, bullet lists, numbered action plans) without markdown intermediaries. Each section has a type (text, table, metrics, bullets, action_plan) and is rendered using native Docs API calls. Tables for 'table' and 'metrics' types are created as native Docs tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Report title.",
                },
                "sections": {
                    "type": "array",
                    "description": "Ordered list of report sections.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "heading": {
                                "type": "string",
                                "description": "Section heading text.",
                            },
                            "level": {
                                "type": "integer",
                                "description": "Heading level (2-4). Default: 2.",
                            },
                            "type": {
                                "type": "string",
                                "enum": ["text", "table", "metrics", "action_plan", "bullets"],
                                "description": "Section content type.",
                            },
                            "content": {
                                "type": "string",
                                "description": "Body text for 'text' and 'bullets' types. For bullets, separate items with newlines.",
                            },
                            "rows": {
                                "type": "array",
                                "items": {"type": "array", "items": {"type": "string"}},
                                "description": "Table data for 'table' type. First row is headers.",
                            },
                            "metrics": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": "string"},
                                        "value": {"type": "string"},
                                        "change": {"type": "string"},
                                    },
                                },
                                "description": "KPI list for 'metrics' type. Each: {label, value, change}.",
                            },
                            "actions": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "action": {"type": "string"},
                                        "owner": {"type": "string"},
                                        "deadline": {"type": "string"},
                                    },
                                },
                                "description": "Action items for 'action_plan' type. Each: {action, owner?, deadline?}.",
                            },
                            "caption": {
                                "type": "string",
                                "description": "Optional caption below table or metrics block.",
                            },
                        },
                        "required": ["heading", "type"],
                    },
                },
                "subtitle": {
                    "type": "string",
                    "description": "Optional subtitle/metadata line below the title.",
                },
                "parent_folder_id": {
                    "type": "string",
                    "description": "Optional Google Drive folder ID to place the document in.",
                },
                "include_provenance": {
                    "type": "boolean",
                    "description": "Whether to add a 'Generated by Margot' footer (default: true).",
                },
            },
            "required": ["title", "sections"],
        },
    },
    # === DOCS SECTION UPDATE TOOLS ===
    {
        "name": "docs_append_to_section",
        "description": "Append content to the end of an existing section in a Google Doc. Preserves existing section content. Safer than docs_replace_section_by_heading for additive updates. Formatting is scoped to the inserted content only — never runs whole-document cleanup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text of the section to append to.",
                },
                "content": {
                    "type": "string",
                    "description": "Content to append.",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Format the inserted content (default: true). Scoped to inserted range only.",
                },
            },
            "required": ["document_id", "section_heading", "content"],
        },
    },
    # === DOCS QA TOOLS ===
    {
        "name": "docs_qa_check",
        "description": "Run quality assurance checks on a Google Doc. Detects markdown remnants, escaped newlines, residual composer anchors, heading hierarchy issues, missing sections, empty sections, and style compliance. Use after docs_compose_report or section update tools to verify document quality before claiming completion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "expected_sections": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of section heading texts that should be present.",
                },
            },
            "required": ["document_id"],
        },
    },
    # === DOCS TABLE TOOLS ===
    {
        "name": "docs_insert_table",
        "description": "Insert an N×M table at a target position in a Google Doc. Use insert_at to specify where: {index: N} for explicit position, {after_block: N} to insert after a block, {after_heading: '...'} to insert after a heading section, or {end: true} to append at document end. Call docs_get_document_structure first to identify insertion targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "insert_at": {
                    "type": "object",
                    "description": "Insertion target: {index: N}, {after_block: N}, {after_heading: '...'}, or {end: true}.",
                },
                "rows": {
                    "type": "integer",
                    "description": "Number of rows in the table.",
                },
                "columns": {
                    "type": "integer",
                    "description": "Number of columns in the table.",
                },
            },
            "required": ["document_id", "insert_at", "rows", "columns"],
        },
    },
    {
        "name": "docs_update_table_cells",
        "description": "Populate cell text by row/column position in an existing table. Use table_index (0-based ordinal from docs_get_document_structure) to identify the table. Each cell is specified as {row: N, column: N, text: '...'}.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "table_index": {
                    "type": "integer",
                    "description": "0-based table ordinal from structure readback (table_index field on table_cell blocks).",
                },
                "cells": {
                    "type": "array",
                    "description": "List of cells to populate: [{row: 0, column: 0, text: 'Header'}, ...].",
                    "items": {
                        "type": "object",
                        "properties": {
                            "row": {"type": "integer"},
                            "column": {"type": "integer"},
                            "text": {"type": "string"},
                        },
                        "required": ["row", "column", "text"],
                    },
                },
            },
            "required": ["document_id", "table_index", "cells"],
        },
    },
    {
        "name": "docs_share_document",
        "description": "Share a Google Doc with a specific collaborator by email. Supports reader, commenter, and writer roles. Uses Drive permissions API. Returns permission ID and document link for delivery confirmation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID to share.",
                },
                "email": {
                    "type": "string",
                    "description": "The email address of the collaborator to share with.",
                },
                "role": {
                    "type": "string",
                    "enum": ["reader", "commenter", "writer"],
                    "default": "reader",
                    "description": "Permission role: reader (view only), commenter (view + comment), writer (full edit).",
                },
                "notify": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to send a notification email to the collaborator.",
                },
            },
            "required": ["document_id", "email"],
        },
    },
    # === SLIDES TOOLS ===
    {
        "name": "slides_get_presentation_structure",
        "description": "Get the slide-and-shape-level structure of a Google Slides presentation. Returns slides with their text-bearing shapes including object_id, placeholder_type, and text content. Use this before slides_edit_shape_text to discover shape targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID (from the URL after /d/).",
                },
            },
            "required": ["presentation_id"],
        },
    },
    {
        "name": "slides_replace_text",
        "description": "Global find-and-replace across an entire Google Slides presentation. Replaces all occurrences of old_text with new_text in all shapes on all slides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID.",
                },
                "old_text": {
                    "type": "string",
                    "description": "Text to find in the presentation.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text.",
                },
                "match_case": {
                    "type": "boolean",
                    "description": "Whether the search is case-sensitive (default: true).",
                },
            },
            "required": ["presentation_id", "old_text", "new_text"],
        },
    },
    {
        "name": "slides_edit_shape_text",
        "description": "Edit text in a single shape on a Google Slide using anchored patch. Requires expected_text to match current content (safety check). Always call slides_get_presentation_structure first to get shape targets. Use object_id (preferred) or placeholder_type as anchor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID.",
                },
                "anchor": {
                    "type": "object",
                    "description": "Shape selector: {slide_id, object_id} for direct lookup or {slide_id, placeholder_type: 'TITLE'|'SUBTITLE'|'BODY'} for placeholder match. object_id is preferred.",
                },
                "expected_text": {
                    "type": "string",
                    "description": "Text expected in the shape. Must match current content exactly. Prevents stale edits.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text for the shape.",
                },
            },
            "required": ["presentation_id", "anchor", "expected_text", "new_text"],
        },
    },
    # Helper Tools
    {
        "name": "summary",
        "description": "Get unified summary of all accessible GA4/GSC/GMC resources.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
]

