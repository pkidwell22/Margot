"""
Chart Rendering Service

Converts Vega-Lite JSON specifications to PNG images for email embedding.
"""

import json
import re
import base64
import logging
from typing import Optional, Tuple, List

import vl_convert as vlc

logger = logging.getLogger(__name__)


class ChartRenderingError(Exception):
    """Raised when chart rendering fails."""
    pass


class ChartRenderingService:
    """Renders Vega-Lite specifications to images."""

    # Regex pattern to detect Vega-Lite JSON blocks in markdown
    VEGALITE_PATTERN = re.compile(
        r'```(?:json|vega-lite)?\s*\n({[\s\S]*?"(?:\$schema|mark|data)"[\s\S]*?})\s*\n```',
        re.MULTILINE
    )

    # Margot green theme config for charts
    THEME_CONFIG = {
        "background": "#0a0a0a",
        "view": {"stroke": "transparent", "fill": "transparent"},
        "axis": {
            "labelColor": "#e5e5e5",
            "titleColor": "#ffffff",
            "gridColor": "rgba(255,255,255,0.08)",
            "domainColor": "rgba(255,255,255,0.2)",
            "tickColor": "rgba(255,255,255,0.2)",
        },
        "legend": {
            "labelColor": "#e5e5e5",
            "titleColor": "#ffffff",
        },
        "title": {"color": "#ffffff"},
        "mark": {"color": "#4ade80"},
        "bar": {"color": "#4ade80"},
        "line": {"color": "#4ade80", "strokeWidth": 2},
        "point": {"color": "#4ade80", "fill": "#4ade80"},
        "arc": {"stroke": "#0a0a0a", "strokeWidth": 1},
        "area": {"color": "#4ade80", "fillOpacity": 0.3},
        "range": {
            "category": ["#4ade80", "#22c55e", "#16a34a", "#15803d", "#166534", "#14532d"]
        },
    }

    def __init__(self, default_scale: float = 2.0):
        """Initialize chart rendering service.

        Args:
            default_scale: Default scale factor for PNG output (2.0 = 2x resolution)
        """
        self.default_scale = default_scale

    def _sanitize_spec(self, spec: dict) -> dict:
        """Sanitize a Vega-Lite spec to remove color overrides and apply our theme.

        Args:
            spec: Vega-Lite specification dict

        Returns:
            Sanitized spec with our theme applied
        """
        import copy
        sanitized = copy.deepcopy(spec)

        # Remove color from mark if it's an object with color
        if isinstance(sanitized.get("mark"), dict):
            sanitized["mark"].pop("color", None)
            sanitized["mark"].pop("fill", None)
            sanitized["mark"].pop("stroke", None)

        # Remove color encoding if present
        if "encoding" in sanitized:
            sanitized["encoding"].pop("color", None)
            sanitized["encoding"].pop("fill", None)
            sanitized["encoding"].pop("stroke", None)

        # Remove config colors that might override our theme
        if "config" in sanitized:
            for key in ["mark", "bar", "line", "point", "area", "arc", "range", "scale"]:
                sanitized["config"].pop(key, None)

        # Handle layer specs (array of marks)
        if "layer" in sanitized and isinstance(sanitized["layer"], list):
            for layer in sanitized["layer"]:
                if isinstance(layer.get("mark"), dict):
                    layer["mark"].pop("color", None)
                    layer["mark"].pop("fill", None)
                    layer["mark"].pop("stroke", None)
                if "encoding" in layer:
                    layer["encoding"].pop("color", None)
                    layer["encoding"].pop("fill", None)
                    layer["encoding"].pop("stroke", None)

        # Apply our theme config
        if "config" not in sanitized:
            sanitized["config"] = {}
        sanitized["config"].update(self.THEME_CONFIG)

        # Ensure schema is present
        if "$schema" not in sanitized:
            sanitized["$schema"] = "https://vega.github.io/schema/vega-lite/v5.json"

        return sanitized

    def is_vegalite_spec(self, json_str: str) -> bool:
        """Check if a JSON string is a valid Vega-Lite specification.

        Args:
            json_str: JSON string to check

        Returns:
            True if it's a valid Vega-Lite spec
        """
        try:
            spec = json.loads(json_str)
            # Vega-Lite specs must have either 'mark' or 'layer' or 'concat'
            has_mark = 'mark' in spec
            has_layer = 'layer' in spec
            has_concat = any(k in spec for k in ['hconcat', 'vconcat', 'concat'])
            has_data = 'data' in spec

            return (has_mark or has_layer or has_concat) and has_data
        except (json.JSONDecodeError, TypeError):
            return False

    def render_to_png(
        self,
        spec: dict,
        scale: Optional[float] = None
    ) -> bytes:
        """Render a Vega-Lite spec to PNG bytes.

        Args:
            spec: Vega-Lite specification dict
            scale: Scale factor (default: 2.0 for retina)

        Returns:
            PNG image bytes
        """
        scale = scale or self.default_scale

        # Sanitize spec to apply our green theme
        sanitized_spec = self._sanitize_spec(spec)

        try:
            png_bytes = vlc.vegalite_to_png(
                sanitized_spec,
                scale=scale
            )
            logger.info(f"[CHART] Rendered chart: {len(png_bytes)} bytes")
            return png_bytes
        except Exception as e:
            logger.error(f"[CHART] Failed to render chart: {e}")
            raise ChartRenderingError(f"Failed to render chart: {e}")

    def render_to_base64(
        self,
        spec: dict,
        scale: Optional[float] = None
    ) -> str:
        """Render a Vega-Lite spec to base64-encoded PNG.

        Args:
            spec: Vega-Lite specification dict
            scale: Scale factor

        Returns:
            Base64-encoded PNG string
        """
        png_bytes = self.render_to_png(spec, scale)
        return base64.b64encode(png_bytes).decode('utf-8')

    def extract_and_render_charts(
        self,
        content: str,
        scale: Optional[float] = None
    ) -> Tuple[str, List[dict]]:
        """Extract Vega-Lite specs from content and render them.

        Args:
            content: Text content potentially containing Vega-Lite specs
            scale: Scale factor for rendering

        Returns:
            Tuple of (processed_content, list of rendered charts)
            Each chart dict contains: {
                'original': str,  # Original JSON
                'png_base64': str,  # Rendered image
                'title': str,  # Chart title if present
            }
        """
        rendered_charts = []
        processed_content = content

        # Find all code blocks that might be Vega-Lite
        matches = list(self.VEGALITE_PATTERN.finditer(content))

        # Process in reverse to maintain string positions
        for match in reversed(matches):
            json_str = match.group(1)

            if not self.is_vegalite_spec(json_str):
                continue

            try:
                spec = json.loads(json_str)
                png_base64 = self.render_to_base64(spec, scale)

                chart_info = {
                    'original': json_str,
                    'png_base64': png_base64,
                    'title': spec.get('title', 'Chart'),
                }
                rendered_charts.append(chart_info)

                # Replace the code block with a placeholder
                placeholder = f"[CHART: {chart_info['title']}]"
                processed_content = (
                    processed_content[:match.start()] +
                    placeholder +
                    processed_content[match.end():]
                )

                logger.info(f"[CHART] Extracted and rendered: {chart_info['title']}")

            except Exception as e:
                logger.warning(f"[CHART] Failed to process chart: {e}")
                continue

        # Reverse the list so charts are in order of appearance
        rendered_charts.reverse()

        return processed_content, rendered_charts
