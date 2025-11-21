import React from 'react';

interface LoadingIndicatorProps {
  status: string;
  detail: string;
}

// Status configurations with labels only (no emojis)
const STATUS_CONFIGS: Record<string, { label: string }> = {
  analyzing: { label: 'Analyzing' },
  tool_call: { label: 'Working' },
  processing: { label: 'Processing' },
  thinking: { label: 'Thinking' },
  generating: { label: 'Writing' },
};

export const LoadingIndicator: React.FC<LoadingIndicatorProps> = ({
  status,
  detail,
}) => {
  const config = STATUS_CONFIGS[status] || STATUS_CONFIGS.thinking;

  return (
    <div className="loading-indicator">
      <div className="loading-spinner">
        <div className="loading-spinner-ring"></div>
      </div>
      <div className="loading-content">
        <div className="loading-label">{config.label}</div>
        {detail && <div className="loading-detail">{detail}</div>}
      </div>
      <div className="loading-dots">
        <span></span>
        <span></span>
        <span></span>
      </div>
    </div>
  );
};

export default LoadingIndicator;
