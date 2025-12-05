"""
PubMed API client for medical/biomedical research.

API key optional but recommended (3 req/s without, 10 req/s with).
"""

import aiohttp
import logging
from typing import List, Optional
from .base import KnowledgeSource, KnowledgeResult, CredibilityTier

logger = logging.getLogger(__name__)


class PubMedSource(KnowledgeSource):
    """PubMed E-utilities API client"""

    name = "pubmed"
    credibility_tier = CredibilityTier.PRIMARY
    rate_limit_delay = 0.35  # ~3 req/s without key

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def __init__(self, api_key: Optional[str] = None):
        super().__init__()
        self.api_key = api_key
        if api_key:
            self.rate_limit_delay = 0.1  # 10 req/s with key

    async def search(self, query: str, max_results: int = 5) -> List[KnowledgeResult]:
        """Search PubMed for articles"""
        await self._respect_rate_limit()
        results = []

        try:
            async with aiohttp.ClientSession() as session:
                # Step 1: Search for PMIDs
                pmids = await self._search_pmids(session, query, max_results)
                if not pmids:
                    return []

                # Step 2: Get summaries
                await self._respect_rate_limit()
                results = await self._get_summaries(session, pmids)

        except Exception as e:
            logger.error(f"[PUBMED] Error: {e}")

        return results

    async def _search_pmids(self, session: aiohttp.ClientSession, query: str, max_results: int) -> List[str]:
        """Search for PubMed IDs"""
        params = {
            "db": "pubmed",
            "term": query,
            "retmax": min(max_results, 20),
            "retmode": "json",
            "sort": "relevance"
        }
        if self.api_key:
            params["api_key"] = self.api_key

        async with session.get(self.ESEARCH_URL, params=params) as resp:
            if resp.status != 200:
                logger.warning(f"[PUBMED] Search failed: {resp.status}")
                return []

            data = await resp.json()
            return data.get("esearchresult", {}).get("idlist", [])

    async def _get_summaries(self, session: aiohttp.ClientSession, pmids: List[str]) -> List[KnowledgeResult]:
        """Get article summaries by PMIDs"""
        results = []

        params = {
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "json"
        }
        if self.api_key:
            params["api_key"] = self.api_key

        async with session.get(self.ESUMMARY_URL, params=params) as resp:
            if resp.status != 200:
                logger.warning(f"[PUBMED] Summary fetch failed: {resp.status}")
                return []

            data = await resp.json()
            result_data = data.get("result", {})

            for pmid in pmids:
                article = result_data.get(pmid)
                if not article or isinstance(article, list):
                    continue

                # Extract authors
                authors = []
                for author in article.get("authors", [])[:5]:
                    name = author.get("name", "")
                    if name:
                        authors.append(name)

                # Build content from title + source
                title = article.get("title", "")
                source_journal = article.get("source", "")
                pub_date = article.get("pubdate", "")

                content = title
                if source_journal:
                    content += f"\n\nPublished in: {source_journal}"
                if pub_date:
                    content += f" ({pub_date})"

                # Get DOI if available
                doi = ""
                for id_item in article.get("articleids", []):
                    if id_item.get("idtype") == "doi":
                        doi = id_item.get("value", "")
                        break

                results.append(KnowledgeResult(
                    source=self.name,
                    title=title,
                    content=self._truncate(content),
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    credibility_tier=self.credibility_tier.value,
                    published_date=pub_date,
                    authors=authors,
                    metadata={
                        "pmid": pmid,
                        "journal": source_journal,
                        "doi": doi,
                    }
                ))

        return results
