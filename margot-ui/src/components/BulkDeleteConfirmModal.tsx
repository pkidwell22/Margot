import { useState, useEffect } from 'react';

interface BulkDeleteConfirmModalProps {
  isOpen: boolean;
  selectedCount: number;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}

export function BulkDeleteConfirmModal({
  isOpen,
  selectedCount,
  onConfirm,
  onCancel,
}: BulkDeleteConfirmModalProps) {
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onCancel();
      } else if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleConfirm();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onCancel]);

  const handleConfirm = async () => {
    setIsDeleting(true);
    try {
      await onConfirm();
    } finally {
      setIsDeleting(false);
    }
  };

  if (!isOpen || selectedCount <= 0) return null;

  return (
    <>
      <div className="modal-backdrop" onClick={onCancel} />

      <div className="modal modal-danger">
        <div className="modal-header">
          <h2 className="modal-title">Delete Conversations</h2>
          <button
            className="modal-close"
            onClick={onCancel}
            aria-label="Close"
            disabled={isDeleting}
          >
            ×
          </button>
        </div>

        <div className="modal-body">
          <div className="modal-warning">
            <div className="modal-warning-icon" aria-hidden="true">
              <svg width="18" height="18" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path
                  d="M8 2.25L14 13H2L8 2.25Z"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinejoin="round"
                />
                <path d="M8 6V9" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
                <circle cx="8" cy="11.4" r="0.8" fill="currentColor" />
              </svg>
            </div>
            <div className="modal-warning-text">
              <p className="modal-warning-eyebrow">Permanent action</p>
              <p className="modal-warning-title">These conversations will be removed from your library.</p>
              <p className="modal-warning-message">
                Delete <span className="modal-inline-emphasis">{selectedCount} selected {selectedCount === 1 ? 'conversation' : 'conversations'}</span> and permanently remove every message in them.
              </p>
            </div>
          </div>
        </div>

        <div className="modal-footer">
          <button
            className="modal-button modal-button-secondary"
            onClick={onCancel}
            disabled={isDeleting}
          >
            Cancel
          </button>
          <button
            className="modal-button modal-button-danger"
            onClick={handleConfirm}
            disabled={isDeleting}
          >
            {isDeleting
              ? 'Deleting...'
              : `Delete ${selectedCount} ${selectedCount === 1 ? 'Conversation' : 'Conversations'}`}
          </button>
        </div>
      </div>
    </>
  );
}
