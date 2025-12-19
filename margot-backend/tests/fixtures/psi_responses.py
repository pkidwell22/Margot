"""
Mock PSI and GA4 API responses for testing.

These fixtures provide realistic sample data for unit testing
Scout service components without making actual API calls.
"""

# Good performance PSI response (scores 90+)
MOCK_PSI_RESPONSE_GOOD = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.92},
            "seo": {"score": 0.97},
            "accessibility": {"score": 0.89},
            "best-practices": {"score": 0.95}
        },
        "audits": {
            "uses-webp-images": {
                "id": "uses-webp-images",
                "score": 0.8,
                "title": "Serve images in next-gen formats",
                "displayValue": "Potential savings of 150 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 153600,
                    "items": [
                        {"url": "https://example.com/hero.jpg", "wastedBytes": 102400},
                        {"url": "https://example.com/product.png", "wastedBytes": 51200}
                    ]
                }
            },
            "first-contentful-paint": {
                "id": "first-contentful-paint",
                "score": 0.95,
                "title": "First Contentful Paint",
                "displayValue": "0.8 s",
                "numericValue": 800
            },
            "largest-contentful-paint": {
                "id": "largest-contentful-paint",
                "score": 0.90,
                "title": "Largest Contentful Paint",
                "displayValue": "1.2 s",
                "numericValue": 1200
            }
        }
    }
}

# Poor performance PSI response (scores below 50)
MOCK_PSI_RESPONSE_POOR = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.35},
            "seo": {"score": 0.82},
            "accessibility": {"score": 0.67},
            "best-practices": {"score": 0.78}
        },
        "audits": {
            "render-blocking-resources": {
                "id": "render-blocking-resources",
                "score": 0.0,
                "title": "Eliminate render-blocking resources",
                "displayValue": "Potential savings of 1,200 ms",
                "details": {
                    "type": "opportunity",
                    "overallSavingsMs": 1200,
                    "items": [
                        {"url": "https://example.com/styles.css", "wastedMs": 800},
                        {"url": "https://example.com/app.js", "wastedMs": 400}
                    ]
                }
            },
            "unused-css-rules": {
                "id": "unused-css-rules",
                "score": 0.3,
                "title": "Remove unused CSS",
                "displayValue": "Potential savings of 250 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 256000,
                    "items": [
                        {"url": "https://example.com/bootstrap.css", "wastedBytes": 200000},
                        {"url": "https://example.com/custom.css", "wastedBytes": 56000}
                    ]
                }
            },
            "unused-javascript": {
                "id": "unused-javascript",
                "score": 0.25,
                "title": "Remove unused JavaScript",
                "displayValue": "Potential savings of 180 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 184320,
                    "items": [
                        {"url": "https://example.com/vendor.js", "wastedBytes": 150000},
                        {"url": "https://example.com/analytics.js", "wastedBytes": 34320}
                    ]
                }
            },
            "offscreen-images": {
                "id": "offscreen-images",
                "score": 0.4,
                "title": "Defer offscreen images",
                "displayValue": "Potential savings of 300 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 307200,
                    "items": [
                        {"url": "https://example.com/footer-bg.jpg", "wastedBytes": 200000},
                        {"url": "https://example.com/related-1.jpg", "wastedBytes": 107200}
                    ]
                }
            },
            "color-contrast": {
                "id": "color-contrast",
                "score": 0.0,
                "title": "Background and foreground colors have insufficient contrast",
                "details": {
                    "type": "table",
                    "items": [
                        {"node": {"selector": ".footer-link"}},
                        {"node": {"selector": ".muted-text"}}
                    ]
                }
            },
            "first-contentful-paint": {
                "id": "first-contentful-paint",
                "score": 0.30,
                "title": "First Contentful Paint",
                "displayValue": "3.5 s",
                "numericValue": 3500
            },
            "largest-contentful-paint": {
                "id": "largest-contentful-paint",
                "score": 0.25,
                "title": "Largest Contentful Paint",
                "displayValue": "5.2 s",
                "numericValue": 5200
            }
        }
    }
}

# Average performance PSI response (scores 50-89)
MOCK_PSI_RESPONSE_AVERAGE = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.65},
            "seo": {"score": 0.90},
            "accessibility": {"score": 0.78},
            "best-practices": {"score": 0.85}
        },
        "audits": {
            "uses-responsive-images": {
                "id": "uses-responsive-images",
                "score": 0.5,
                "title": "Properly size images",
                "displayValue": "Potential savings of 100 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 102400,
                    "items": [
                        {"url": "https://example.com/banner.jpg", "wastedBytes": 70000},
                        {"url": "https://example.com/logo.png", "wastedBytes": 32400}
                    ]
                }
            },
            "unminified-javascript": {
                "id": "unminified-javascript",
                "score": 0.6,
                "title": "Minify JavaScript",
                "displayValue": "Potential savings of 45 KB",
                "details": {
                    "type": "opportunity",
                    "overallSavingsBytes": 46080,
                    "items": [
                        {"url": "https://example.com/main.js", "wastedBytes": 46080}
                    ]
                }
            },
            "first-contentful-paint": {
                "id": "first-contentful-paint",
                "score": 0.65,
                "title": "First Contentful Paint",
                "displayValue": "1.8 s",
                "numericValue": 1800
            },
            "largest-contentful-paint": {
                "id": "largest-contentful-paint",
                "score": 0.60,
                "title": "Largest Contentful Paint",
                "displayValue": "2.5 s",
                "numericValue": 2500
            }
        }
    }
}

# GA4 top pages response
MOCK_GA4_RESPONSE = {
    "dimensionHeaders": [{"name": "pagePath"}],
    "metricHeaders": [
        {"name": "sessions", "type": "TYPE_INTEGER"},
        {"name": "screenPageViews", "type": "TYPE_INTEGER"},
        {"name": "engagementRate", "type": "TYPE_FLOAT"}
    ],
    "rows": [
        {
            "dimensionValues": [{"value": "/"}],
            "metricValues": [{"value": "15000"}, {"value": "20000"}, {"value": "0.65"}]
        },
        {
            "dimensionValues": [{"value": "/products/gate-123"}],
            "metricValues": [{"value": "8500"}, {"value": "10000"}, {"value": "0.70"}]
        },
        {
            "dimensionValues": [{"value": "/collections/steel-gates"}],
            "metricValues": [{"value": "6200"}, {"value": "8000"}, {"value": "0.55"}]
        },
        {
            "dimensionValues": [{"value": "/about"}],
            "metricValues": [{"value": "4100"}, {"value": "5000"}, {"value": "0.45"}]
        },
        {
            "dimensionValues": [{"value": "/contact"}],
            "metricValues": [{"value": "3800"}, {"value": "4500"}, {"value": "0.50"}]
        }
    ],
    "rowCount": 5,
    "metadata": {
        "currencyCode": "USD",
        "timeZone": "America/Los_Angeles"
    }
}

# GA4 response with paths that should be excluded
MOCK_GA4_RESPONSE_WITH_EXCLUSIONS = {
    "dimensionHeaders": [{"name": "pagePath"}],
    "metricHeaders": [
        {"name": "sessions", "type": "TYPE_INTEGER"}
    ],
    "rows": [
        {"dimensionValues": [{"value": "/"}], "metricValues": [{"value": "15000"}]},
        {"dimensionValues": [{"value": "/products/gate-123"}], "metricValues": [{"value": "8500"}]},
        {"dimensionValues": [{"value": "/cart"}], "metricValues": [{"value": "3500"}]},  # Should be excluded
        {"dimensionValues": [{"value": "/checkout"}], "metricValues": [{"value": "2800"}]},  # Should be excluded
        {"dimensionValues": [{"value": "/checkout/shipping"}], "metricValues": [{"value": "2000"}]},  # Should be excluded
        {"dimensionValues": [{"value": "/account/login"}], "metricValues": [{"value": "1800"}]},  # Should be excluded
        {"dimensionValues": [{"value": "/collections/all"}], "metricValues": [{"value": "6200"}]},
        {"dimensionValues": [{"value": "/search"}], "metricValues": [{"value": "500"}]},  # Should be excluded
    ],
    "rowCount": 8
}


# Helper functions to build custom responses
def build_psi_response(
    performance_score: float = 0.5,
    seo_score: float = 0.8,
    accessibility_score: float = 0.7,
    best_practices_score: float = 0.8,
    audits: dict = None
) -> dict:
    """
    Build a custom PSI response for testing.

    Args:
        performance_score: 0-1 performance score
        seo_score: 0-1 SEO score
        accessibility_score: 0-1 accessibility score
        best_practices_score: 0-1 best practices score
        audits: Optional dict of audit results

    Returns:
        PSI-formatted response dict
    """
    return {
        "lighthouseResult": {
            "categories": {
                "performance": {"score": performance_score},
                "seo": {"score": seo_score},
                "accessibility": {"score": accessibility_score},
                "best-practices": {"score": best_practices_score}
            },
            "audits": audits or {}
        }
    }


def build_ga4_response(pages: list) -> dict:
    """
    Build a custom GA4 response for testing.

    Args:
        pages: List of tuples (path, sessions)

    Returns:
        GA4-formatted response dict
    """
    rows = [
        {
            "dimensionValues": [{"value": path}],
            "metricValues": [{"value": str(sessions)}]
        }
        for path, sessions in pages
    ]

    return {
        "dimensionHeaders": [{"name": "pagePath"}],
        "metricHeaders": [{"name": "sessions", "type": "TYPE_INTEGER"}],
        "rows": rows,
        "rowCount": len(rows)
    }
