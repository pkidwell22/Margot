import { useState, useRef, useEffect } from 'react';
import { Contact } from '../hooks/useContacts';

interface ContactsPanelProps {
  isOpen: boolean;
  onClose: () => void;
  contacts: Contact[];
  onAddContact: (name: string, email: string) => void;
  onRemoveContact: (id: string) => void;
  onUpdateContact: (id: string, name: string, email: string) => void;
}

export function ContactsPanel({
  isOpen,
  onClose,
  contacts,
  onAddContact,
  onRemoveContact,
  onUpdateContact,
}: ContactsPanelProps) {
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editEmail, setEditEmail] = useState('');
  const panelRef = useRef<HTMLDivElement>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);

  // Focus name input when panel opens
  useEffect(() => {
    if (isOpen && nameInputRef.current) {
      setTimeout(() => nameInputRef.current?.focus(), 100);
    }
  }, [isOpen]);

  // Close on click outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen, onClose]);

  // Close on Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (editingId) {
          setEditingId(null);
        } else {
          onClose();
        }
      }
    };
    if (isOpen) {
      document.addEventListener('keydown', handleKeyDown);
    }
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose, editingId]);

  const handleAdd = () => {
    if (newName.trim() && newEmail.trim()) {
      onAddContact(newName, newEmail);
      setNewName('');
      setNewEmail('');
      nameInputRef.current?.focus();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleAdd();
    }
  };

  const startEdit = (contact: Contact) => {
    setEditingId(contact.id);
    setEditName(contact.name);
    setEditEmail(contact.email);
  };

  const saveEdit = () => {
    if (editingId && editName.trim() && editEmail.trim()) {
      onUpdateContact(editingId, editName, editEmail);
      setEditingId(null);
    }
  };

  const handleEditKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      saveEdit();
    }
  };

  if (!isOpen) return null;

  return (
    <div className="contacts-panel-overlay">
      <div className="contacts-panel" ref={panelRef}>
        <div className="contacts-panel-header">
          <h3>Contacts</h3>
          <button type="button" className="contacts-panel-close" onClick={onClose}>
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M12 4L4 12M4 4L12 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <div className="contacts-panel-add">
          <input
            ref={nameInputRef}
            type="text"
            placeholder="Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={handleKeyDown}
            className="contacts-input"
          />
          <input
            type="email"
            placeholder="Email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            onKeyDown={handleKeyDown}
            className="contacts-input"
          />
          <button
            type="button"
            className="contacts-add-button"
            onClick={handleAdd}
            disabled={!newName.trim() || !newEmail.trim()}
          >
            Add
          </button>
        </div>

        <div className="contacts-list">
          {contacts.length === 0 ? (
            <div className="contacts-empty">
              No contacts yet. Add one above.
            </div>
          ) : (
            contacts.map((contact) => (
              <div key={contact.id} className="contacts-item">
                {editingId === contact.id ? (
                  <div className="contacts-item-edit">
                    <input
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      onKeyDown={handleEditKeyDown}
                      className="contacts-input contacts-input-small"
                      autoFocus
                    />
                    <input
                      type="email"
                      value={editEmail}
                      onChange={(e) => setEditEmail(e.target.value)}
                      onKeyDown={handleEditKeyDown}
                      className="contacts-input contacts-input-small"
                    />
                    <button type="button" className="contacts-save-button" onClick={saveEdit}>
                      Save
                    </button>
                    <button type="button" className="contacts-cancel-button" onClick={() => setEditingId(null)}>
                      Cancel
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="contacts-item-info">
                      <div className="contacts-item-details">
                        <span className="contacts-item-name">{contact.name}</span>
                        <span className="contacts-item-email">{contact.email}</span>
                      </div>
                    </div>
                    <div className="contacts-item-actions">
                        <button
                          type="button"
                          className="contacts-edit-button"
                          onClick={() => startEdit(contact)}
                          title="Edit"
                      >
                        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
                          <path d="M11.5 2.5L13.5 4.5L5 13H3V11L11.5 2.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </button>
                        <button
                          type="button"
                          className="contacts-delete-button"
                          onClick={() => onRemoveContact(contact.id)}
                          title="Delete"
                      >
                        <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
                          <path d="M12 4L4 12M4 4L12 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                        </svg>
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))
          )}
        </div>

        <div className="contacts-panel-footer">
          <span className="contacts-hint">Type @ in chat to mention a contact</span>
        </div>
      </div>
    </div>
  );
}
