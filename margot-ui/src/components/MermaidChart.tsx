import React, { useEffect, useRef, useState, memo } from 'react';
import mermaid from 'mermaid';

// Initialize mermaid with Margot theme
let mermaidInitialized = false;
const initMermaid = () => {
  if (!mermaidInitialized) {
    mermaid.initialize({
      startOnLoad: false,
      theme: 'base',
      securityLevel: 'loose',
      suppressErrorRendering: true,
      themeVariables: {
        // Nodes
        primaryColor: '#4ade80',
        primaryBorderColor: '#4ade80',
        primaryTextColor: '#000000',

        // Secondary (used for some node types)
        secondaryColor: '#4ade80',
        secondaryBorderColor: '#4ade80',
        secondaryTextColor: '#000000',

        // Tertiary
        tertiaryColor: '#4ade80',
        tertiaryBorderColor: '#4ade80',
        tertiaryTextColor: '#000000',

        // Lines
        lineColor: '#ffffff',

        // Background
        background: 'transparent',
        mainBkg: '#4ade80',

        // Text on lines
        textColor: '#ffffff',

        // Flowchart specific
        nodeBorder: '#4ade80',
        clusterBkg: '#4ade80',
        clusterBorder: '#4ade80',
        defaultLinkColor: '#ffffff',

        // Edge labels
        edgeLabelBackground: 'transparent',
      },
      flowchart: {
        htmlLabels: true,
        curve: 'basis',
        padding: 20,
      },
    });
    mermaidInitialized = true;
  }
};


interface MermaidChartProps {
  chart: string;
}

// Global cache for rendered SVGs - persists across component remounts
const CACHE_VERSION = 5;
const svgCache = new Map<string, string>();
const errorCache = new Map<string, string>();

// Clear cache on load to pick up new styles
svgCache.clear();
errorCache.clear();

// Generate stable ID for mermaid rendering
let idCounter = 0;

const MermaidChartComponent: React.FC<MermaidChartProps> = ({ chart }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const trimmedChart = chart.trim();

  // Check cache first - if we have a cached result, use it immediately
  const cachedSvg = svgCache.get(trimmedChart);
  const cachedError = errorCache.get(trimmedChart);

  const [svg, setSvg] = useState<string>(cachedSvg || '');
  const [error, setError] = useState<string | null>(cachedError || null);
  const [renderState, setRenderState] = useState<'loading' | 'success' | 'error'>(
    cachedSvg ? 'success' : cachedError ? 'error' : 'loading'
  );

  // Use a ref for the ID to keep it stable across renders
  const idRef = useRef<string>(`mermaid-${++idCounter}`);

  useEffect(() => {
    // If we already have a cached result, no need to render again
    if (cachedSvg || cachedError) {
      return;
    }

    // Initialize mermaid on first render
    initMermaid();

    if (!trimmedChart) {
      setError('Empty chart definition');
      setRenderState('error');
      errorCache.set(trimmedChart, 'Empty chart definition');
      return;
    }

    let isCancelled = false;

    const renderChart = async () => {
      try {
        // Clean up any existing element with this ID
        const existingEl = document.getElementById(idRef.current);
        if (existingEl) {
          existingEl.remove();
        }

        // Render the chart
        const { svg: renderedSvg } = await mermaid.render(idRef.current, trimmedChart);

        if (!isCancelled) {
          // Cache the result
          svgCache.set(trimmedChart, renderedSvg);
          setSvg(renderedSvg);
          setError(null);
          setRenderState('success');
        }
      } catch (err) {
        if (!isCancelled) {
          const errorMessage = err instanceof Error ? err.message : 'Failed to render diagram';
          // Cache the error
          errorCache.set(trimmedChart, errorMessage);
          setError(errorMessage);
          setSvg('');
          setRenderState('error');
        }
      }
    };

    renderChart();

    return () => {
      isCancelled = true;
    };
  }, [trimmedChart, cachedSvg, cachedError]);

  if (renderState === 'loading') {
    return (
      <div className="mermaid-container mermaid-loading">
        <div className="mermaid-loading-spinner" />
        <span>Rendering diagram...</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mermaid-container mermaid-error">
        <div className="mermaid-error-header">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <span>Diagram Error</span>
        </div>
        <p className="mermaid-error-message">{error}</p>
        <details className="mermaid-error-details">
          <summary>View source</summary>
          <pre className="mermaid-source">{chart}</pre>
        </details>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="mermaid-container"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
};

// Wrap in React.memo with custom comparison to prevent re-renders when chart content is the same
export const MermaidChart = memo(MermaidChartComponent, (prevProps, nextProps) => {
  return prevProps.chart.trim() === nextProps.chart.trim();
});
export default MermaidChart;
