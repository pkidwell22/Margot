import { forwardRef, useImperativeHandle, useRef } from 'react';

export interface ChatLibraryHeaderProps {
  query: string;
  onSearch: (query: string) => void;
  isSearching: boolean;
}

export interface ChatLibraryHeaderHandle {
  openSearch: () => void;
  focusSearch: () => void;
  closeSearch: () => boolean;
}

export const ChatLibraryHeader = forwardRef<ChatLibraryHeaderHandle, ChatLibraryHeaderProps>(function ChatLibraryHeader({
  query,
  onSearch,
  isSearching,
}: ChatLibraryHeaderProps, ref) {
  const searchInputRef = useRef<HTMLInputElement>(null);

  const focusSearch = () => {
    window.setTimeout(() => {
      searchInputRef.current?.focus();
      searchInputRef.current?.select();
    }, 0);
  };

  const handleClear = () => {
    onSearch('');
    searchInputRef.current?.focus();
  };

  useImperativeHandle(
    ref,
    () => ({
      openSearch: focusSearch,
      focusSearch,
      closeSearch: () => {
        const hadQuery = query.length > 0;
        onSearch('');
        return hadQuery;
      },
    }),
    [query, onSearch]
  );

  return (
    <div className="chat-library-header">
      <span className="chat-library-title">Chat Library</span>

      <div className="chat-library-search-shell">
        <input
          ref={searchInputRef}
          type="text"
          className="chat-library-search-input"
          value={query}
          onChange={(e) => onSearch(e.target.value)}
          placeholder="Search chats"
          aria-label="Search chats"
        />

        {isSearching && (
          <div className="chat-library-search-loading" aria-hidden="true">
            <svg
              className="chat-library-search-spinner"
              width="14"
              height="14"
              viewBox="0 0 16 16"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <circle
                cx="8"
                cy="8"
                r="6"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeDasharray="10 20"
              />
            </svg>
          </div>
        )}

        {!isSearching && query && (
          <button
            type="button"
            className="chat-library-search-clear"
            onClick={handleClear}
            title="Clear search"
            aria-label="Clear search"
          >
            <svg
              width="12"
              height="12"
              viewBox="0 0 12 12"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                d="M9 3L3 9M3 3L9 9"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
});
