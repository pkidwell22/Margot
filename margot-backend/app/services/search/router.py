"""Search provider router — returns the correct provider by name."""

from app.services.search.brave_service import BraveSearchService
from app.services.firecrawl_service import FirecrawlService


def get_search_provider(provider_name: str):
    """Return a SearchProvider implementation by name."""
    if provider_name == "brave":
        return BraveSearchService()
    return FirecrawlService()  # default
