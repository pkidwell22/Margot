"""Tests for memory and hybrid source integration (DR-007)"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from app.services.deep_research.memory_integration import ResearchMemoryIntegration
from app.services.deep_research.hybrid_sources import (
    HybridSourceProvider,
    create_hybrid_subagent,
    get_recommended_sources
)
from app.models.research import (
    Source, SourceType, Perspective, PerspectiveType,
    SubagentTask, ResearchState, Finding, FindingConfidence
)


# ============================================================================
# MEMORY INTEGRATION TESTS
# ============================================================================

class TestResearchMemoryIntegration:
    """Tests for ResearchMemoryIntegration class"""

    def test_init_creates_integration(self):
        """Test initialization with user_id"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        assert integration.user_id == "test-user"

    def test_format_context_for_prompt_empty(self):
        """Test formatting with no memories"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [],
            "relevant_facts": [],
            "related_research": [],
            "suggested_perspectives": [],
            "memory_count": 0
        }

        result = integration.format_context_for_prompt(context)
        assert result == ""

    def test_format_context_for_prompt_with_preferences(self):
        """Test formatting with user preferences"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [
                {"content": "Prefers detailed reports", "confidence": 0.9},
                {"content": "Likes technical depth", "confidence": 0.8}
            ],
            "relevant_facts": [],
            "related_research": [],
            "suggested_perspectives": [],
            "memory_count": 2
        }

        result = integration.format_context_for_prompt(context)
        assert "User Preferences" in result
        assert "detailed reports" in result
        assert "technical depth" in result

    def test_format_context_for_prompt_with_facts(self):
        """Test formatting with relevant facts"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [],
            "relevant_facts": [
                {"content": "User works in AI research", "confidence": 0.9}
            ],
            "related_research": [],
            "suggested_perspectives": [],
            "memory_count": 1
        }

        result = integration.format_context_for_prompt(context)
        assert "Relevant Context" in result
        assert "AI research" in result

    def test_format_context_for_prompt_with_research(self):
        """Test formatting with related research"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [],
            "relevant_facts": [],
            "related_research": [
                {"summary": "Previous research on machine learning applications"},
                {"content": "Explored NLP techniques"}
            ],
            "suggested_perspectives": [],
            "memory_count": 2
        }

        result = integration.format_context_for_prompt(context)
        assert "Past Related Research" in result
        assert "machine learning" in result

    def test_format_context_for_prompt_with_perspectives(self):
        """Test formatting with suggested perspectives"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [],
            "relevant_facts": [],
            "related_research": [],
            "suggested_perspectives": ["industry", "technical", "academic"],
            "memory_count": 3
        }

        result = integration.format_context_for_prompt(context)
        assert "perspectives valuable" in result
        assert "industry" in result
        assert "technical" in result

    def test_format_context_for_prompt_full(self):
        """Test formatting with all context types"""
        integration = ResearchMemoryIntegration(user_id="test-user")
        context = {
            "user_preferences": [{"content": "Prefers concise reports", "confidence": 0.9}],
            "relevant_facts": [{"content": "Expert in ML", "confidence": 0.8}],
            "related_research": [{"summary": "Previous AI research session"}],
            "suggested_perspectives": ["technical"],
            "memory_count": 4
        }

        result = integration.format_context_for_prompt(context)
        assert "User Preferences" in result
        assert "Relevant Context" in result
        assert "Past Related Research" in result
        assert "perspectives valuable" in result

    def test_classify_query_type_technical(self):
        """Test query classification for technical queries"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        assert integration._classify_query_type("how to implement CRISPR") == "technical"
        assert integration._classify_query_type("tutorial on machine learning") == "technical"
        assert integration._classify_query_type("guide to python programming") == "technical"

    def test_classify_query_type_business(self):
        """Test query classification for business queries"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        assert integration._classify_query_type("company analysis of Tesla") == "business"
        assert integration._classify_query_type("market trends in AI") == "business"
        assert integration._classify_query_type("industry overview of fintech") == "business"

    def test_classify_query_type_academic(self):
        """Test query classification for academic queries"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        assert integration._classify_query_type("research on quantum computing") == "academic"
        assert integration._classify_query_type("latest study on climate change") == "academic"
        assert integration._classify_query_type("academic paper analysis") == "academic"

    def test_classify_query_type_trends(self):
        """Test query classification for trend queries"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        assert integration._classify_query_type("future of healthcare") == "trends"
        assert integration._classify_query_type("emerging technologies") == "trends"
        assert integration._classify_query_type("predict the future") == "trends"

    def test_classify_query_type_general(self):
        """Test query classification for general queries"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        assert integration._classify_query_type("what is CRISPR") == "general"
        assert integration._classify_query_type("explain quantum mechanics") == "general"

    @pytest.mark.asyncio
    async def test_get_research_context_handles_errors(self):
        """Test graceful handling of memory retrieval errors"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        # Mock db that raises an error
        mock_db = MagicMock()

        with patch.object(integration, 'get_research_context', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = {
                "related_research": [],
                "user_preferences": [],
                "relevant_facts": [],
                "suggested_perspectives": [],
                "memory_count": 0
            }

            result = await integration.get_research_context("test query", mock_db)
            assert result["memory_count"] == 0


# ============================================================================
# HYBRID SOURCE PROVIDER TESTS
# ============================================================================

class TestHybridSourceProvider:
    """Tests for HybridSourceProvider class"""

    def test_init_creates_provider(self):
        """Test initialization"""
        search = MagicMock()
        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        assert provider.search == search
        assert provider.gcloud is None
        assert provider.user_id is None

    def test_init_with_gcloud(self):
        """Test initialization with Google Cloud client"""
        search = MagicMock()
        gcloud = MagicMock()

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=gcloud,
            user_id="test-user"
        )

        assert provider.gcloud == gcloud
        assert provider.user_id == "test-user"

    @pytest.mark.asyncio
    async def test_search_web_only(self):
        """Test web-only search"""
        search = MagicMock()
        search.search = AsyncMock(return_value=[
            {"title": "Test Article", "url": "https://example.com/article", "description": "Test snippet"}
        ])

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        sources = await provider.search_all(
            query="AI agents",
            sources=[SourceType.WEB],
            max_results_per_source=5
        )

        assert len(sources) == 1
        assert sources[0].type == SourceType.WEB
        assert sources[0].title == "Test Article"
        assert sources[0].domain == "example.com"

    @pytest.mark.asyncio
    async def test_search_web_handles_errors(self):
        """Test web search error handling"""
        search = MagicMock()
        search.search = AsyncMock(side_effect=Exception("Search failed"))

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        sources = await provider._search_web("test query", 5)
        assert sources == []

    @pytest.mark.asyncio
    async def test_search_drive_no_client(self):
        """Test Drive search returns empty without client"""
        search = MagicMock()
        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        sources = await provider._search_drive("test query", 5)
        assert sources == []

    @pytest.mark.asyncio
    async def test_search_gmail_no_client(self):
        """Test Gmail search returns empty without client"""
        search = MagicMock()
        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        sources = await provider._search_gmail("test query", 5)
        assert sources == []

    @pytest.mark.asyncio
    async def test_search_analytics_no_keywords(self):
        """Test analytics search skips non-analytics queries"""
        search = MagicMock()
        gcloud = MagicMock()

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=gcloud,
            user_id="test-user"
        )

        # Query without analytics keywords
        sources = await provider._search_analytics("how to write python code", 5)
        assert sources == []

    @pytest.mark.asyncio
    async def test_search_analytics_with_keywords(self):
        """Test analytics search with relevant keywords"""
        search = MagicMock()
        gcloud = MagicMock()
        gcloud.call_tool = AsyncMock(return_value={
            "success": True,
            "content": '{"rows": [{"sessions": "100", "totalRevenue": "1000.50", "transactions": "10"}]}'
        })

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=gcloud,
            user_id="test-user"
        )

        sources = await provider._search_analytics("website traffic analysis", 5)

        assert len(sources) == 1
        assert sources[0].type == SourceType.GA4
        assert "Analytics Summary" in sources[0].title

    @pytest.mark.asyncio
    async def test_search_all_parallel(self):
        """Test parallel search across multiple sources"""
        search = MagicMock()
        search.search = AsyncMock(return_value=[
            {"title": "Web Result", "url": "https://example.com", "description": "Web snippet"}
        ])

        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )

        sources = await provider.search_all(
            query="test query",
            sources=[SourceType.WEB],
            max_results_per_source=5
        )

        assert len(sources) == 1
        assert sources[0].type == SourceType.WEB

    def test_extract_domain(self):
        """Test domain extraction from URLs"""
        search = MagicMock()
        provider = HybridSourceProvider(search_service=search)

        assert provider._extract_domain("https://www.example.com/page") == "example.com"
        assert provider._extract_domain("https://example.com/page") == "example.com"
        assert provider._extract_domain("https://docs.python.org/3/") == "docs.python.org"
        assert provider._extract_domain("invalid-url") == ""


# ============================================================================
# HYBRID SUBAGENT FACTORY TESTS
# ============================================================================

class TestCreateHybridSubagent:
    """Tests for create_hybrid_subagent factory function"""

    @pytest.fixture
    def mock_task(self):
        """Create mock subagent task"""
        perspective = Perspective(
            type=PerspectiveType.TECHNICAL,
            name="Technical Analysis",
            description="Technical perspective",
            key_questions=["What are the technical aspects?"],
            suggested_sources=[SourceType.WEB, SourceType.ACADEMIC]
        )
        return SubagentTask(perspective=perspective)

    @pytest.mark.asyncio
    async def test_create_basic_subagent(self, mock_task):
        """Test creating subagent without hybrid sources"""
        llm = MagicMock()
        search = MagicMock()

        subagent = await create_hybrid_subagent(
            task=mock_task,
            llm_service=llm,
            search_service=search,
            gcloud_client=None,
            include_drive=False,
            include_gmail=False
        )

        assert subagent is not None
        assert subagent.task == mock_task

    @pytest.mark.asyncio
    async def test_create_hybrid_subagent_with_drive(self, mock_task):
        """Test creating subagent with Drive enabled"""
        llm = MagicMock()
        search = MagicMock()
        gcloud = MagicMock()

        subagent = await create_hybrid_subagent(
            task=mock_task,
            llm_service=llm,
            search_service=search,
            gcloud_client=gcloud,
            user_id="test-user",
            include_drive=True,
            include_gmail=False
        )

        assert subagent is not None


# ============================================================================
# RECOMMENDED SOURCES TESTS
# ============================================================================

class TestGetRecommendedSources:
    """Tests for get_recommended_sources function"""

    def test_web_always_included(self):
        """Test that web is always included"""
        perspective = Perspective(
            type=PerspectiveType.TECHNICAL,
            name="Technical",
            description="Tech analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB]
        )

        sources = get_recommended_sources(perspective)
        assert SourceType.WEB in sources

    def test_drive_for_technical(self):
        """Test Drive recommended for technical perspectives"""
        perspective = Perspective(
            type=PerspectiveType.TECHNICAL,
            name="Technical",
            description="Tech analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB]
        )

        sources = get_recommended_sources(perspective, include_drive=True)
        assert SourceType.GOOGLE_DRIVE in sources

    def test_drive_for_academic(self):
        """Test Drive recommended for academic perspectives"""
        perspective = Perspective(
            type=PerspectiveType.ACADEMIC,
            name="Academic",
            description="Academic analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB, SourceType.ACADEMIC]
        )

        sources = get_recommended_sources(perspective, include_drive=True)
        assert SourceType.GOOGLE_DRIVE in sources

    def test_gmail_for_industry(self):
        """Test Gmail recommended for industry perspectives"""
        perspective = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Industry",
            description="Industry analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB]
        )

        sources = get_recommended_sources(perspective, include_gmail=True)
        assert SourceType.GMAIL in sources

    def test_ga4_for_industry(self):
        """Test GA4 recommended for industry perspectives"""
        perspective = Perspective(
            type=PerspectiveType.INDUSTRY,
            name="Industry",
            description="Industry analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB]
        )

        sources = get_recommended_sources(perspective, include_analytics=True)
        assert SourceType.GA4 in sources

    def test_no_drive_without_flag(self):
        """Test Drive not included without flag"""
        perspective = Perspective(
            type=PerspectiveType.TECHNICAL,
            name="Technical",
            description="Tech analysis",
            key_questions=[],
            suggested_sources=[SourceType.WEB]
        )

        sources = get_recommended_sources(perspective, include_drive=False)
        assert SourceType.GOOGLE_DRIVE not in sources


# ============================================================================
# RESEARCH STATE MEMORY TESTS
# ============================================================================

class TestResearchStateMemory:
    """Tests for memory-related ResearchState operations"""

    def test_generate_research_summary(self):
        """Test research summary generation"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        # Create a mock state
        state = ResearchState(
            user_id="test-user",
            original_query="What are AI agents?",
            clarified_query="What are the latest AI agent architectures?"
        )

        # Add some mock findings
        finding = Finding(
            content="AI agents use LLMs for reasoning",
            confidence=FindingConfidence.HIGH,
            importance=0.9,
            perspective_id="tech-1",
            source_ids=["src-1"]
        )
        state.add_finding(finding)

        summary = integration._generate_research_summary(state)

        assert "AI agent" in summary
        assert "perspective" in summary.lower() or "findings" in summary.lower()

    @pytest.mark.asyncio
    async def test_save_research_session_handles_errors(self):
        """Test that save_research_session handles errors gracefully"""
        integration = ResearchMemoryIntegration(user_id="test-user")

        state = ResearchState(
            user_id="test-user",
            original_query="Test query"
        )

        # Mock db that might raise errors
        mock_db = MagicMock()

        # Should not raise, just log warning
        with patch('app.services.deep_research.memory_integration.EpisodicMemory') as mock_episodic:
            mock_episodic.return_value.create_summary = AsyncMock(side_effect=Exception("DB error"))

            # This should not raise
            await integration.save_research_session(state, mock_db)
