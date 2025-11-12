import { useState, useRef, useEffect, useCallback } from 'react';
import { useChat } from './hooks/useChat';
import { Message } from './types';
import { ChatMessage } from './components/ChatMessage';
import { ChatInput } from './components/ChatInput';
import { EmptyState } from './components/EmptyState';
import { TypingIndicator } from './components/TypingIndicator';
import { SearchResults } from './components/SearchResults';
import { setupKeyboardShortcuts } from './utils/keyboardShortcuts';
import { getCurrentWindow } from '@tauri-apps/api/window';

function App() {
  const { messages, sendMessage, isStreaming, clearMessages, toolStatus } = useChat();
  const [inputValue, setInputValue] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  
  // Check if currently searching
  const isSearching = messages.some(m => m.isSearching);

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
      sendMessage(inputValue);
      setInputValue('');
    }
  }, [inputValue, isStreaming, isSearching, sendMessage]);

  const handlePromptClick = useCallback((prompt: string) => {
    setInputValue(prompt);
    inputRef.current?.focus();
  }, []);

  const handleNewChat = useCallback(() => {
    if (window.confirm('Start a new chat? This will clear your current conversation.')) {
      clearMessages();
    }
  }, [clearMessages]);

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
      }
    });
    return cleanup;
  }, [handleNewChat]);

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
    <div className="flex flex-col h-screen app-container" style={{ fontFamily: 'inherit' }}>
      {/* Header */}
      <div className="chat-header">
        <h1 className="chat-header-title">Margot</h1>
        <div className="chat-header-actions">
          <button 
            className="chat-header-button"
            onClick={() => console.log('Settings')}
            title="Settings"
          >
            ⚙
          </button>
          <button 
            className="new-chat-button"
            onClick={handleNewChat}
            title="New Chat (Cmd+N)"
            style={{ backgroundColor: '#000000', color: 'white' }}
          >
            <span className="new-chat-icon" style={{ color: 'white' }}>+</span>
            <span className="new-chat-label" style={{ color: 'white' }}>New Chat</span>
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
            {isStreaming && !messages[messages.length - 1]?.content && !toolStatus && (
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
        />
      </div>
    </div>
  );
}

export default App;
