import React, { useEffect, useState, memo, useRef } from 'react';
import embed, { VisualizationSpec } from 'vega-embed';
import * as vega from 'vega';
import { logger } from '../utils/logger';

// Suppress vega warnings globally
vega.logger(vega.None);

interface VegaChartProps {
  spec: string;
}

// Cache for rendered SVG strings
const svgCache = new Map<string, string>();
const errorCache = new Map<string, string>();

/**
 * Check if a string is valid, complete JSON.
 * Returns true only if the JSON parses successfully.
 */
function isValidJson(str: string): boolean {
  if (!str || str.trim().length === 0) return false;
  try {
    JSON.parse(str);
    return true;
  } catch {
    return false;
  }
}

/**
 * Sanitize a Vega-Lite spec to remove color overrides and ensure our theme applies.
 * This removes any inline color definitions that would override our green theme.
 */
function sanitizeSpec(spec: VisualizationSpec): VisualizationSpec {
  const sanitized = JSON.parse(JSON.stringify(spec)); // Deep clone

  const normalizeAxes = (encoding?: Record<string, unknown>) => {
    if (!encoding) return;

    (['x', 'y'] as const).forEach((channelName) => {
      const channel = encoding[channelName] as Record<string, unknown> | undefined;
      if (!channel || typeof channel !== 'object') return;

      const existingAxis =
        channel.axis && typeof channel.axis === 'object'
          ? (channel.axis as Record<string, unknown>)
          : {};

      channel.axis = {
        ...existingAxis,
        grid: false,
        domain: false,
        ticks: false,
        title: channelName === 'x' ? null : existingAxis.title,
        labelAngle: channelName === 'x' ? 0 : existingAxis.labelAngle,
      };
    });
  };

  if (!sanitized.width) {
    sanitized.width = 'container';
  }

  if (!sanitized.height) {
    sanitized.height = 280;
  }

  sanitized.padding = {
    top: 12,
    right: 12,
    bottom: 36,
    left: 52,
  };

  sanitized.autosize = {
    type: 'fit-x',
    contains: 'padding',
  };

  // Remove color from mark if it's an object with color
  if (sanitized.mark && typeof sanitized.mark === 'object') {
    delete sanitized.mark.color;
    delete sanitized.mark.fill;
    delete sanitized.mark.stroke;
  }

  // Remove color encoding if present
  if (sanitized.encoding) {
    delete sanitized.encoding.color;
    delete sanitized.encoding.fill;
    delete sanitized.encoding.stroke;
    normalizeAxes(sanitized.encoding as Record<string, unknown>);
  }

  // Remove config colors that might override our theme
  if (sanitized.config) {
    delete sanitized.config.mark;
    delete sanitized.config.bar;
    delete sanitized.config.line;
    delete sanitized.config.point;
    delete sanitized.config.area;
    delete sanitized.config.arc;
    delete sanitized.config.range;
    delete sanitized.config.scale;
    delete sanitized.config.axis;
    delete sanitized.config.axisX;
    delete sanitized.config.axisY;
    delete sanitized.config.legend;
    delete sanitized.config.title;
    delete sanitized.config.view;
  }

  // Handle layer specs (array of marks)
  if (sanitized.layer && Array.isArray(sanitized.layer)) {
    sanitized.layer = sanitized.layer.map((layer: Record<string, unknown>) => {
      if (layer.mark && typeof layer.mark === 'object') {
        const mark = layer.mark as Record<string, unknown>;
        delete mark.color;
        delete mark.fill;
        delete mark.stroke;
      }
      if (layer.encoding) {
        const encoding = layer.encoding as Record<string, unknown>;
        delete encoding.color;
        delete encoding.fill;
        delete encoding.stroke;
        normalizeAxes(encoding);
      }
      return layer;
    });
  }

  return sanitized;
}

const VegaChartComponent: React.FC<VegaChartProps> = ({ spec }) => {
  const [svgContent, setSvgContent] = useState<string | null>(svgCache.get(spec) || null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(!svgCache.has(spec));
  const isMountedRef = useRef(true);
  const currentSpecRef = useRef(spec);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    currentSpecRef.current = spec;

    // Already have cached SVG for this exact spec
    if (svgCache.has(spec)) {
      setSvgContent(svgCache.get(spec)!);
      setIsLoading(false);
      setError(null);
      return;
    }

    // Check for cached error (only for specs that genuinely failed rendering)
    if (errorCache.has(spec)) {
      setError(errorCache.get(spec)!);
      setIsLoading(false);
      return;
    }

    // If JSON isn't valid yet, just show loading and wait
    // This is the key insight: don't try to render incomplete JSON
    if (!isValidJson(spec)) {
      setIsLoading(true);
      setError(null);
      return;
    }

    // JSON is valid - now we can attempt to render
    setIsLoading(true);
    setError(null);

    const renderChart = async () => {
      let parsedSpec: VisualizationSpec;
      try {
        parsedSpec = JSON.parse(spec);
      } catch (parseErr) {
        // This shouldn't happen since we validated above, but handle it
        const errorMessage = `Invalid JSON: ${parseErr instanceof Error ? parseErr.message : 'Parse error'}`;
        errorCache.set(spec, errorMessage);
        if (isMountedRef.current && spec === currentSpecRef.current) {
          setError(errorMessage);
          setIsLoading(false);
        }
        return;
      }

      // Sanitize the spec to remove any color overrides from the LLM
      parsedSpec = sanitizeSpec(parsedSpec);

      // Add $schema if not present
      if (!parsedSpec.$schema) {
        parsedSpec.$schema = 'https://vega.github.io/schema/vega-lite/v5.json';
      }

      try {
        // Create a detached container element (not in React's DOM)
        const tempContainer = document.createElement('div');
        tempContainer.style.position = 'absolute';
        tempContainer.style.left = '-9999px';
        tempContainer.style.top = '-9999px';
        document.body.appendChild(tempContainer);

        try {
          // Render to the detached container
          const result = await embed(tempContainer, parsedSpec, {
            theme: 'dark',
            renderer: 'svg',
            actions: false,
            logLevel: 4, // Error only (suppress warnings)
            config: {
              background: 'transparent',
              view: {
                stroke: 'transparent',
                fill: 'transparent',
              },
              axis: {
                labelColor: 'rgba(255,255,255,0.58)',
                labelFontSize: 11,
                labelFontWeight: 500,
                labelPadding: 10,
                labelLimit: 120,
                titleColor: 'rgba(255,255,255,0.78)',
                titleFontSize: 12,
                titleFontWeight: 600,
                titlePadding: 12,
                grid: false,
                gridColor: 'transparent',
                gridWidth: 1,
                domainColor: 'transparent',
                tickColor: 'transparent',
              },
              axisX: {
                domain: false,
                grid: false,
                labelAngle: 0,
                ticks: false,
                title: null,
              },
              axisY: {
                domain: false,
                grid: false,
                tickCount: 4,
                ticks: false,
              },
              legend: {
                labelColor: 'rgba(255,255,255,0.6)',
                labelFontSize: 11,
                titleColor: 'rgba(255,255,255,0.72)',
                titleFontSize: 11,
                symbolType: 'circle',
              },
              title: {
                anchor: 'start',
                color: 'rgba(255,255,255,0.92)',
                fontSize: 15,
                fontWeight: 600,
                offset: 14,
              },
              mark: {
                color: '#b7bcc8',
              },
              bar: {
                color: '#b7bcc8',
                cornerRadiusTopLeft: 4,
                cornerRadiusTopRight: 4,
              },
              line: {
                color: '#d6dae2',
                strokeWidth: 2.5,
              },
              point: {
                color: '#d6dae2',
                fill: '#0f1115',
                size: 46,
              },
              arc: {
                stroke: '#0f1115',
                strokeWidth: 1,
              },
              area: {
                color: '#d6dae2',
                fillOpacity: 0.16,
              },
              range: {
                category: ['#d6dae2', '#9ea4b2', '#727a88', '#e6e0d4', '#a39b8f', '#555b66'],
              },
            },
          });

          // Extract the SVG content
          const svgElement = tempContainer.querySelector('svg');
          if (svgElement) {
            const svgString = svgElement.outerHTML;
            svgCache.set(spec, svgString);

            if (isMountedRef.current && spec === currentSpecRef.current) {
              setSvgContent(svgString);
              setIsLoading(false);
              setError(null);
            }
          } else {
            throw new Error('No SVG element generated');
          }

          // Clean up vega instance
          result.finalize();
        } finally {
          // Always remove the temp container
          document.body.removeChild(tempContainer);
        }
      } catch (err) {
        if (isMountedRef.current && spec === currentSpecRef.current) {
          const errorMessage = err instanceof Error ? err.message : 'Failed to render chart';
          logger.error('VegaChart render error:', err);
          errorCache.set(spec, errorMessage);
          setError(errorMessage);
          setIsLoading(false);
        }
      }
    };

    renderChart();
  }, [spec]);

  if (error) {
    return (
      <div className="vega-container vega-error">
        <div className="vega-error-header">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <span>Chart Error</span>
        </div>
        <p className="vega-error-message">{error}</p>
        <details className="vega-error-details">
          <summary>View source</summary>
          <pre className="vega-source">{spec}</pre>
        </details>
      </div>
    );
  }

  if (isLoading) {
    return null;
  }

  if (svgContent) {
    return (
      <div
        className="vega-container"
        dangerouslySetInnerHTML={{ __html: svgContent }}
      />
    );
  }

  return null;
};

export const VegaChart = memo(VegaChartComponent, (prevProps, nextProps) => {
  return prevProps.spec === nextProps.spec;
});

export default VegaChart;
