"""
Browser Use configuration builders.

Constructs Browser Use objects (LLM, Browser) from Margot settings.
"""

import logging
from typing import Optional

from browser_use import Browser, ChatOpenAI

logger = logging.getLogger(__name__)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def build_primary_llm(settings) -> ChatOpenAI:
    """Build primary browser LLM via OpenRouter."""
    return ChatOpenAI(
        model=settings.browser_model,
        base_url=OPENROUTER_BASE_URL,
        api_key=settings.openrouter_api_key,
    )


def build_fallback_llm(settings) -> Optional[ChatOpenAI]:
    """Build fallback browser LLM via OpenRouter, or None if not configured."""
    if not settings.browser_model_fallback:
        return None
    return ChatOpenAI(
        model=settings.browser_model_fallback,
        base_url=OPENROUTER_BASE_URL,
        api_key=settings.openrouter_api_key,
    )


def build_browser(settings) -> Browser:
    """Build Browser instance from connection strategy setting.

    For ``cdp_url``: creates ``Browser(cdp_url=...)`` targeting an already-running
    Chrome with CDP enabled.

    For ``system_chrome``: uses ``Browser.from_system_chrome()`` which auto-detects
    Chrome and user profile.  May require Chrome to be fully closed first.
    """
    strategy = settings.browser_use_connection_strategy

    if strategy == "system_chrome":
        logger.info("[BROWSER_USE] Using system_chrome connection strategy")
        return Browser.from_system_chrome(
            headless=settings.browser_use_headless,
        )

    # Default: cdp_url
    logger.info(
        "[BROWSER_USE] Using cdp_url connection strategy: %s",
        settings.browser_use_cdp_url,
    )
    return Browser(
        cdp_url=settings.browser_use_cdp_url,
        headless=settings.browser_use_headless,
    )
