import { MargotLogo } from './MargotLogo';

interface EmptyStateProps {
  onPromptClick?: (prompt: string) => void;
}

export const EmptyState = ({ onPromptClick: _onPromptClick }: EmptyStateProps) => {
  return (
    <div className="empty-state">
      <div className="empty-state-content">
        <MargotLogo className="empty-state-logo" />
        <h2 className="empty-state-title">Hi! I'm Margot.</h2>
      </div>
    </div>
  );
};

