"""
Deep Research V2 - Source Assessor

Assesses credibility and quality of sources based on domain,
content analysis, and contextual factors.
"""

import logging
import re
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from urllib.parse import urlparse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# =============================================================================
# DATA MODELS
# =============================================================================

class SourceAssessment(BaseModel):
    """Result of source credibility assessment."""
    url: str
    domain: str
    initial_tier: int = Field(ge=1, le=4)
    final_tier: int = Field(ge=1, le=4)
    adjustments: List[Tuple[str, float]] = Field(default_factory=list)
    rationale: str = ""
    source_type: str = "unknown"  # academic, news, government, corporate, blog, social


class TierInfo(BaseModel):
    """Information about a credibility tier."""
    tier: int
    name: str
    description: str
    indicators: List[str]
    domains: List[str]


# =============================================================================
# SOURCE ASSESSOR
# =============================================================================

class SourceAssessor:
    """
    Assess credibility and quality of sources.

    Implements 4-tier credibility system based on:
    - Domain reputation
    - Content quality indicators
    - Publication date
    - Bias indicators
    """

    CREDIBILITY_TIERS: Dict[int, Dict[str, Any]] = {
        1: {
            "name": "Highest",
            "description": "Most reliable sources - primary, official, peer-reviewed",
            "indicators": [
                "Peer-reviewed academic journals",
                "Government official sources (.gov)",
                "Primary documents and data",
                "Major wire services (Reuters, AP, AFP)",
                "Established newspapers of record (NYT, WSJ, BBC)",
            ],
            "domains": [
                ".gov", ".edu",
                "reuters.com", "apnews.com", "afp.com",
                "bbc.com", "bbc.co.uk",
                "nytimes.com", "wsj.com", "washingtonpost.com",
                "nature.com", "science.org", "sciencedirect.com",
                "pubmed.ncbi.nlm.nih.gov", "scholar.google.com",
            ],
            "domain_patterns": [
                r"\.gov$", r"\.gov\.", r"\.edu$", r"\.edu\.",
            ],
        },
        2: {
            "name": "Good",
            "description": "Generally reliable with some caveats",
            "indicators": [
                "University sources without peer review",
                "Industry reports (Gartner, McKinsey, Forrester)",
                "Expert interviews and quotes",
                "Reputable trade publications",
                "Well-sourced investigative journalism",
            ],
            "domains": [
                "gartner.com", "mckinsey.com", "hbr.org", "forrester.com",
                "economist.com", "ft.com", "bloomberg.com",
                "arstechnica.com", "theverge.com", "wired.com",
                "politico.com", "theatlantic.com", "npr.org",
                "mit.edu", "stanford.edu", "harvard.edu",
            ],
            "domain_patterns": [],
        },
        3: {
            "name": "Moderate",
            "description": "Useful but verify claims independently",
            "indicators": [
                "Wikipedia (check citations)",
                "Company press releases (factual but biased)",
                "Expert blogs with track record",
                "News aggregators",
                "Industry newsletters",
            ],
            "domains": [
                "wikipedia.org", "medium.com",
                "businessinsider.com", "forbes.com",
                "techcrunch.com", "venturebeat.com",
                "cnbc.com", "cnn.com",
            ],
            "domain_patterns": [],
        },
        4: {
            "name": "Low",
            "description": "Use with heavy verification",
            "indicators": [
                "Social media posts",
                "Anonymous sources",
                "Promotional content",
                "Outdated sources (>3 years for fast-moving topics)",
                "Sources with clear conflicts of interest",
                "User-generated content without editorial oversight",
            ],
            "domains": [
                "twitter.com", "x.com", "reddit.com", "facebook.com",
                "linkedin.com", "quora.com", "pinterest.com",
                "instagram.com", "tiktok.com",
            ],
            "domain_patterns": [
                r"blog\.", r"\.blogspot\.", r"wordpress\.com",
            ],
        },
    }

    # Keywords that suggest promotional/biased content
    PROMOTIONAL_KEYWORDS = [
        "buy now", "limited time", "exclusive offer", "sign up",
        "subscribe", "download now", "free trial", "best price",
        "revolutionary", "game-changing", "industry-leading",
        "world's best", "guaranteed", "risk-free",
    ]

    # Keywords that suggest academic/research content
    ACADEMIC_KEYWORDS = [
        "peer-reviewed", "study", "research", "methodology",
        "findings", "analysis", "data", "hypothesis",
        "journal", "published", "doi:", "abstract",
    ]

    def __init__(self):
        """Initialize the source assessor."""
        self.tiers = self.CREDIBILITY_TIERS.copy()
        logger.info(f"[SOURCE_ASSESSOR] Initialized with {len(self.tiers)} tiers")

    def assess_source(
        self,
        url: str,
        content: str = "",
        topic: str = "",
        publication_date: Optional[str] = None
    ) -> SourceAssessment:
        """
        Assess a source's credibility.

        Args:
            url: Source URL
            content: Page content (optional, improves accuracy)
            topic: Research topic (for context-aware assessment)
            publication_date: Publication date if known

        Returns:
            SourceAssessment with tier and rationale
        """
        # Extract and clean domain
        domain = self._extract_domain(url)
        source_type = self._classify_source_type(url, domain)

        # Get initial tier from domain
        initial_tier = self._tier_from_domain(domain, url)

        # Calculate adjustments based on content
        adjustments = []

        if content:
            # Check for citations (improves tier)
            if self._has_citations(content):
                adjustments.append(("Has citations/references", -0.3))

            # Check for promotional language (worsens tier)
            if self._has_promotional_language(content):
                adjustments.append(("Contains promotional language", +0.5))

            # Check for academic indicators (improves tier)
            if self._has_academic_indicators(content):
                adjustments.append(("Has academic indicators", -0.3))

        # Check for date-based adjustments
        if publication_date:
            date_obj = self._parse_date(publication_date)
            if date_obj and self._is_outdated(date_obj, topic):
                adjustments.append(("Content may be outdated", +0.5))

        # Calculate final tier
        adjustment_sum = sum(adj[1] for adj in adjustments)
        final_tier = max(1, min(4, round(initial_tier + adjustment_sum)))

        # Generate rationale
        rationale = self._generate_rationale(
            domain, initial_tier, final_tier, adjustments, source_type
        )

        return SourceAssessment(
            url=url,
            domain=domain,
            initial_tier=initial_tier,
            final_tier=final_tier,
            adjustments=adjustments,
            rationale=rationale,
            source_type=source_type,
        )

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            # Remove www. prefix
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except Exception:
            return url

    def _tier_from_domain(self, domain: str, url: str) -> int:
        """Determine initial tier based on domain."""
        url_lower = url.lower()
        domain_lower = domain.lower()

        # Check each tier's domains and patterns
        for tier, config in self.tiers.items():
            # Check exact domain matches
            for tier_domain in config["domains"]:
                if tier_domain.startswith("."):
                    # Check domain suffix (like .gov, .edu)
                    if domain_lower.endswith(tier_domain) or f"{tier_domain}/" in url_lower:
                        return tier
                else:
                    # Check if domain contains or equals
                    if tier_domain in domain_lower:
                        return tier

            # Check domain patterns
            for pattern in config.get("domain_patterns", []):
                if re.search(pattern, domain_lower):
                    return tier

        # Default to Tier 3 for unknown domains
        return 3

    def _classify_source_type(self, url: str, domain: str) -> str:
        """Classify the type of source."""
        domain_lower = domain.lower()
        url_lower = url.lower()

        if ".gov" in url_lower or ".gov/" in url_lower:
            return "government"
        if ".edu" in url_lower or ".edu/" in url_lower:
            return "academic"
        if any(d in domain_lower for d in ["nature.com", "science.org", "pubmed", "scholar"]):
            return "academic"
        if any(d in domain_lower for d in ["reuters", "apnews", "bbc", "nytimes", "wsj"]):
            return "news"
        if any(d in domain_lower for d in ["twitter", "x.com", "reddit", "facebook", "linkedin"]):
            return "social"
        if any(d in domain_lower for d in ["medium.com", "blog", "wordpress"]):
            return "blog"
        if any(d in domain_lower for d in ["gartner", "mckinsey", "forrester"]):
            return "industry"

        return "web"

    def _has_citations(self, content: str) -> bool:
        """Check if content has citations or references."""
        citation_indicators = [
            r"\[\d+\]",  # [1], [2], etc.
            r"\(\d{4}\)",  # (2023), etc.
            "references", "bibliography", "citations",
            "doi:", "doi.org",
            "et al.", "ibid.",
        ]

        content_lower = content.lower()
        for indicator in citation_indicators:
            if re.search(indicator, content_lower):
                return True
        return False

    def _has_promotional_language(self, content: str) -> bool:
        """Check if content has promotional language."""
        content_lower = content.lower()
        matches = sum(1 for keyword in self.PROMOTIONAL_KEYWORDS if keyword in content_lower)
        return matches >= 2  # Need at least 2 promotional keywords

    def _has_academic_indicators(self, content: str) -> bool:
        """Check if content has academic indicators."""
        content_lower = content.lower()
        matches = sum(1 for keyword in self.ACADEMIC_KEYWORDS if keyword in content_lower)
        return matches >= 3  # Need at least 3 academic keywords

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse a date string into datetime."""
        date_formats = [
            "%Y-%m-%d", "%Y/%m/%d",
            "%B %d, %Y", "%b %d, %Y",
            "%d %B %Y", "%d %b %Y",
            "%Y",
        ]

        for fmt in date_formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue

        # Try to extract year
        year_match = re.search(r"20\d{2}", date_str)
        if year_match:
            try:
                return datetime(int(year_match.group()), 1, 1)
            except ValueError:
                pass

        return None

    def _is_outdated(self, date: datetime, topic: str) -> bool:
        """
        Check if content is outdated based on topic.

        Fast-moving topics (tech, AI, crypto) have shorter freshness windows.
        """
        now = datetime.now()
        age_years = (now - date).days / 365

        # Fast-moving topics - 2 year window
        fast_topics = ["ai", "artificial intelligence", "crypto", "blockchain",
                       "machine learning", "startup", "tech", "technology"]

        topic_lower = topic.lower()
        is_fast_topic = any(ft in topic_lower for ft in fast_topics)

        if is_fast_topic:
            return age_years > 2
        else:
            return age_years > 5

    def _generate_rationale(
        self,
        domain: str,
        initial_tier: int,
        final_tier: int,
        adjustments: List[Tuple[str, float]],
        source_type: str
    ) -> str:
        """Generate human-readable rationale for the assessment."""
        tier_info = self.tiers[final_tier]
        parts = []

        parts.append(f"Source type: {source_type}")
        parts.append(f"Domain '{domain}' initially rated Tier {initial_tier}")

        if adjustments:
            adjustment_strs = [f"{adj[0]} ({adj[1]:+.1f})" for adj in adjustments]
            parts.append(f"Adjustments: {', '.join(adjustment_strs)}")

        if initial_tier != final_tier:
            parts.append(f"Adjusted to Tier {final_tier}")

        parts.append(f"Tier {final_tier} ({tier_info['name']}): {tier_info['description']}")

        return ". ".join(parts)

    def get_tier_info(self, tier: int) -> TierInfo:
        """
        Get detailed information about a credibility tier.

        Args:
            tier: Tier number (1-4)

        Returns:
            TierInfo with full details
        """
        if tier not in self.tiers:
            raise ValueError(f"Invalid tier: {tier}. Must be 1-4.")

        config = self.tiers[tier]
        return TierInfo(
            tier=tier,
            name=config["name"],
            description=config["description"],
            indicators=config["indicators"],
            domains=config["domains"],
        )

    def get_tier_description(self, tier: int) -> str:
        """Get description for a credibility tier."""
        if tier not in self.tiers:
            return "Unknown tier"
        return self.tiers[tier]["description"]

    def get_tier_name(self, tier: int) -> str:
        """Get name for a credibility tier."""
        if tier not in self.tiers:
            return "Unknown"
        return self.tiers[tier]["name"]

    def format_tier_guidance(self) -> str:
        """
        Generate tier guidance text for prompts.

        Returns:
            Markdown-formatted tier descriptions
        """
        lines = ["## Source Credibility Tiers\n"]
        lines.append("Rate each source you use:\n")

        for tier, config in self.tiers.items():
            lines.append(f"**Tier {tier} ({config['name']})**:")
            for indicator in config["indicators"][:3]:  # First 3 indicators
                lines.append(f"  - {indicator}")
            lines.append("")

        return "\n".join(lines)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_source_assessor() -> SourceAssessor:
    """Get a new SourceAssessor instance."""
    return SourceAssessor()


def assess_url(url: str, content: str = "", topic: str = "") -> SourceAssessment:
    """Quick function to assess a single URL."""
    assessor = SourceAssessor()
    return assessor.assess_source(url, content, topic)


def get_tier_for_domain(domain: str) -> int:
    """Quick function to get tier for a domain."""
    assessor = SourceAssessor()
    return assessor._tier_from_domain(domain, f"https://{domain}")
