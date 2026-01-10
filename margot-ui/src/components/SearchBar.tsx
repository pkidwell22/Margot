import { forwardRef, useRef } from 'react';

export interface SearchBarProps {
  query: string;
  onSearch: (query: string) => void;
  isSearching: boolean;
  placeholder?: string;
}

export const SearchBar = forwardRef<HTMLInputElement, SearchBarProps>(
  function SearchBar(
    {
      query,
      onSearch,
      isSearching,
      placeholder = '',
    },
    ref
  ) {
    const internalRef = useRef<HTMLInputElement>(null);
    // Use forwarded ref or internal ref
    const inputRef = (ref as React.RefObject<HTMLInputElement>) || internalRef;

    const handleClear = () => {
    onSearch('');
    inputRef.current?.focus();
  };

  return (
    <div className="search-bar">
      {/* Search Icon */}
      <svg
        className="search-bar-icon"
        width="16"
        height="16"
        viewBox="0 0 16 16"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M7 12C9.76142 12 12 9.76142 12 7C12 4.23858 9.76142 2 7 2C4.23858 2 2 4.23858 2 7C2 9.76142 4.23858 12 7 12Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M14 14L10.5 10.5"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      {/* Input */}
      <input
        ref={inputRef}
        type="text"
        className="search-bar-input"
        value={query}
        onChange={(e) => onSearch(e.target.value)}
        placeholder={placeholder}
      />

      {/* Loading Indicator or Clear Button */}
      {isSearching && (
        <div className="search-bar-loading">
          <svg
            className="search-bar-spinner"
            width="16"
            height="16"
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
          className="search-bar-clear"
          onClick={handleClear}
          title="Clear search"
          aria-label="Clear search"
        >
          ×
        </button>
      )}
    </div>
  );
});
