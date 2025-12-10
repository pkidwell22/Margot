import React, { useEffect, useState, memo } from 'react';
import embed, { VisualizationSpec } from 'vega-embed';
import * as vega from 'vega';

// Suppress vega warnings globally
vega.logger(vega.None);

interface VegaChartProps {
  spec: string;
}

// Cache for rendered SVG strings
const svgCache = new Map<string, string>();
const errorCache = new Map<string, string>();

const VegaChartComponent: React.FC<VegaChartProps> = ({ spec }) => {
  const [svgContent, setSvgContent] = useState<string | null>(svgCache.get(spec) || null);
  const [error, setError] = useState<string | null>(errorCache.get(spec) || null);
  const [isLoading, setIsLoading] = useState(!svgCache.has(spec) && !errorCache.has(spec));

  useEffect(() => {
    // Already have cached result
    if (svgCache.has(spec)) {
      setSvgContent(svgCache.get(spec)!);
      setIsLoading(false);
      return;
    }

    if (errorCache.has(spec)) {
      setError(errorCache.get(spec)!);
      setIsLoading(false);
      return;
    }

    if (!spec) {
      setError('Empty chart specification');
      setIsLoading(false);
      return;
    }

    let isCancelled = false;

    const renderChart = async () => {
      // Parse the JSON spec
      let parsedSpec: VisualizationSpec;
      try {
        parsedSpec = JSON.parse(spec);
      } catch (parseErr) {
        const errorMessage = `Invalid JSON: ${parseErr instanceof Error ? parseErr.message : 'Parse error'}`;
        errorCache.set(spec, errorMessage);
        if (!isCancelled) {
          setError(errorMessage);
          setIsLoading(false);
        }
        return;
      }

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
                labelColor: '#e5e5e5',
                titleColor: '#ffffff',
                gridColor: 'rgba(255,255,255,0.08)',
                domainColor: 'rgba(255,255,255,0.2)',
                tickColor: 'rgba(255,255,255,0.2)',
              },
              legend: {
                labelColor: '#e5e5e5',
                titleColor: '#ffffff',
              },
              title: {
                color: '#ffffff',
              },
              mark: {
                color: '#4ade80',
              },
              bar: {
                color: '#4ade80',
              },
              line: {
                color: '#4ade80',
                strokeWidth: 2,
              },
              point: {
                color: '#4ade80',
                fill: '#4ade80',
              },
              arc: {
                stroke: '#0a0a0a',
                strokeWidth: 1,
              },
              area: {
                color: '#4ade80',
                fillOpacity: 0.3,
              },
              range: {
                category: ['#4ade80', '#22c55e', '#16a34a', '#15803d', '#166534', '#14532d'],
              },
            },
          });

          // Extract the SVG content
          const svgElement = tempContainer.querySelector('svg');
          if (svgElement) {
            const svgString = svgElement.outerHTML;
            svgCache.set(spec, svgString);

            if (!isCancelled) {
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
        if (!isCancelled) {
          const errorMessage = err instanceof Error ? err.message : 'Failed to render chart';
          console.error('VegaChart render error:', err);
          errorCache.set(spec, errorMessage);
          setError(errorMessage);
          setIsLoading(false);
        }
      }
    };

    renderChart();

    return () => {
      isCancelled = true;
    };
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
    return (
      <div className="vega-container vega-loading">
        <div className="vega-loading-spinner" />
        <span>Rendering chart...</span>
      </div>
    );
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
