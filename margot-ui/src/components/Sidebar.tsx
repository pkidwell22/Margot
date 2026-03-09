import { useEffect, useLayoutEffect, useRef } from 'react';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { MargotLogo } from './MargotLogo';

export type SidebarPage = 'chat' | 'tasks' | 'code' | 'configuration';

export interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  fixedHeader?: React.ReactNode;
  onContentElement?: (element: HTMLDivElement | null) => void;
  children: React.ReactNode;
}

export function Sidebar({ isOpen, onToggle, fixedHeader, onContentElement, children }: SidebarProps) {
  const sidebarRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const savedScrollTopRef = useRef(0);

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

  // Preserve conversation list scroll position across rerenders.
  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content) return;

    if (Math.abs(content.scrollTop - savedScrollTopRef.current) > 1) {
      content.scrollTop = savedScrollTopRef.current;
    }
  }, [children, isOpen]);

  const handleContentScroll = () => {
    const content = contentRef.current;
    if (!content) return;
    savedScrollTopRef.current = content.scrollTop;
  };

  useEffect(() => {
    onContentElement?.(contentRef.current);

    return () => {
      onContentElement?.(null);
    };
  }, [onContentElement]);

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
        {/* Drag region for window movement (next to traffic lights) */}
        <div
          className="sidebar-drag-region"
          onMouseDown={() => getCurrentWindow().startDragging()}
        />

        {/* Company Name - Animated Logo */}
        <div className="sidebar-company-name">
          <MargotLogo />
          <div className="sidebar-company-label">Mountain Meadow Systems</div>
        </div>

        {/* Fixed Header (search bar and filters) */}
        {fixedHeader && (
          <div className="sidebar-fixed-header">
            {fixedHeader}
          </div>
        )}
        
        {/* Scrollable Content (conversation list) */}
        <div ref={contentRef} className="sidebar-content" onScroll={handleContentScroll}>
          {children}
        </div>
      </div>
    </>
  );
}
