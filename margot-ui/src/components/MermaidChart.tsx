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


// Sanitize Mermaid chart to fix common LLM generation issues
const sanitizeMermaidChart = (chart: string): string => {
  let sanitized = chart;

  // Remove quotes inside node labels [text]
  // Handles: ["text"], ['text'], [some "quoted" text]
  sanitized = sanitized.replace(/\[([^\]]*?)\]/g, (_match, content) => {
    const cleanContent = content.replace(/["']/g, '');
    return `[${cleanContent}]`;
  });

  // Same for parentheses node labels (text)
  sanitized = sanitized.replace(/\(([^)]*?)\)/g, (match, content) => {
    if (/[a-zA-Z0-9]/.test(content)) {
      const cleanContent = content.replace(/["']/g, '');
      return `(${cleanContent})`;
    }
    return match;
  });

  // Same for curly brace labels {text}
  sanitized = sanitized.replace(/\{([^}]*?)\}/g, (match, content) => {
    if (/[a-zA-Z0-9]/.test(content)) {
      const cleanContent = content.replace(/["']/g, '');
      return `{${cleanContent}}`;
    }
    return match;
  });

  return sanitized;
};

interface MermaidChartProps {
  chart: string;
}

// Global cache for rendered SVGs - persists across component remounts
const svgCache = new Map<string, string>();
const errorCache = new Map<string, string>();

// Clear cache on load to pick up new styles
svgCache.clear();
errorCache.clear();

// Generate stable ID for mermaid rendering
let idCounter = 0;

const MermaidChartComponent: React.FC<MermaidChartProps> = ({ chart }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const trimmedChart = sanitizeMermaidChart(chart.trim());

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
        let { svg: renderedSvg } = await mermaid.render(idRef.current, trimmedChart);

        // Post-process SVG to enforce Margot theme
        // Remove inline fill styles that override our CSS (often embedded in chart definitions)
        const parser = new DOMParser();
        const svgDoc = parser.parseFromString(renderedSvg, 'image/svg+xml');
        const svgEl = svgDoc.querySelector('svg');

        if (svgEl) {
          // Process all elements with inline fill styles in nodes
          svgEl.querySelectorAll('.node rect, .node polygon, .node circle, .node ellipse').forEach(el => {
            const style = el.getAttribute('style');
            if (style && style.includes('fill:')) {
              // Replace any fill color with our green
              const newStyle = style.replace(/fill:[^;!]+(!important)?/g, 'fill:#4ade80');
              el.setAttribute('style', newStyle);
            }
            // Also set fill attribute directly
            el.setAttribute('fill', '#4ade80');
            el.setAttribute('stroke', '#4ade80');
          });

          // Process edge paths for white connectors
          svgEl.querySelectorAll('.edgePath path, .flowchart-link').forEach(el => {
            el.setAttribute('stroke', '#ffffff');
            const style = el.getAttribute('style');
            if (style) {
              const newStyle = style.replace(/stroke:[^;!]+(!important)?/g, 'stroke:#ffffff');
              el.setAttribute('style', newStyle);
            }
          });

          // Process arrow markers
          svgEl.querySelectorAll('marker path').forEach(el => {
            el.setAttribute('fill', '#ffffff');
            const style = el.getAttribute('style');
            if (style) {
              const newStyle = style.replace(/fill:[^;!]+(!important)?/g, 'fill:#ffffff');
              el.setAttribute('style', newStyle);
            }
          });

          // Process node labels for black text
          // Target: span.nodeLabel > p, and the div/span containers
          svgEl.querySelectorAll('.nodeLabel, .nodeLabel p, .nodeLabel div, foreignObject div, foreignObject span, foreignObject p').forEach(el => {
            el.setAttribute('fill', '#000000');
            const style = el.getAttribute('style') || '';
            // Add color with !important to override inherited styles
            const newStyle = style.replace(/color:[^;!]+(!important)?/gi, '').replace(/;;/g, ';');
            el.setAttribute('style', newStyle + ';color:#000000 !important');
          });

          // Edge labels - black text on white background for readability
          svgEl.querySelectorAll('.edgeLabel, .edgeLabel p, .edgeLabel div, .edgeLabel span').forEach(el => {
            const style = el.getAttribute('style') || '';
            const newStyle = style.replace(/color:[^;!]+(!important)?/gi, '').replace(/;;/g, ';');
            el.setAttribute('style', newStyle + ';color:#000000 !important');
          });

          // Add white background to edge label containers and fix clipping
          svgEl.querySelectorAll('.labelBkg').forEach(el => {
            const style = el.getAttribute('style') || '';
            const newStyle = style
              .replace(/background[^;]*;?/gi, '')
              .replace(/max-width[^;]*;?/gi, '')
              .replace(/;;/g, ';');
            el.setAttribute('style', newStyle + ';background:#ffffff !important;padding:2px 6px !important;border-radius:4px !important;max-width:none !important;overflow:visible !important');
          });

          // Also fix foreignObject which may be clipping
          svgEl.querySelectorAll('.edgeLabel foreignObject, .edgeLabels foreignObject').forEach(el => {
            el.setAttribute('width', '200');
            el.setAttribute('style', 'overflow:visible !important');
          });

          // Serialize back to string
          const serializer = new XMLSerializer();
          renderedSvg = serializer.serializeToString(svgEl);
        }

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
