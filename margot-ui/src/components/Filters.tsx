export interface FiltersProps {
  pinnedOnly: boolean;
  onPinnedToggle: () => void;
  onClear: () => void;
  hasActiveFilters: boolean;
}

export function Filters({
  pinnedOnly,
  onPinnedToggle,
  onClear,
  hasActiveFilters,
}: FiltersProps) {
  return (
    <div className="filters">
      <div className="filters-content">
        {/* Pinned Toggle */}
        <label className="filter-checkbox">
          <input
            type="checkbox"
            checked={pinnedOnly}
            onChange={onPinnedToggle}
          />
          <span className="filter-checkbox-label">Pinned only</span>
        </label>

        {/* Clear Filters Button */}
        {hasActiveFilters && (
          <button
            className="filters-clear-button"
            onClick={onClear}
            title="Clear all filters"
          >
            Clear
          </button>
        )}
      </div>
    </div>
  );
}
