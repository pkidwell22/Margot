import { useState, useRef, useEffect, useCallback } from 'react';
import { useChat } from './hooks/useChat';
import { useConversationStore } from './store/conversationStore';
import { useConversationSearch } from './hooks/useConversationSearch';
import { Message } from './types';
import { ChatMessage } from './components/ChatMessage';
import { ChatInput } from './components/ChatInput';
import { EmptyState } from './components/EmptyState';
import { TypingIndicator } from './components/TypingIndicator';
import { Sidebar } from './components/Sidebar';
import { ConversationList } from './components/ConversationList';
import { SearchBar } from './components/SearchBar';
import { Filters } from './components/Filters';
import { EditTitleModal } from './components/EditTitleModal';
import { DeleteConfirmModal } from './components/DeleteConfirmModal';
import { ToastContainer } from './components/Toast';
import { useToast } from './contexts/ToastContext';
import { setupKeyboardShortcuts } from './utils/keyboardShortcuts';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { LoadingIndicator } from './components/LoadingIndicator';
import { useAudioPlayback } from './hooks/useAudioPlayback';
import { useLocalStorage } from './hooks/useLocalStorage';
import { VoiceInputButton } from './components/VoiceInputButton';
import { loadVoiceSettings, saveVoiceSettings } from './services/voiceSettings';
import { exportConversation as apiExportConversation } from './services/conversationsApi';

function App() {
  // Conversations management with Zustand store
  const {
    conversations,
    currentId,
    loading: conversationsLoading,
    error: conversationsError,
    loadConversations,
    togglePin,
    deleteConversation,
    editTitle,
    setCurrentId,
  } = useConversationStore();

  // Chat hook with conversation update callback
  const handleConversationUpdate = useCallback((conversationId: string) => {
    console.log('[APP] Conversation update:', conversationId);
    // Refresh conversation list to show new/updated conversation
    loadConversations(true);
    // Set as current conversation
    setCurrentId(conversationId);
  }, [loadConversations, setCurrentId]);

  const { messages, sendMessage, isStreaming, newConversation, loadConversation, toolStatus, statusInfo } = useChat({
    onConversationUpdate: handleConversationUpdate
  });

  const [inputValue, setInputValue] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Toast notifications
  const { showToast } = useToast();

  // Sidebar state with localStorage persistence
  const [sidebarOpen, setSidebarOpen] = useLocalStorage('sidebar-open', true);

  // Modal state
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);

  // Search functionality
  const {
    query: searchQuery,
    setQuery: setSearchQuery,
    results: searchResults,
    isSearching: isSearchingConversations,
    clearSearch,
    hasQuery,
  } = useConversationSearch();

  // Filters state
  const [pinnedOnly, setPinnedOnly] = useState(false);

  // Voice features
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const { stopPlayback, isPlaying } = useAudioPlayback();

  // Check if currently searching
  const isSearching = messages.some(m => m.isSearching);

  // Load conversations on mount
  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  // Show error toast when conversation error occurs
  useEffect(() => {
    if (conversationsError) {
      showToast('error', conversationsError.message);
    }
  }, [conversationsError, showToast]);

  // Load TTS settings on mount
  useEffect(() => {
    const settings = loadVoiceSettings();
    setTtsEnabled(settings.ttsEnabled);
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const handleScroll = useCallback(() => {
    if (messagesContainerRef.current) {
      const { scrollTop, scrollHeight, clientHeight } = messagesContainerRef.current;
      const isNearBottom = scrollHeight - scrollTop - clientHeight < 100;
      setShowScrollButton(!isNearBottom);
    }
  }, []);

  const handleSubmit = useCallback(() => {
    if (inputValue.trim() && !isStreaming && !isSearching) {
      // Stop any playing audio when sending new message
      stopPlayback();
      sendMessage(inputValue);
      setInputValue('');
    }
  }, [inputValue, isStreaming, isSearching, sendMessage, stopPlayback]);

  const handleTTSToggle = useCallback((enabled: boolean) => {
    setTtsEnabled(enabled);
    const settings = loadVoiceSettings();
    saveVoiceSettings({ ...settings, ttsEnabled: enabled });
    if (!enabled) {
      stopPlayback();
    }
  }, [stopPlayback]);

  const handleVoiceTranscript = useCallback((text: string) => {
    setInputValue((prev) => prev + (prev ? ' ' : '') + text);
    inputRef.current?.focus();
  }, []);

  const handlePromptClick = useCallback((prompt: string) => {
    setInputValue(prompt);
    inputRef.current?.focus();
  }, []);

  const handleNewChat = useCallback(() => {
    console.log('[NEW_CHAT] Starting new chat...');

    // Clear current conversation (no confirmation needed - history is saved)
    newConversation();
    setCurrentId(null); // Deselect in sidebar
    loadConversations(true); // Refresh conversation list

    // Focus input and scroll to top for better UX
    setTimeout(() => {
      inputRef.current?.focus();
      messagesContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
    }, 100);

    console.log('[NEW_CHAT] New chat started');
  }, [newConversation, loadConversations, setCurrentId]);

  const handleSidebarToggle = useCallback(() => {
    setSidebarOpen((prev) => !prev);
  }, [setSidebarOpen]);

  const handleSelectConversation = useCallback((conversationId: string) => {
    console.log('[APP] Selecting conversation:', conversationId);
    // Set current conversation
    setCurrentId(conversationId);
    // Load conversation messages
    loadConversation(conversationId);
  }, [setCurrentId, loadConversation]);

  const handleEditTitle = useCallback((conversationId: string) => {
    setSelectedConversationId(conversationId);
    setEditModalOpen(true);
  }, []);

  const handleEditSave = useCallback(async (newTitle: string) => {
    if (selectedConversationId) {
      try {
        await editTitle(selectedConversationId, newTitle);
        showToast('success', 'Title updated');
      } catch (err) {
        // Error toast already shown by useEffect
      }
    }
  }, [selectedConversationId, editTitle, showToast]);

  const handleDeleteClick = useCallback((conversationId: string) => {
    setSelectedConversationId(conversationId);
    setDeleteModalOpen(true);
  }, []);

  const handleDeleteConfirm = useCallback(async () => {
    if (selectedConversationId) {
      try {
        await deleteConversation(selectedConversationId);
        showToast('success', 'Conversation deleted');
        setDeleteModalOpen(false);
      } catch (err) {
        // Error toast already shown by useEffect
      }
    }
  }, [selectedConversationId, deleteConversation, showToast]);

  const handleTogglePin = useCallback(async (conversationId: string) => {
    try {
      await togglePin(conversationId);
      const conversation = conversations.find((c) => c.id === conversationId);
      if (conversation) {
        showToast(
          'success',
          conversation.is_pinned ? 'Conversation pinned' : 'Conversation unpinned'
        );
      }
    } catch (err) {
      // Error toast already shown by useEffect
    }
  }, [togglePin, conversations, showToast]);

  const handleExportClick = useCallback(async (conversationId: string) => {
    try {
      setSelectedConversationId(conversationId);
      // For now, export as JSON by default. Could add a menu for format selection.
      await apiExportConversation(conversationId, 'json');
      showToast('success', 'Conversation exported as JSON');
    } catch (err) {
      showToast('error', 'Failed to export conversation');
    }
  }, [showToast]);

  const handleClearFilters = useCallback(() => {
    setPinnedOnly(false);
    clearSearch();
  }, [clearSearch]);

  // Search input ref for keyboard shortcut
  const searchInputRef = useRef<HTMLInputElement>(null);

  const handleFocusSearch = useCallback(() => {
    searchInputRef.current?.focus();
    // Open sidebar if closed
    if (!sidebarOpen) {
      setSidebarOpen(true);
    }
  }, [sidebarOpen, setSidebarOpen]);

  const handleClearSearch = useCallback(() => {
    // Only clear search if there's an active query
    if (hasQuery) {
      clearSearch();
    }
  }, [hasQuery, clearSearch]);

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    const container = messagesContainerRef.current;
    if (container) {
      container.addEventListener('scroll', handleScroll);
      return () => container.removeEventListener('scroll', handleScroll);
    }
  }, [handleScroll]);

  // Setup keyboard shortcuts
  useEffect(() => {
    const cleanup = setupKeyboardShortcuts({
      onClear: handleNewChat,
      onNewChat: handleNewChat,
      onFocusInput: () => {
        inputRef.current?.focus();
      },
      onToggleSidebar: handleSidebarToggle,
      onFocusSearch: handleFocusSearch,
      onClearSearch: handleClearSearch,
    });
    return cleanup;
  }, [handleNewChat, handleSidebarToggle, handleFocusSearch, handleClearSearch]);

  // Set title bar style on macOS
  useEffect(() => {
    const setTitleBarStyle = async () => {
      try {
        const appWindow = getCurrentWindow();
        await appWindow.setTitleBarStyle('overlay');
      } catch (error) {
        // Ignore errors (e.g., on non-macOS platforms)
        console.log('Could not set title bar style:', error);
      }
    };
    setTitleBarStyle();
  }, []);

  return (
    <>
      {/* Window Drag Bar - Fixed at top for moving the window */}
      <div className="window-drag-bar" data-tauri-drag-region />

      {/* Sidebar */}
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={handleSidebarToggle}
        fixedHeader={
          <>
            {/* Search Bar */}
            <SearchBar
              ref={searchInputRef}
              query={searchQuery}
              onSearch={setSearchQuery}
              isSearching={isSearchingConversations}
            />

            {/* Filters */}
            <Filters
              pinnedOnly={pinnedOnly}
              onPinnedToggle={() => setPinnedOnly(!pinnedOnly)}
              onClear={handleClearFilters}
              hasActiveFilters={pinnedOnly || hasQuery}
            />
          </>
        }
      >
        {/* Conversation List - show search results if searching, otherwise show all */}
        <ConversationList
          conversations={hasQuery ? searchResults : conversations.filter(c => !pinnedOnly || c.is_pinned)}
          currentId={currentId}
          onSelect={handleSelectConversation}
          onDelete={handleDeleteClick}
          onPin={handleTogglePin}
          onEdit={handleEditTitle}
          onExport={handleExportClick}
          loading={hasQuery ? isSearchingConversations : conversationsLoading}
          error={conversationsError}
          onRetry={() => loadConversations(true)}
          isSearching={hasQuery}
        />
      </Sidebar>

      {/* Fixed Title Bar Controls - next to traffic lights */}
      <div className="titlebar-controls">
        <button
          className="sidebar-toggle-button-header"
          onClick={handleSidebarToggle}
          title={`${sidebarOpen ? 'Close' : 'Open'} sidebar (Cmd+B)`}
          aria-label={`${sidebarOpen ? 'Close' : 'Open'} sidebar`}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 20 20"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              d="M3 5h14M3 10h14M3 15h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
        <span className="titlebar-title">Mountain Meadow Systems</span>
      </div>

      {/* Main App Container */}
      <div className={`flex flex-col h-screen app-container ${sidebarOpen ? 'app-with-sidebar' : 'app-without-sidebar'}`} style={{ fontFamily: 'inherit' }}>
        {/* Header - just for new chat button */}
        <div className="chat-header">
          <div className="chat-header-left"></div>
          <div className="chat-header-actions">
            <button
              className="new-chat-button"
              onClick={handleNewChat}
              title="New Chat (Cmd+N)"
              aria-label="New Chat"
            >
              +
            </button>
          </div>
        </div>

      {/* Messages Container */}
      <div 
        ref={messagesContainerRef}
        className="flex-1 overflow-y-auto px-6 py-4 messages-container"
        style={{ scrollBehavior: 'smooth' }}
      >
        {messages.length === 0 ? (
          <EmptyState onPromptClick={handlePromptClick} />
        ) : (
          <>
            {messages.map((message: Message, index: number) => (
              <ChatMessage key={index} message={message} index={index} />
            ))}
            {/* Loading Indicator - shows during tool calls */}
            {isStreaming && statusInfo && (
              <LoadingIndicator
                status={statusInfo.status}
                detail={statusInfo.detail}
              />
            )}
            {/* Typing Indicator - shows when waiting for initial response */}
            {isStreaming && !messages[messages.length - 1]?.content && !toolStatus && !statusInfo && (
              <div className="flex justify-start">
                <div className="message message-assistant">
                  <TypingIndicator />
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      {/* Scroll to Bottom Button */}
      {showScrollButton && (
        <button
          className="scroll-to-bottom-button"
          onClick={scrollToBottom}
          title="Scroll to bottom"
          aria-label="Scroll to bottom"
        >
          ↓
        </button>
      )}

      {/* Input Container */}
      <div className="input-container px-6 py-4">
        {/* Tool Status Line */}
        {toolStatus && (
          <div className="tool-status-line">
            {toolStatus}
          </div>
        )}
        <ChatInput
          value={inputValue}
          onChange={setInputValue}
          onSubmit={handleSubmit}
          disabled={isStreaming || isSearching}
          placeholder={isSearching ? 'Searching...' : isStreaming ? 'Margot is typing...' : 'Ask Margot anything...'}
          inputRef={inputRef}
          voiceButton={
            <VoiceInputButton
              onTranscript={handleVoiceTranscript}
              disabled={isStreaming || isSearching}
            />
          }
        />
      </div>
      </div>

      {/* Modals */}
      {selectedConversationId && (
        <>
          <EditTitleModal
            isOpen={editModalOpen}
            currentTitle={conversations.find((c) => c.id === selectedConversationId)?.title || ''}
            onSave={handleEditSave}
            onClose={() => setEditModalOpen(false)}
          />
          <DeleteConfirmModal
            isOpen={deleteModalOpen}
            conversationTitle={conversations.find((c) => c.id === selectedConversationId)?.title || ''}
            onConfirm={handleDeleteConfirm}
            onCancel={() => setDeleteModalOpen(false)}
          />
        </>
      )}

      {/* Toast Notifications */}
      <ToastContainer />
    </>
  );
}

export default App;
