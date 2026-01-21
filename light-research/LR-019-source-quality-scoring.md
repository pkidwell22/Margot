# LR-019: Source Quality Scoring and Filtering

## Overview

Implement domain authority scoring to prioritize high-quality sources during research. Currently, all sources from search results are treated equally, leading to Facebook posts and YouTube videos appearing alongside authoritative sources like government sites and Reuters.

## Problem Statement

From the sample output, sources include:
- ✅ High quality: pm.gc.ca, fmprc.gov.cn, bbc.com, reuters.com, theguardian.com
- ⚠️ Medium quality: theconversation.com, cbc.ca, apnews.com
- ❌ Low quality: facebook.com, youtube.com (for text research)
- ❌ Off-topic: Historical Trudeau sources (6, 17-21, 27-28) not about Carney visit

A quality scoring system would:
1. Prioritize authoritative sources for scraping
2. Weight facts from quality sources higher in synthesis
3. Filter or demote low-quality sources in final citations

## Implementation

### File: `margot-backend/app/services/light_research/source_quality.py` (NEW)

```python
"""Light Research V2 - Source Quality Scoring"""
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


@dataclass
class QualityConfig:
    """Configuration for source quality scoring."""
    min_score_for_scrape: float = 0.3  # Sources below this won't be scraped
    min_score_for_citation: float = 0.2  # Sources below this won't be cited
    boost_primary_sources: bool = True  # Give extra weight to .gov, .edu
    penalize_social_media: bool = True  # Reduce weight for FB, Twitter, etc.


# Domain quality tiers with confidence scores
DOMAIN_QUALITY_SCORES: Dict[str, float] = {
    # Tier 1: Primary sources, government, research institutions (0.9-1.0)
    ".gov": 0.95,
    ".gov.": 0.95,  # International gov domains
    ".edu": 0.90,
    ".ac.uk": 0.90,
    ".edu.au": 0.90,
    "arxiv.org": 1.0,
    "nature.com": 1.0,
    "science.org": 1.0,
    "sciencedirect.com": 0.95,
    "pubmed.ncbi.nlm.nih.gov": 1.0,
    "who.int": 0.95,
    "un.org": 0.95,
    "worldbank.org": 0.95,
    "imf.org": 0.95,
    
    # Tier 2: Major wire services and quality journalism (0.8-0.89)
    "reuters.com": 0.88,
    "apnews.com": 0.88,
    "bbc.com": 0.85,
    "bbc.co.uk": 0.85,
    "npr.org": 0.85,
    "pbs.org": 0.85,
    "theguardian.com": 0.82,
    "nytimes.com": 0.82,
    "washingtonpost.com": 0.82,
    "wsj.com": 0.82,
    "economist.com": 0.85,
    "ft.com": 0.85,
    "bloomberg.com": 0.82,
    
    # Tier 3: Quality regional/national news (0.7-0.79)
    "cbc.ca": 0.78,
    "abc.net.au": 0.78,
    "theglobeandmail.com": 0.75,
    "nationalpost.com": 0.72,
    "theatlantic.com": 0.75,
    "theconversation.com": 0.78,  # Academic contributors
    "politico.com": 0.72,
    "axios.com": 0.72,
    
    # Tier 4: Tech/Industry publications (0.6-0.69)
    "techcrunch.com": 0.65,
    "wired.com": 0.68,
    "arstechnica.com": 0.68,
    "theverge.com": 0.62,
    "cnet.com": 0.60,
    "zdnet.com": 0.60,
    "venturebeat.com": 0.58,
    
    # Tier 5: Wikipedia and reference (0.5-0.59)
    "wikipedia.org": 0.55,  # Good for context, not primary
    "britannica.com": 0.60,
    
    # Tier 6: Social media and user-generated (0.1-0.39)
    "facebook.com": 0.15,
    "twitter.com": 0.20,
    "x.com": 0.20,
    "reddit.com": 0.25,
    "quora.com": 0.20,
    "medium.com": 0.35,  # Quality varies widely
    "substack.com": 0.40,  # Quality varies
    
    # Tier 7: Video platforms (0.2-0.35 for text research)
    "youtube.com": 0.25,
    "vimeo.com": 0.30,
    "tiktok.com": 0.10,
    
    # Tier 8: Known low-quality or spam-prone (0.0-0.19)
    "buzzfeed.com": 0.30,
    "huffpost.com": 0.35,
    "dailymail.co.uk": 0.25,
    "nypost.com": 0.30,
}

# Patterns for additional scoring adjustments
QUALITY_PATTERNS = {
    # Boost patterns (add to score)
    "official": 0.1,  # e.g., "official" in domain
    "press": 0.05,  # Press releases
    "news": 0.02,
    
    # Penalty patterns (subtract from score)
    "blog": -0.1,
    "opinion": -0.15,
    "sponsored": -0.3,
    "affiliate": -0.2,
}


def get_domain_quality_score(url: str) -> float:
    """
    Calculate quality score for a URL based on domain.
    
    Args:
        url: Full URL to score
        
    Returns:
        Quality score between 0.0 and 1.0
    """
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower().replace("www.", "")
        path = parsed.path.lower()
        
        # Check for exact domain matches first
        for known_domain, score in DOMAIN_QUALITY_SCORES.items():
            if domain == known_domain or domain.endswith(f".{known_domain}"):
                return score
            # Check for TLD patterns like .gov, .edu
            if known_domain.startswith(".") and domain.endswith(known_domain):
                return score
        
        # Check for partial matches (subdomains)
        for known_domain, score in DOMAIN_QUALITY_SCORES.items():
            if known_domain in domain:
                return score
        
        # Apply pattern adjustments to base score
        base_score = 0.5  # Default for unknown domains
        
        for pattern, adjustment in QUALITY_PATTERNS.items():
            if pattern in domain or pattern in path:
                base_score += adjustment
        
        # Clamp to valid range
        return max(0.0, min(1.0, base_score))
        
    except Exception as e:
        logger.warning(f"Error scoring URL {url}: {e}")
        return 0.5


def sort_sources_by_quality(
    sources: List[Tuple[str, str, str]],  # (url, title, snippet)
    min_score: float = 0.0,
) -> List[Tuple[str, str, str, float]]:
    """
    Sort sources by quality score, optionally filtering low-quality sources.
    
    Args:
        sources: List of (url, title, snippet) tuples
        min_score: Minimum score to include (default 0.0 = include all)
        
    Returns:
        List of (url, title, snippet, score) tuples, sorted by score descending
    """
    scored = []
    for url, title, snippet in sources:
        score = get_domain_quality_score(url)
        if score >= min_score:
            scored.append((url, title, snippet, score))
    
    # Sort by score descending
    scored.sort(key=lambda x: x[3], reverse=True)
    
    return scored


def filter_duplicate_domains(
    sources: List[Tuple[str, str, str, float]],
    max_per_domain: int = 2,
) -> List[Tuple[str, str, str, float]]:
    """
    Limit sources from any single domain to prevent over-reliance.
    
    Args:
        sources: Scored source list (already sorted by quality)
        max_per_domain: Maximum sources from one domain
        
    Returns:
        Filtered source list
    """
    domain_counts: Dict[str, int] = {}
    filtered = []
    
    for url, title, snippet, score in sources:
        domain = urlparse(url).netloc.lower().replace("www.", "")
        
        if domain_counts.get(domain, 0) < max_per_domain:
            filtered.append((url, title, snippet, score))
            domain_counts[domain] = domain_counts.get(domain, 0) + 1
    
    return filtered


class SourceQualityScorer:
    """Main class for source quality scoring and filtering."""
    
    def __init__(self, config: Optional[QualityConfig] = None):
        self.config = config or QualityConfig()
    
    def score_url(self, url: str) -> float:
        """Get quality score for a single URL."""
        return get_domain_quality_score(url)
    
    def prioritize_sources(
        self,
        sources: List[Tuple[str, str, str]],
        max_sources: int = 10,
    ) -> List[Tuple[str, str, str, float]]:
        """
        Score, filter, and prioritize sources for scraping.
        
        Args:
            sources: Raw source list from search
            max_sources: Maximum sources to return
            
        Returns:
            Prioritized source list with quality scores
        """
        # Score and filter by minimum
        scored = sort_sources_by_quality(
            sources, 
            min_score=self.config.min_score_for_scrape
        )
        
        # Limit per domain
        filtered = filter_duplicate_domains(scored, max_per_domain=2)
        
        # Return top N
        return filtered[:max_sources]
    
    def filter_for_citation(
        self,
        sources: List[Tuple[str, str, str, float]],
    ) -> List[Tuple[str, str, str, float]]:
        """Filter sources that meet citation quality threshold."""
        return [
            s for s in sources 
            if s[3] >= self.config.min_score_for_citation
        ]
```

### File: `margot-backend/app/services/light_research/research_agents_v2.py`

Integrate quality scoring into SubtopicResearcher:

```python
from app.services.light_research.source_quality import SourceQualityScorer

class SubtopicResearcher:
    def __init__(self, llm_service, firecrawl_service, config: ResearchConfig):
        self.llm = llm_service
        self.firecrawl = firecrawl_service
        self.config = config
        self.quality_scorer = SourceQualityScorer()  # NEW

    async def research_subtopic(self, subtopic: Subtopic, ...) -> SubtopicFindings:
        sources, urls = [], []
        raw_results = []  # Collect all search results first
        
        for q in subtopic.search_queries[:2]:
            try:
                r = await self.firecrawl.search_web(
                    query=q, 
                    num_results=self.config.search_results_per_subtopic
                )
                if r.get("success"):
                    for item in r.get("results", []):
                        url = item.get("url", "")
                        if url:
                            raw_results.append((
                                url,
                                item.get("title", ""),
                                item.get("snippet", ""),
                            ))
            except:
                pass
        
        # NEW: Score and prioritize sources before scraping
        prioritized = self.quality_scorer.prioritize_sources(
            raw_results,
            max_sources=self.config.max_urls_to_scrape * 2  # Get extras for filtering
        )
        
        # Build Source objects with quality scores
        for url, title, snippet, score in prioritized:
            if url not in urls:
                urls.append(url)
                sources.append(Source(
                    url=url,
                    title=title,
                    snippet=snippet,
                    domain=urlparse(url).netloc.replace("www.", ""),
                    confidence_score=score,  # Use quality score as confidence
                ))
        
        # Scrape top N by quality (already sorted)
        scraped = []
        for i, url in enumerate(urls[:self.config.max_urls_to_scrape]):
            # ... existing scrape logic ...
```

### File: `margot-backend/app/services/light_research/synthesis_v2.py`

Weight facts by source quality in synthesis:

```python
class ReportSynthesizer:
    PROMPT = """Synthesize these findings into a report.
    
NOTE: Sources are ordered by quality/authority. 
Prioritize information from higher-quality sources (listed first).

Respond ONLY with JSON:
{{"executive_summary": "...", "key_findings": ["Finding [1]", ...], ...}}

QUERY: {query}
FINDINGS (ordered by source quality):
{findings}
SOURCES (with quality scores):
{sources}"""
```

## Quality Score Reference Card

| Domain Type | Score Range | Examples |
|-------------|-------------|----------|
| Government/Research | 0.90-1.00 | .gov, arxiv.org, nature.com |
| Major Wire Services | 0.85-0.88 | reuters.com, apnews.com, bbc.com |
| Quality Journalism | 0.75-0.85 | nytimes.com, theguardian.com |
| Regional News | 0.70-0.78 | cbc.ca, theglobeandmail.com |
| Tech Publications | 0.60-0.68 | techcrunch.com, wired.com |
| Reference | 0.55-0.60 | wikipedia.org |
| Social Media | 0.15-0.40 | facebook.com, twitter.com |
| Video Platforms | 0.10-0.30 | youtube.com, tiktok.com |

## Configuration Options

```python
# Strict mode - only high-quality sources
config = QualityConfig(
    min_score_for_scrape=0.6,
    min_score_for_citation=0.5,
)

# Permissive mode - include more sources
config = QualityConfig(
    min_score_for_scrape=0.2,
    min_score_for_citation=0.1,
)
```

## Testing

1. **Score Verification**
   ```python
   scorer = SourceQualityScorer()
   assert scorer.score_url("https://www.reuters.com/article/...") > 0.8
   assert scorer.score_url("https://www.facebook.com/post/...") < 0.3
   ```

2. **Prioritization Test**
   - Search for topic with mixed source quality
   - Verify high-quality sources scraped first
   - Verify low-quality sources filtered from citations

3. **Output Comparison**
   - Same query before/after quality scoring
   - Citations should have higher average quality

## Rollback

Remove quality scorer instantiation and use raw search results directly.

## Acceptance Criteria

- [ ] SourceQualityScorer class implemented
- [ ] Domain quality dictionary with 50+ domains
- [ ] Integration with SubtopicResearcher
- [ ] Sources sorted by quality before scraping
- [ ] Quality scores shown in synthesis prompt
- [ ] Unit tests for scoring functions

## Estimated Time

2-3 hours

## Priority

Medium-High - Directly improves output quality

## Dependencies

- Can be implemented independently
- Complements LR-016 (more sources = more important to prioritize)
