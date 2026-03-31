import React from 'react';
interface LoadingIndicatorProps {
  status: string;
  detail: string;
}

// Status configurations with labels only (no emojis)
const STATUS_CONFIGS: Record<string, { label: string }> = {
  starting: { label: 'Starting' },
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
      <div className="loading-content">
        <span className="loading-label">{config.label}</span>
        {detail && <span className="loading-detail">{detail}</span>}
      </div>
    </div>
  );
};

export default LoadingIndicator;
