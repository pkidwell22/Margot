interface SearchResultsProps {
  content: string;
}

export const SearchResults = ({ content }: SearchResultsProps) => {
  if (!content) {
    return null;
  }

  return (
    <div className="search-results-container">
      <div className="search-results-header">
        <span className="search-label">SEARCH RESULTS</span>
      </div>
      <div className="search-result-card card-appear">
        <div className="search-result-content">
          <pre className="search-result-text">{content}</pre>
        </div>
      </div>
    </div>
  );
};

