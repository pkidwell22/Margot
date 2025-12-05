"""
arXiv API client for academic preprints.

No authentication required. Rate limit: 1 request per 3 seconds (strict!).
"""

import aiohttp
import logging
import xml.etree.ElementTree as ET
from typing import List, Optional
from .base import KnowledgeSource, KnowledgeResult, CredibilityTier

logger = logging.getLogger(__name__)


class ArxivSource(KnowledgeSource):
    """arXiv API client"""

    name = "arxiv"
    credibility_tier = CredibilityTier.PRIMARY
    rate_limit_delay = 3.0  # Strict: 1 request per 3 seconds

    BASE_URL = "http://export.arxiv.org/api/query"

    # XML namespaces
    ATOM_NS = "{http://www.w3.org/2005/Atom}"
    ARXIV_NS = "{http://arxiv.org/schemas/atom}"

    async def search(self, query: str, max_results: int = 5, category: Optional[str] = None) -> List[KnowledgeResult]:
        """Search arXiv for papers"""
        await self._respect_rate_limit()
        results = []

        try:
            # Build search query
            search_query = query
            if category:
                search_query = f"cat:{category} AND ({query})"

            params = {
                "search_query": f"all:{search_query}",
                "start": 0,
                "max_results": min(max_results, 10),
                "sortBy": "relevance",
                "sortOrder": "descending"
            }

            async with aiohttp.ClientSession() as session:
                async with session.get(self.BASE_URL, params=params) as resp:
                    if resp.status != 200:
                        logger.warning(f"[ARXIV] Search failed: {resp.status}")
                        return []

                    xml_text = await resp.text()
                    results = self._parse_response(xml_text)

        except Exception as e:
            logger.error(f"[ARXIV] Error: {e}")

        return results

    def _parse_response(self, xml_text: str) -> List[KnowledgeResult]:
        """Parse Atom XML response"""
        results = []

        try:
            root = ET.fromstring(xml_text)

            for entry in root.findall(f"{self.ATOM_NS}entry"):
                # Extract fields
                title = self._get_text(entry, f"{self.ATOM_NS}title")
                summary = self._get_text(entry, f"{self.ATOM_NS}summary")
                published = self._get_text(entry, f"{self.ATOM_NS}published")

                # Get authors
                authors = []
                for author in entry.findall(f"{self.ATOM_NS}author"):
                    name = self._get_text(author, f"{self.ATOM_NS}name")
                    if name:
                        authors.append(name)

                # Get links
                pdf_url = ""
                abstract_url = ""
                for link in entry.findall(f"{self.ATOM_NS}link"):
                    href = link.get("href", "")
                    if link.get("title") == "pdf":
                        pdf_url = href
                    elif link.get("type") == "text/html":
                        abstract_url = href

                # Get categories
                categories = []
                for cat in entry.findall(f"{self.ARXIV_NS}primary_category"):
                    term = cat.get("term")
                    if term:
                        categories.append(term)
                for cat in entry.findall(f"{self.ATOM_NS}category"):
                    term = cat.get("term")
                    if term and term not in categories:
                        categories.append(term)

                # Get arXiv ID
                arxiv_id = self._get_text(entry, f"{self.ATOM_NS}id")
                if arxiv_id:
                    arxiv_id = arxiv_id.split("/abs/")[-1]

                results.append(KnowledgeResult(
                    source=self.name,
                    title=self._clean_text(title),
                    content=self._truncate(self._clean_text(summary)),
                    url=abstract_url or f"https://arxiv.org/abs/{arxiv_id}",
                    credibility_tier=self.credibility_tier.value,
                    published_date=published[:10] if published else None,
                    authors=authors[:5],  # Limit authors
                    metadata={
                        "arxiv_id": arxiv_id,
                        "pdf_url": pdf_url,
                        "categories": categories,
                    }
                ))

        except ET.ParseError as e:
            logger.error(f"[ARXIV] XML parse error: {e}")

        return results

    def _get_text(self, element: ET.Element, tag: str) -> str:
        """Get text from XML element"""
        el = element.find(tag)
        return el.text if el is not None and el.text else ""

    def _clean_text(self, text: str) -> str:
        """Clean up text (remove extra whitespace)"""
        return " ".join(text.split())
