import { useEffect, useRef } from 'react';

export interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  fixedHeader?: React.ReactNode;
  children: React.ReactNode;
}

export function Sidebar({ isOpen, onToggle, fixedHeader, children }: SidebarProps) {
  const sidebarRef = useRef<HTMLDivElement>(null);

  // Handle clicks outside sidebar on mobile (drawer mode)
  useEffect(() => {
    if (!isOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      // Only close on mobile (when drawer mode is active)
      if (window.innerWidth < 768 &&
          sidebarRef.current &&
          !sidebarRef.current.contains(event.target as Node)) {
        onToggle();
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen, onToggle]);

  return (
    <>
      {/* Backdrop for mobile drawer */}
      {isOpen && (
        <div
          className="sidebar-backdrop"
          onClick={onToggle}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <div
        ref={sidebarRef}
        className={`sidebar ${isOpen ? 'sidebar-open' : 'sidebar-closed'}`}
        aria-label="Conversation sidebar"
      >
        {/* Company Name */}
        <div className="sidebar-company-name">
          Mountain Meadow Systems
        </div>

        {/* Fixed Header (search bar and filters) */}
        {fixedHeader && (
          <div className="sidebar-fixed-header">
            {fixedHeader}
          </div>
        )}
        
        {/* Scrollable Content (conversation list) */}
        <div className="sidebar-content">
          {children}
        </div>

        {/* Sidebar Footer (optional - for settings, profile, etc.) */}
        <div className="sidebar-footer">
          {/* Future: Settings, profile, etc. */}
        </div>
      </div>
    </>
  );
}
