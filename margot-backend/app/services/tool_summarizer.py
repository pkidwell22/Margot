"""
Tool Result Summarizer for reducing context bloat.

Uses the configured fast model to summarize large tool results.
"""

from typing import Dict, Optional
import json
import logging

from app.config import settings

logger = logging.getLogger(__name__)


class ToolResultSummarizer:
    """
    Summarize large tool results to reduce context bloat.

    Uses a fast, cheap model for summarization to avoid expensive
    context overhead from large tool results (GA4 reports, web searches, etc).
    """

    def __init__(self, llm_service):
        """
        Initialize tool result summarizer.

        Args:
            llm_service: LLMService instance for summarization
        """
        self.llm_service = llm_service
        # Use configured fast model (defaults to gpt-4o-mini)
        # Add openai/ prefix only if not already present
        fast_model = settings.fast_model
        if "/" not in fast_model:
            fast_model = f"openai/{fast_model}"
        self.summarization_model = fast_model

        # Thresholds for when to summarize (characters)
        self.thresholds = {
            "search_web": 5000,  # 10 results × ~500 chars each
            "gcloud_run_ga4_report": 10000,  # Large GA4 reports
            "run_ga4_report": 10000,  # GA4 tool variant
            "read_file": 5000,  # Large files
            "file_read": 5000,  # File read variant
            "github_search_repos": 5000,  # Many repos
            "gcloud_gmail_search_messages": 10000,  # Email search + links
            "gmail_search_messages": 10000,  # Gmail variant
            "gcloud_gmail_list_messages": 10000,  # Inbox listing + links
            "gmail_list_messages": 10000,  # Gmail variant
            "gcloud_gmail_get_message": 12000,  # Full email body + links
            "gmail_get_message": 12000,  # Full email body + links
            "gcloud_gmail_get_thread": 15000,  # Thread with full bodies + links
            "gmail_get_thread": 15000,  # Thread with full bodies + links
            "gcloud_drive_search_files": 3000,  # Drive search
            "drive_search_files": 3000,  # Drive variant
            "default": 5000,
        }

    def should_summarize(self, tool_name: str, result: Dict) -> bool:
        """
        Check if result should be summarized based on size.

        Args:
            tool_name: Name of the tool that generated the result
            result: Tool result dict

        Returns:
            True if result should be summarized, False otherwise
        """
        try:
            result_str = json.dumps(result)
            threshold = self.thresholds.get(tool_name, self.thresholds["default"])
            should_summarize = len(result_str) > threshold

            if should_summarize:
                logger.info(
                    f"Tool result {tool_name} exceeds threshold ({len(result_str)} > {threshold} chars)"
                )

            return should_summarize
        except (TypeError, ValueError) as e:
            logger.warning(
                f"Failed to check summarization threshold for {tool_name}: {e}"
            )
            return False

    async def summarize(
        self,
        tool_name: str,
        result: Dict,
        max_summary_tokens: int = 500,
    ) -> str:
        """
        Summarize tool result using LLM.

        Args:
            tool_name: Name of the tool
            result: Full tool result
            max_summary_tokens: Maximum tokens for summary

        Returns:
            Concise summary string
        """
        # Truncate very large results before sending to summarizer
        # (Protect against extreme cases)
        result_str = json.dumps(result, indent=2)
        if len(result_str) > 20000:
            result_str = result_str[:20000] + "\n\n... (truncated)"
            logger.info(
                f"Truncated {tool_name} result to 20K chars before summarization"
            )

        # Create summarization prompt
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a data summarization expert. "
                    "Extract only the KEY facts and findings from tool results. "
                    "Be concise but comprehensive. "
                    "Focus on actionable information and important metrics. "
                    "Use bullet points and clear structure."
                ),
            },
            {
                "role": "user",
                "content": self._get_summarization_prompt(tool_name, result_str),
            },
        ]

        # Call cheap model for summarization
        try:
            response = await self.llm_service.get_completion(
                messages=messages,
                model=self.summarization_model,
                temperature=0.3,
                max_tokens=max_summary_tokens,
            )

            summary = response.get("content", "")
            logger.info(
                f"Summarized {tool_name} result: {len(result_str)} chars → {len(summary)} chars"
            )
            return summary

        except Exception as e:
            logger.error(f"Summarization failed for {tool_name}: {e}")
            # Fallback: return truncated original
            return result_str[:2000] + "\n\n... (summarization failed, truncated)"

    def _get_summarization_prompt(self, tool_name: str, result_str: str) -> str:
        """
        Get tool-specific summarization prompt.

        Args:
            tool_name: Name of the tool
            result_str: Full result as string

        Returns:
            Formatted prompt for summarization
        """

        if tool_name in ["search_web"]:
            return f"""Summarize these web search results. Include:
- Number of results found
- Key findings (2-3 main points)
- Notable sources/domains
- Important dates or statistics

Keep under 300 words.

Search Results:
{result_str}
"""

        elif tool_name in ["gcloud_run_ga4_report", "run_ga4_report"]:
            return f"""Summarize this GA4 analytics report. Include:
- Date range analyzed
- Total revenue and key metrics
- Number of data points
- Notable trends or peaks
- Average daily values

Keep under 250 words.

GA4 Report:
{result_str}
"""

        elif tool_name in ["read_file", "file_read"]:
            return f"""Summarize this file content. Include:
- File type and structure
- Key functions/sections
- Main purpose or functionality
- Important variables or config

Keep under 200 words.

File Content:
{result_str}
"""

        elif tool_name in ["github_search_repos"]:
            return f"""Summarize these GitHub search results. Include:
- Number of repositories found
- Popular repos (stars, forks)
- Main languages/technologies
- Key features or patterns

Keep under 250 words.

GitHub Results:
{result_str}
"""

        elif tool_name in [
            "gcloud_gmail_search_messages",
            "gmail_search_messages",
            "gcloud_gmail_list_messages",
            "gmail_list_messages",
        ]:
            return f"""Summarize these email search results. Include:
- Number of emails found
- Key senders and subjects
- Date range
- Main topics or themes
- Important action items
- ALL URL links exactly as full URLs (do not shorten)
- Explicitly list any Upwork links from `primary_upwork_link` / `upwork_links`

Keep under 200 words.

Email Results:
{result_str}
"""

        elif tool_name in [
            "gcloud_gmail_get_message",
            "gmail_get_message",
            "gcloud_gmail_get_thread",
            "gmail_get_thread",
        ]:
            return f"""Summarize this email content. Include:
- Sender, subject, and date
- Short summary of the actual message intent
- Any actionable next step
- ALL URL links exactly as full URLs (do not shorten)
- Explicitly call out Upwork links if present

Keep under 220 words.

Email Content:
{result_str}
"""

        elif tool_name in ["gcloud_drive_search_files", "drive_search_files"]:
            return f"""Summarize these Drive search results. Include:
- Number of files found
- File types and sizes
- Recent modifications
- Main folders/organization

Keep under 200 words.

Drive Results:
{result_str}
"""

        else:
            # Generic summarization
            return f"""Summarize this {tool_name} result. Include:
- Key findings or data points
- Important metrics or numbers
- Main conclusions
- Notable details

Keep under 300 words.

Tool Result:
{result_str}
"""

    async def summarize_if_needed(
        self,
        tool_name: str,
        result: Dict,
    ) -> str:
        """
        Summarize tool result if it exceeds threshold, otherwise return as JSON.

        Optimized to serialize only once, reusing the serialized string for
        both threshold checking and return value.

        Args:
            tool_name: Name of the tool
            result: Full tool result

        Returns:
            Either summary (str) or original result (JSON str)
        """
        # Single serialization for both threshold check and potential return
        try:
            result_str = json.dumps(result)
        except (TypeError, ValueError) as e:
            logger.warning(f"Failed to serialize result for {tool_name}: {e}")
            return str(result)[:5000]

        threshold = self.thresholds.get(tool_name, self.thresholds["default"])

        if len(result_str) > threshold:
            logger.info(
                f"Tool result {tool_name} exceeds threshold ({len(result_str)} > {threshold} chars)"
            )
            # Summarize large result using pre-serialized string
            try:
                summary = await self._summarize_from_string(tool_name, result_str)
                return f"[SUMMARIZED] {summary}"
            except Exception as e:
                # Fallback to truncated JSON if summarization fails
                logger.error(f"Summarization failed, using truncated fallback: {e}")
                return (
                    result_str[:5000]
                    + "\n\n... (truncated due to size, summarization failed)"
                )
        else:
            # Small result - return pre-serialized string
            return result_str

    async def _summarize_from_string(
        self,
        tool_name: str,
        result_str: str,
        max_summary_tokens: int = 500,
    ) -> str:
        """
        Summarize pre-serialized tool result using LLM.

        Args:
            tool_name: Name of the tool
            result_str: Pre-serialized result string
            max_summary_tokens: Maximum tokens for summary

        Returns:
            Concise summary string
        """
        # Truncate very large results before sending to summarizer
        if len(result_str) > 20000:
            result_str = result_str[:20000] + "\n\n... (truncated)"
            logger.info(
                f"Truncated {tool_name} result to 20K chars before summarization"
            )

        # Create summarization prompt
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a data summarization expert. "
                    "Extract only the KEY facts and findings from tool results. "
                    "Be concise but comprehensive. "
                    "Focus on actionable information and important metrics. "
                    "Use bullet points and clear structure."
                ),
            },
            {
                "role": "user",
                "content": self._get_summarization_prompt(tool_name, result_str),
            },
        ]

        # Call cheap model for summarization
        response = await self.llm_service.get_completion(
            messages=messages,
            model=self.summarization_model,
            temperature=0.3,
            max_tokens=max_summary_tokens,
        )

        summary = response.get("content", "")
        logger.info(
            f"Summarized {tool_name} result: {len(result_str)} chars -> {len(summary)} chars"
        )
        return summary


# Singleton instance for use across the application
_tool_summarizer: Optional[ToolResultSummarizer] = None


def get_tool_summarizer(llm_service) -> ToolResultSummarizer:
    """Get or create singleton tool summarizer instance."""
    global _tool_summarizer

    if _tool_summarizer is None:
        _tool_summarizer = ToolResultSummarizer(llm_service)
        logger.info(f"Tool summarizer initialized with {settings.fast_model}")

    return _tool_summarizer
