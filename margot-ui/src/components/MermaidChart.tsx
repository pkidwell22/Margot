import React, { useEffect, useRef, useState, useMemo } from 'react';
import mermaid from 'mermaid';

// Initialize mermaid once with dark theme settings
let mermaidInitialized = false;
if (!mermaidInitialized) {
  mermaid.initialize({
    startOnLoad: false,
    theme: 'dark',
    securityLevel: 'loose',
    suppressErrorRendering: true,
    themeVariables: {
      primaryColor: '#3b82f6',
      primaryTextColor: '#e5e7eb',
      primaryBorderColor: '#4b5563',
      lineColor: '#6b7280',
      secondaryColor: '#1f2937',
      tertiaryColor: '#374151',
      background: '#111827',
      mainBkg: '#1f2937',
      nodeBorder: '#4b5563',
      clusterBkg: '#1f2937',
      titleColor: '#f3f4f6',
      edgeLabelBackground: '#1f2937',
    },
    flowchart: {
      htmlLabels: true,
      curve: 'basis',
    },
  });
  mermaidInitialized = true;
}

interface MermaidChartProps {
  chart: string;
}

// Generate stable ID outside component to prevent re-renders
let idCounter = 0;

export const MermaidChart: React.FC<MermaidChartProps> = ({ chart }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [svg, setSvg] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const [renderState, setRenderState] = useState<'loading' | 'success' | 'error'>('loading');

  // Generate stable ID once per component instance
  const stableId = useMemo(() => `mermaid-${++idCounter}`, []);

  // Track if we've already attempted to render this exact chart
  const lastChartRef = useRef<string>('');

  useEffect(() => {
    const trimmedChart = chart.trim();

    // Skip if we already rendered this exact chart
    if (lastChartRef.current === trimmedChart) {
      return;
    }

    // Mark as attempted immediately to prevent re-runs
    lastChartRef.current = trimmedChart;

    if (!trimmedChart) {
      setError('Empty chart definition');
      setRenderState('error');
      return;
    }

    const renderChart = async () => {
      try {
        // Clean up any existing element with this ID
        const existingEl = document.getElementById(stableId);
        if (existingEl) {
          existingEl.remove();
        }

        // Render the chart
        const { svg: renderedSvg } = await mermaid.render(stableId, trimmedChart);
        setSvg(renderedSvg);
        setError(null);
        setRenderState('success');
      } catch (err) {
        const errorMessage = err instanceof Error ? err.message : 'Failed to render diagram';
        setError(errorMessage);
        setSvg('');
        setRenderState('error');
      }
    };

    renderChart();
  }, [chart, stableId]);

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

export default MermaidChart;
