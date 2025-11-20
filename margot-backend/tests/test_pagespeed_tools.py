"""Tests for PageSpeed Insights API tools."""

import pytest
from unittest.mock import Mock, patch
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

from app.mcp.tools.pagespeed_tools import PageSpeedTools, get_pagespeed_tools


@pytest.fixture
def mock_credentials():
    """Create mock credentials."""
    return Mock(spec=Credentials)


@pytest.fixture
def pagespeed_tools(mock_credentials):
    """Create PageSpeedTools instance with mock credentials."""
    with patch('app.mcp.tools.pagespeed_tools.build') as mock_build:
        mock_service = Mock()
        mock_build.return_value = mock_service
        tools = PageSpeedTools(mock_credentials)
        tools.service = mock_service
        return tools


@pytest.fixture
def mock_pagespeed_response():
    """Create mock PageSpeed API response."""
    return {
        "id": "https://example.com/",
        "analysisUTCTimestamp": "2025-01-20T12:00:00Z",
        "lighthouseResult": {
            "lighthouseVersion": "10.0.0",
            "categories": {
                "performance": {
                    "score": 0.85,
                    "auditRefs": [
                        {"id": "first-contentful-paint"},
                        {"id": "largest-contentful-paint"}
                    ]
                },
                "accessibility": {
                    "score": 0.92,
                    "auditRefs": []
                }
            },
            "audits": {
                "first-contentful-paint": {
                    "score": 0.9,
                    "numericValue": 1800,
                    "displayValue": "1.8 s"
                },
                "largest-contentful-paint": {
                    "score": 0.75,
                    "numericValue": 2500,
                    "displayValue": "2.5 s"
                },
                "cumulative-layout-shift": {
                    "score": 0.85,
                    "numericValue": 0.1,
                    "displayValue": "0.1"
                }
            }
        },
        "loadingExperience": {
            "metrics": {
                "FIRST_CONTENTFUL_PAINT_MS": {
                    "category": "FAST",
                    "percentile": 1200,
                    "distributions": []
                }
            }
        }
    }


class TestPageSpeedTools:
    """Test PageSpeedTools class."""

    def test_init(self, mock_credentials):
        """Test PageSpeedTools initialization."""
        with patch('app.mcp.tools.pagespeed_tools.build') as mock_build:
            tools = PageSpeedTools(mock_credentials)
            mock_build.assert_called_once_with('pagespeedonline', 'v5', credentials=mock_credentials)

    def test_run_analysis_success(self, pagespeed_tools, mock_pagespeed_response):
        """Test successful PageSpeed analysis."""
        # Setup mock
        mock_request = Mock()
        mock_request.execute.return_value = mock_pagespeed_response
        mock_pagespeedapi = Mock()
        mock_pagespeedapi.runpagespeed.return_value = mock_request
        pagespeed_tools.service.pagespeedapi.return_value = mock_pagespeedapi

        # Execute
        result = pagespeed_tools.run_analysis(
            url="https://example.com",
            strategy="mobile",
            categories=["PERFORMANCE", "ACCESSIBILITY"]
        )

        # Verify
        assert result["url"] == "https://example.com/"
        assert result["strategy"] == "mobile"
        assert "PERFORMANCE" in result["categories"]
        assert result["categories"]["PERFORMANCE"] == 85
        assert "metrics" in result
        assert "first_contentful_paint" in result["metrics"]

        # Verify API call
        mock_pagespeedapi.runpagespeed.assert_called_once_with(
            url="https://example.com",
            strategy="MOBILE",
            category=["PERFORMANCE", "ACCESSIBILITY"],
            locale="en"
        )

    def test_run_analysis_invalid_url(self, pagespeed_tools):
        """Test analysis with invalid URL format."""
        with pytest.raises(ValueError, match="Invalid URL format"):
            pagespeed_tools.run_analysis(url="example.com", strategy="mobile")

    def test_run_analysis_invalid_strategy(self, pagespeed_tools):
        """Test analysis with invalid strategy."""
        with pytest.raises(ValueError, match="Invalid strategy"):
            pagespeed_tools.run_analysis(url="https://example.com", strategy="tablet")

    def test_run_analysis_invalid_category(self, pagespeed_tools):
        """Test analysis with invalid category."""
        with pytest.raises(ValueError, match="Invalid category"):
            pagespeed_tools.run_analysis(
                url="https://example.com",
                strategy="mobile",
                categories=["INVALID"]
            )

    def test_run_analysis_rate_limit(self, pagespeed_tools):
        """Test handling of rate limit error."""
        # Setup mock to raise 429 error
        mock_request = Mock()
        mock_response = Mock()
        mock_response.status = 429
        http_error = HttpError(mock_response, b"Rate limit exceeded")
        mock_request.execute.side_effect = http_error
        mock_pagespeedapi = Mock()
        mock_pagespeedapi.runpagespeed.return_value = mock_request
        pagespeed_tools.service.pagespeedapi.return_value = mock_pagespeedapi

        # Execute and verify
        with pytest.raises(HttpError, match="Rate limit exceeded"):
            pagespeed_tools.run_analysis(url="https://example.com")

    def test_run_analysis_default_category(self, pagespeed_tools, mock_pagespeed_response):
        """Test analysis with default category (PERFORMANCE only)."""
        mock_request = Mock()
        mock_request.execute.return_value = mock_pagespeed_response
        mock_pagespeedapi = Mock()
        mock_pagespeedapi.runpagespeed.return_value = mock_request
        pagespeed_tools.service.pagespeedapi.return_value = mock_pagespeedapi

        result = pagespeed_tools.run_analysis(url="https://example.com")

        # Verify default category
        mock_pagespeedapi.runpagespeed.assert_called_once()
        call_args = mock_pagespeedapi.runpagespeed.call_args
        assert call_args[1]["category"] == ["PERFORMANCE"]

    def test_compare_mobile_desktop(self, pagespeed_tools, mock_pagespeed_response):
        """Test mobile vs desktop comparison."""
        # Setup mocks for both calls
        mock_request = Mock()
        mock_request.execute.return_value = mock_pagespeed_response
        mock_pagespeedapi = Mock()
        mock_pagespeedapi.runpagespeed.return_value = mock_request
        pagespeed_tools.service.pagespeedapi.return_value = mock_pagespeedapi

        # Execute
        result = pagespeed_tools.compare_mobile_desktop(
            url="https://example.com",
            categories=["PERFORMANCE"]
        )

        # Verify structure
        assert "url" in result
        assert "mobile" in result
        assert "desktop" in result
        assert "comparison" in result

        # Verify comparison data
        comparison = result["comparison"]
        assert "categories" in comparison
        assert "metrics" in comparison

        # Verify both strategies called
        assert mock_pagespeedapi.runpagespeed.call_count == 2

    def test_extract_metrics(self, pagespeed_tools):
        """Test metrics extraction from audits."""
        audits = {
            "first-contentful-paint": {
                "score": 0.9,
                "numericValue": 1800,
                "displayValue": "1.8 s"
            },
            "cumulative-layout-shift": {
                "score": 0.85,
                "numericValue": 0.1,
                "displayValue": "0.1"
            }
        }

        metrics = pagespeed_tools._extract_metrics(audits)

        # Verify FCP (time metric - ms to seconds)
        assert "first_contentful_paint" in metrics
        assert metrics["first_contentful_paint"]["value"] == 1.8
        assert metrics["first_contentful_paint"]["score"] == 90

        # Verify CLS (unitless)
        assert "cumulative_layout_shift" in metrics
        assert metrics["cumulative_layout_shift"]["value"] == 0.1

    def test_extract_crux_metrics(self, pagespeed_tools):
        """Test CrUX metrics extraction."""
        loading_experience = {
            "metrics": {
                "FIRST_CONTENTFUL_PAINT_MS": {
                    "category": "FAST",
                    "percentile": 1200,
                    "distributions": []
                },
                "LARGEST_CONTENTFUL_PAINT_MS": {
                    "category": "AVERAGE",
                    "percentile": 2800,
                    "distributions": []
                }
            }
        }

        crux = pagespeed_tools._extract_crux_metrics(loading_experience)

        assert crux is not None
        assert "first_contentful_paint" in crux
        assert crux["first_contentful_paint"]["category"] == "FAST"
        assert crux["first_contentful_paint"]["percentile"] == 1200

    def test_extract_crux_metrics_empty(self, pagespeed_tools):
        """Test CrUX metrics extraction with empty data."""
        result = pagespeed_tools._extract_crux_metrics({})
        assert result is None

    def test_extract_opportunities(self, pagespeed_tools):
        """Test extraction of optimization opportunities."""
        lighthouse = {
            "categories": {
                "performance": {
                    "auditRefs": [
                        {"id": "unused-css-rules"},
                        {"id": "modern-image-formats"}
                    ]
                }
            },
            "audits": {
                "unused-css-rules": {
                    "score": 0.45,
                    "title": "Reduce unused CSS",
                    "description": "Remove unused CSS to reduce network payload",
                    "displayValue": "Potential savings of 180 KB",
                    "details": {"items": [{}, {}]}
                },
                "modern-image-formats": {
                    "score": 0.6,
                    "title": "Use modern image formats",
                    "description": "WebP and AVIF provide better compression",
                    "displayValue": "Potential savings of 50 KB",
                    "details": {"items": [{}]}
                }
            }
        }

        opportunities = pagespeed_tools._extract_opportunities(lighthouse)

        assert len(opportunities) > 0
        # Should be sorted by score (worst first)
        assert opportunities[0]["score"] == 45
        assert opportunities[0]["title"] == "Reduce unused CSS"

    def test_extract_diagnostics(self, pagespeed_tools):
        """Test extraction of diagnostic insights."""
        lighthouse = {
            "categories": {
                "performance": {
                    "auditRefs": [
                        {"id": "uses-http2"},
                        {"id": "charset"}
                    ]
                }
            },
            "audits": {
                "uses-http2": {
                    "score": 0,
                    "title": "Use HTTP/2",
                    "description": "HTTP/2 offers many benefits over HTTP/1.1"
                },
                "charset": {
                    "score": 1,
                    "title": "Charset declared",
                    "description": "A character encoding is declared"
                }
            }
        }

        diagnostics = pagespeed_tools._extract_diagnostics(lighthouse)

        # Should only include failed audits (score = 0)
        assert len(diagnostics) == 1
        assert diagnostics[0]["title"] == "Use HTTP/2"


class TestGetPageSpeedTools:
    """Test get_pagespeed_tools helper function."""

    @patch('app.mcp.google_cloud_mcp_server.load_credentials')
    @patch('app.mcp.tools.pagespeed_tools.build')
    def test_get_pagespeed_tools(self, mock_build, mock_load_credentials):
        """Test get_pagespeed_tools helper."""
        mock_credentials = Mock(spec=Credentials)
        mock_load_credentials.return_value = mock_credentials

        tools = get_pagespeed_tools(user_id="test-user", connection_id="conn-123")

        # Verify credentials loaded
        mock_load_credentials.assert_called_once_with(
            user_id="test-user",
            connection_id="conn-123"
        )

        # Verify service built
        mock_build.assert_called_once_with(
            'pagespeedonline', 'v5', credentials=mock_credentials
        )

        # Verify instance returned
        assert isinstance(tools, PageSpeedTools)
