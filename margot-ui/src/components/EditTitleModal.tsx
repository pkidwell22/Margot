import { useState, useEffect, useRef } from 'react';

interface EditTitleModalProps {
  isOpen: boolean;
  currentTitle: string;
  onSave: (newTitle: string) => Promise<void>;
  onClose: () => void;
}

export function EditTitleModal({ isOpen, currentTitle, onSave, onClose }: EditTitleModalProps) {
  const [title, setTitle] = useState(currentTitle);
  const [isSaving, setIsSaving] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // Reset title when modal opens
  useEffect(() => {
    if (isOpen) {
      setTitle(currentTitle);
      // Focus input after modal opens
      setTimeout(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      }, 100);
    }
  }, [isOpen, currentTitle]);

  // Keyboard shortcuts
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSave();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, title, onClose]);

  const handleSave = async () => {
    const trimmedTitle = title.trim();

    // Validation
    if (!trimmedTitle) {
      return;
    }

    if (trimmedTitle === currentTitle) {
      onClose();
      return;
    }

    if (trimmedTitle.length > 50) {
      return;
    }

    setIsSaving(true);
    try {
      await onSave(trimmedTitle);
      onClose();
    } catch (error) {
      // Error handling done by parent
    } finally {
      setIsSaving(false);
    }
  };

  if (!isOpen) return null;

  return (
    <>
      {/* Backdrop */}
      <div className="modal-backdrop" onClick={onClose} />

      {/* Modal */}
      <div className="modal">
        <div className="modal-header">
          <h2 className="modal-title">Edit Title</h2>
          <button
            className="modal-close"
            onClick={onClose}
            aria-label="Close"
            disabled={isSaving}
          >
            ×
          </button>
        </div>

        <div className="modal-body">
          <input
            ref={inputRef}
            type="text"
            className="modal-input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Enter conversation title"
            maxLength={50}
            disabled={isSaving}
          />
          <div className="modal-hint">
            {title.length}/50 characters
          </div>
        </div>

        <div className="modal-footer">
          <button
            className="modal-button modal-button-secondary"
            onClick={onClose}
            disabled={isSaving}
          >
            Cancel
          </button>
          <button
            className="modal-button modal-button-primary"
            onClick={handleSave}
            disabled={isSaving || !title.trim() || title.trim().length > 50}
          >
            {isSaving ? 'Saving...' : 'Save'}
          </button>
        </div>
      </div>
    </>
  );
}
