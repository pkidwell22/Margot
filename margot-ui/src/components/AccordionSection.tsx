import { ReactNode } from 'react';

export interface AccordionSectionProps {
  title: string;
  count: number;
  isExpanded: boolean;
  onToggle: () => void;
  isAlwaysExpanded?: boolean;
  accentColor?: string;
  children: ReactNode;
}

export function AccordionSection({
  title,
  count,
  isExpanded,
  onToggle,
  isAlwaysExpanded = false,
  accentColor,
  children,
}: AccordionSectionProps) {
  return (
    <div className="accordion-section">
      <button
        type="button"
        className={`accordion-header ${isAlwaysExpanded ? 'accordion-header-static' : ''}`}
        onClick={onToggle}
        aria-expanded={isExpanded}
        disabled={isAlwaysExpanded}
        style={accentColor ? { borderLeftColor: accentColor } : undefined}
      >
        <span
          className={`accordion-chevron ${isExpanded ? 'accordion-chevron-expanded' : ''}`}
          aria-hidden="true"
        >
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M4 2L8 6L4 10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        <span className="accordion-title">{title}</span>
        <span className="accordion-count">{count}</span>
      </button>

      <div className={`accordion-body ${isExpanded ? 'accordion-body-expanded' : ''}`}>
        <div className="accordion-body-inner">{isExpanded ? children : null}</div>
      </div>
    </div>
  );
}
