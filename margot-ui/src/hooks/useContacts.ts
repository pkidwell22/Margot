import { useState, useEffect, useCallback } from 'react';
import { logger } from '../utils/logger';

export interface Contact {
  id: string;
  name: string;
  email: string;
}

const CONTACTS_STORAGE_KEY = 'margot-contacts';

export function useContacts() {
  const [contacts, setContacts] = useState<Contact[]>([]);

  // Load contacts from localStorage on mount
  useEffect(() => {
    try {
      const stored = localStorage.getItem(CONTACTS_STORAGE_KEY);
      if (stored) {
        setContacts(JSON.parse(stored));
      }
    } catch (e) {
      logger.error('Failed to load contacts:', e);
    }
  }, []);

  // Save contacts to localStorage whenever they change
  const saveContacts = useCallback((newContacts: Contact[]) => {
    setContacts(newContacts);
    try {
      localStorage.setItem(CONTACTS_STORAGE_KEY, JSON.stringify(newContacts));
    } catch (e) {
      logger.error('Failed to save contacts:', e);
    }
  }, []);

  const addContact = useCallback((name: string, email: string) => {
    const newContact: Contact = {
      id: crypto.randomUUID(),
      name: name.trim(),
      email: email.trim().toLowerCase(),
    };
    saveContacts([...contacts, newContact]);
    return newContact;
  }, [contacts, saveContacts]);

  const removeContact = useCallback((id: string) => {
    saveContacts(contacts.filter(c => c.id !== id));
  }, [contacts, saveContacts]);

  const updateContact = useCallback((id: string, name: string, email: string) => {
    saveContacts(contacts.map(c =>
      c.id === id
        ? { ...c, name: name.trim(), email: email.trim().toLowerCase() }
        : c
    ));
  }, [contacts, saveContacts]);

  const getContactByEmail = useCallback((email: string) => {
    return contacts.find(c => c.email.toLowerCase() === email.toLowerCase());
  }, [contacts]);

  return {
    contacts,
    addContact,
    removeContact,
    updateContact,
    getContactByEmail,
  };
}
