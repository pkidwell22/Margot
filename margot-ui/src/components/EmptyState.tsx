interface EmptyStateProps {
  onPromptClick?: (prompt: string) => void;
}

export const EmptyState = ({ onPromptClick }: EmptyStateProps) => {
  return (
    <div className="empty-state">
      <div className="empty-state-content">
        <h2 className="empty-state-title">Hi! I'm Margot, your AI assistant.</h2>
      </div>
    </div>
  );
};

