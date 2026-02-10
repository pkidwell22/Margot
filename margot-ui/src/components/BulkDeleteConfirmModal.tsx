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
            <div className="modal-warning-icon">⚠</div>
            <div className="modal-warning-text">
              <p className="modal-warning-title">This action cannot be undone</p>
              <p className="modal-warning-message">
                Are you sure you want to delete {selectedCount} selected
                {selectedCount === 1 ? ' conversation' : ' conversations'}?
                All messages will be permanently removed.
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
