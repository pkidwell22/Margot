"""Tests for perspective discovery service"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.deep_research.perspective import (
    PerspectiveDiscoveryService,
    PERSPECTIVE_TEMPLATES
)
from app.models.research import PerspectiveType, SourceType


@pytest.fixture
def mock_llm_service():
    llm = MagicMock()
    llm.get_completion = AsyncMock(return_value={
        "content": '{"key_themes": ["AI agents", "automation"], "key_entities": ["OpenAI", "Anthropic"], "topic_type": "technical", "controversy_level": "medium", "recency": "emerging", "summary": "AI agents are autonomous systems."}'
    })
    return llm


@pytest.fixture
def mock_search_service():
    search = MagicMock()
    search.search_web = AsyncMock(return_value={
        "success": True,
        "results": [
            {"title": "AI Agents Overview", "url": "https://example.com/1", "snippet": "AI agents are..."},
            {"title": "Enterprise AI", "url": "https://example.com/2", "snippet": "Companies are using..."}
        ]
    })
    return search


class TestPerspectiveDiscovery:
    """Tests for PerspectiveDiscoveryService"""

    @pytest.mark.asyncio
    async def test_discover_perspectives(self, mock_llm_service, mock_search_service):
        """Test basic perspective discovery"""
        # Mock the perspective selection response
        mock_llm_service.get_completion = AsyncMock(side_effect=[
            # Landscape response
            {"content": '{"key_themes": ["AI"], "topic_type": "technical", "summary": "AI topic"}'},
            # Perspective selection response
            {"content": "INDUSTRY\nTECHNICAL\nFUTURE"},
            # Question generation responses (one per perspective)
            {"content": "What companies lead in AI?\nWhat are the challenges?"},
            {"content": "How is AI implemented?\nWhat architectures exist?"},
            {"content": "What trends are emerging?\nWhat predictions exist?"}
        ])

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        perspectives = await service.discover_perspectives(
            "What are the latest developments in AI agents?"
        )

        assert len(perspectives) == 3
        assert all(p.key_questions for p in perspectives)

    @pytest.mark.asyncio
    async def test_discover_perspectives_with_event_callback(self, mock_llm_service, mock_search_service):
        """Test that events are emitted during discovery"""
        mock_llm_service.get_completion = AsyncMock(side_effect=[
            {"content": '{"key_themes": ["AI"], "topic_type": "technical", "summary": "AI topic"}'},
            {"content": "INDUSTRY\nTECHNICAL"},
            {"content": "Question 1?\nQuestion 2?"},
            {"content": "Question 3?\nQuestion 4?"}
        ])

        events_received = []

        async def capture_event(event):
            events_received.append(event)

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=2
        )

        await service.discover_perspectives(
            "Test query about AI",
            emit_event=capture_event
        )

        assert len(events_received) == 2
        # event_type is already a string due to use_enum_values=True in model config
        assert all(e.event_type == "perspective_discovered" for e in events_received)

    @pytest.mark.asyncio
    async def test_fallback_on_llm_failure(self, mock_llm_service, mock_search_service):
        """Test graceful fallback when LLM fails"""
        mock_llm_service.get_completion = AsyncMock(side_effect=Exception("LLM Error"))

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        perspectives = await service.discover_perspectives(
            "What are AI agents?"
        )

        # Should return defaults
        assert len(perspectives) == 3
        # Should use template questions as fallback
        assert all(p.key_questions for p in perspectives)

    @pytest.mark.asyncio
    async def test_custom_perspectives_included(self, mock_llm_service, mock_search_service):
        """Test that custom perspectives are passed to LLM"""
        call_args = []

        async def capture_completion(*args, **kwargs):
            call_args.append(kwargs.get('messages', []))
            return {"content": "INDUSTRY\nACADEMIC\nFUTURE"}

        mock_llm_service.get_completion = capture_completion

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        await service.discover_perspectives(
            "Test query",
            custom_perspectives=["environmental impact", "cost analysis"]
        )

        # Check that custom perspectives were mentioned in the prompt
        all_prompts = " ".join(str(args) for args in call_args)
        assert "environmental impact" in all_prompts or "cost analysis" in all_prompts

    @pytest.mark.asyncio
    async def test_explore_landscape_search_failure(self, mock_llm_service, mock_search_service):
        """Test landscape exploration handles search failure"""
        mock_search_service.search_web = AsyncMock(return_value={
            "success": False,
            "results": []
        })
        mock_llm_service.get_completion = AsyncMock(return_value={
            "content": '{"key_themes": [], "topic_type": "general", "summary": "No results"}'
        })

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        # Should not raise, should handle gracefully
        landscape = await service._explore_landscape("Test query")
        assert isinstance(landscape, dict)

    def test_perspective_templates_complete(self):
        """Ensure all perspective types have templates"""
        for ptype in PerspectiveType:
            if ptype != PerspectiveType.CUSTOM:
                assert ptype in PERSPECTIVE_TEMPLATES
                template = PERSPECTIVE_TEMPLATES[ptype]
                assert "name" in template
                assert "description" in template
                assert "question_types" in template
                assert len(template["question_types"]) >= 3
                assert "suggested_sources" in template
                assert "search_modifiers" in template

    def test_perspective_templates_have_valid_source_types(self):
        """Ensure templates reference valid source types"""
        for ptype, template in PERSPECTIVE_TEMPLATES.items():
            for source in template["suggested_sources"]:
                assert isinstance(source, SourceType)

    @pytest.mark.asyncio
    async def test_priority_assignment(self, mock_llm_service, mock_search_service):
        """Test that priorities are assigned based on topic type"""
        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=4
        )

        # Technical topic should prioritize TECHNICAL
        technical_landscape = {"topic_type": "technical"}
        priority = service._get_priority(PerspectiveType.TECHNICAL, technical_landscape)
        assert priority == 1

        # Business topic should prioritize INDUSTRY
        business_landscape = {"topic_type": "business"}
        priority = service._get_priority(PerspectiveType.INDUSTRY, business_landscape)
        assert priority == 1

        # Unknown topic type should return default priority
        unknown_landscape = {"topic_type": "unknown"}
        priority = service._get_priority(PerspectiveType.ACADEMIC, unknown_landscape)
        assert priority == 3

    def test_format_search_results(self, mock_llm_service, mock_search_service):
        """Test search result formatting"""
        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        results = [
            {"title": "Test Title", "url": "https://example.com", "snippet": "Test snippet"},
            {"title": "Another Title", "url": "https://example2.com", "description": "Another description"}
        ]

        formatted = service._format_search_results(results)

        assert "Test Title" in formatted
        assert "https://example.com" in formatted
        assert "Test snippet" in formatted
        assert "Another Title" in formatted
        assert "Another description" in formatted

    @pytest.mark.asyncio
    async def test_minimum_perspectives_guaranteed(self, mock_llm_service, mock_search_service):
        """Test that at least 3 perspectives are returned even with poor LLM response"""
        mock_llm_service.get_completion = AsyncMock(side_effect=[
            {"content": '{"key_themes": [], "topic_type": "general", "summary": "Test"}'},
            {"content": "ACADEMIC"},  # Only one perspective selected
            {"content": "Question?"},
            {"content": "Question?"},
            {"content": "Question?"}
        ])

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=4
        )

        perspectives = await service.discover_perspectives("Test query")

        # Should have at least 3 perspectives due to defaults
        assert len(perspectives) >= 3

    @pytest.mark.asyncio
    async def test_json_extraction_with_code_blocks(self, mock_llm_service, mock_search_service):
        """Test JSON extraction handles markdown code blocks"""
        mock_llm_service.get_completion = AsyncMock(side_effect=[
            # Landscape with markdown code block
            {"content": '```json\n{"key_themes": ["test"], "topic_type": "technical", "summary": "Test"}\n```'},
            {"content": "INDUSTRY\nTECHNICAL\nFUTURE"},
            {"content": "Q1?"},
            {"content": "Q2?"},
            {"content": "Q3?"}
        ])

        service = PerspectiveDiscoveryService(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            max_perspectives=3
        )

        perspectives = await service.discover_perspectives("Test query")

        # Should successfully parse and return perspectives
        assert len(perspectives) == 3
