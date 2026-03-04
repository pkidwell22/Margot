# DCR-001: Audit Usage and Cost Baseline

## Tool Inventory

**Source**: `app/mcp/google_cloud_mcp_server.py:3576` (`TOOL_FUNCTIONS` dict)
**Total**: 85 tools

### By Family

| Family | Count | Connection Type | Tools |
|--------|-------|----------------|-------|
| **GA4 Account & Property** | 3 | marketing | `get_account_summaries`, `get_property_details`, `find_ga4_property` |
| **GA4 Data Streams** | 2 | marketing | `list_data_streams`, `get_data_stream` |
| **GA4 Google Ads** | 2 | marketing | `list_google_ads_links`, `find_google_ads_link` |
| **GA4 Custom Dims/Metrics** | 5 | marketing | `get_custom_dimensions_and_metrics`, `list_custom_dimensions`, `list_custom_metrics`, `get_custom_dimension`, `get_custom_metric` |
| **GA4 Conversions/Key Events** | 4 | marketing | `list_conversion_events`, `get_conversion_event`, `list_key_events`, `get_key_event` |
| **GA4 Measurement Protocol** | 2 | marketing | `list_measurement_protocol_secrets`, `get_measurement_protocol_secret` |
| **GA4 Reporting** | 5 | marketing | `run_ga4_report`, `run_report`, `run_realtime_report`, `list_ga4_properties`, `get_ga4_top_pages` |
| **GSC** | 6 | marketing | `query_gsc_analytics`, `list_gsc_sites`, `get_gsc_top_queries`, `gsc_search_analytics_query`, `gsc_sitemaps_list`, `find_gsc_site` |
| **GMC** | 6 | marketing | `gmc_accounts_list`, `gmc_accounts_get`, `gmc_accounts_issues_list`, `gmc_products_list`, `gmc_products_get`, `find_gmc_account` |
| **Gmail** | 15 | productivity | `gmail_search_messages`, `gmail_list_messages`, `gmail_list_threads`, `gmail_get_message`, `gmail_get_thread`, `gmail_get_attachment`, `gmail_send_message`, `gmail_create_draft`, `gmail_reply_to_message`, `gmail_list_labels`, `gmail_modify_labels`, `gmail_mark_as_read`, `gmail_mark_as_unread`, `gmail_batch_delete`, `gmail_batch_archive` |
| **Drive** | 10 | productivity | `drive_search_files`, `drive_list_files_in_folder`, `drive_list_recent_files`, `drive_get_file_metadata`, `drive_read_file_content`, `drive_export_google_doc`, `drive_download_file`, `drive_upload_file`, `drive_list_folders`, `drive_create_folder` |
| **Sheets** | 9 | productivity | `sheets_get_values`, `sheets_get_multiple_ranges`, `sheets_get_metadata`, `sheets_update_values`, `sheets_append_values`, `sheets_batch_update`, `sheets_clear_range`, `sheets_copy_paste`, `sheets_spreadsheet_batch_update` |
| **Calendar** | 13 | productivity | `gcal_list_calendars`, `gcal_get_primary_calendar`, `gcal_list_events`, `gcal_get_event`, `gcal_search_events`, `gcal_create_event`, `gcal_quick_add`, `gcal_update_event`, `gcal_delete_event`, `gcal_create_recurring_event`, `gcal_list_recurring_instances`, `gcal_check_freebusy`, `gcal_find_available_slots` |
| **PageSpeed** | 2 | productivity | `pagespeed_run_analysis`, `pagespeed_compare_mobile_desktop` |
| **Helper** | 1 | marketing | `summary` |

### Summary

| Category | Tools |
|----------|-------|
| Marketing (GA4 + GSC + GMC + Helper) | 36 |
| Productivity (Gmail + Drive + Sheets + Calendar + PageSpeed) | 49 |
| **Total** | **85** |

---

## TOOL_CONNECTION_MAPPING Coverage

**Source**: `app/mcp/google_cloud_client.py:17`
**Entries**: 65

### Gaps (20 tools in TOOL_FUNCTIONS but missing from TOOL_CONNECTION_MAPPING)

All are marketing tools that fall back to default connection resolution:

| Tool | Needed Connection |
|------|------------------|
| `get_account_summaries` | marketing |
| `get_property_details` | marketing |
| `get_conversion_event` | marketing |
| `get_custom_dimension` | marketing |
| `get_custom_dimensions_and_metrics` | marketing |
| `get_custom_metric` | marketing |
| `get_data_stream` | marketing |
| `get_key_event` | marketing |
| `get_measurement_protocol_secret` | marketing |
| `list_conversion_events` | marketing |
| `list_custom_dimensions` | marketing |
| `list_custom_metrics` | marketing |
| `list_data_streams` | marketing |
| `list_google_ads_links` | marketing |
| `list_key_events` | marketing |
| `list_measurement_protocol_secrets` | marketing |
| `find_gmc_account` | marketing |
| `find_google_ads_link` | marketing |
| `find_gsc_site` | marketing |
| `summary` | marketing |

### Stale Entry

`gsc_sites_list` exists in mapping but not in `TOOL_FUNCTIONS` — should be `list_gsc_sites`.

### Action Items for DCR-003

1. The new `TOOL_CONNECTION_TYPE` dict in `credential_provider.py` must include all 85 tools (not just 65).
2. Remove stale `gsc_sites_list` alias.

---

## Execution Path

```
chat_tools.py:1525  ──→  google_cloud_client.py:call_tool()
    (gcloud_* branch)        ├── JSON-RPC over stdio
                              └── google_cloud_mcp_server.py (subprocess)
                                   ├── load_credentials() [thread-local _context]
                                   └── TOOL_FUNCTIONS[name](**args) → Google APIs

tool_router.py:160  ──→  (same path, used by deep research subagents)

task_executor.py    ──→  chat_tools.py:execute_tool_call() → (same path)
```

**Both chat and task executor converge at the same `gcloud_*` branch in `chat_tools.py:1525`.**

---

## Subprocess Overhead

| Metric | Value | Source |
|--------|-------|--------|
| Cold start sleep | 0.5s | `google_cloud_client.py:148` |
| MCP init handshake | Variable | `connect()` method |
| Per-call timeout | 90s | `google_cloud_client.py:232` |
| Request serialization | asyncio.Lock | `google_cloud_client.py:296` |
| Buffer limit | 10MB | `google_cloud_client.py` |

---

## Mutating Tools (for shadow/fallback safety)

| Family | Mutating Tools |
|--------|---------------|
| Gmail | `gmail_send_message`, `gmail_create_draft`, `gmail_reply_to_message`, `gmail_modify_labels`, `gmail_mark_as_read`, `gmail_mark_as_unread`, `gmail_batch_delete`, `gmail_batch_archive` |
| Sheets | `sheets_update_values`, `sheets_append_values`, `sheets_batch_update`, `sheets_clear_range`, `sheets_copy_paste`, `sheets_spreadsheet_batch_update` |
| Drive | `drive_upload_file`, `drive_create_folder` |
| Calendar | `gcal_create_event`, `gcal_quick_add`, `gcal_update_event`, `gcal_delete_event`, `gcal_create_recurring_event` |

**Total mutating**: 21 tools (all productivity)
**Marketing tools**: 0 mutating (all read-only) — simplifies DCR-003 rollout significantly
