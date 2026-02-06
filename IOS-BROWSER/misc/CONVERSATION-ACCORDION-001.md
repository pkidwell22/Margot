# Ticket: Implement Conversation Pagination with Monthly Accordion Groups

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 3-4 hours  
**Assignee**: TBD  
**Depends On**: None (can implement independently)

---

## Problem

The current conversation list is limited to 50 conversations (or 100 after quick fix). Users with extensive conversation history cannot access older conversations. Additionally, the flat list becomes unwieldy with 100+ items and provides poor time-based navigation.

## Solution

Implement pagination with **collapsible accordion groups organized by time period**. Conversations are grouped into:
- **Last 7 Days** (always expanded) - Most recent week of conversations
- **This Month** (collapsible) - Current month excluding last 7 days
- **Last Month** (collapsible)  
- **2 Months Ago** (collapsible)
- **3+ Months Ago** (collapsible, with "Load More Months" button)

This provides better organization, easier navigation to specific time periods, and progressive loading of older data. The last 7 days are always visible for quick access to recent work.

---

## Design Specification

### Visual Design

```
┌─────────────────────────────────────┐
│  📌 Pinned                          │  ← Non-collapsible, always visible
│  ├─ Conversation about React...     │
│  ├─ Meeting notes from Dec 19       │
├─────────────────────────────────────┤
│  ▼ Last 7 Days                      │  ← Always expanded
│  ├─ Today's conversation            │
│  ├─ Yesterday's chat                │
│  ├─ Dec 18 - Code review            │
│  └─ Dec 17 - Bug fix discussion     │
├─────────────────────────────────────┤
│  ► This Month (December 2025)       │  ← Collapsed (excludes last 7 days)
│  │ Dec 15 - Project planning        │
│  │ Dec 10 - Architecture review     │
├─────────────────────────────────────┤
│  ► Last Month (November 2025)       │  ← Collapsed (8 conversations)
├─────────────────────────────────────┤
│  ► 2 Months Ago (October 2025)      │  ← Collapsed (12 conversations)
├─────────────────────────────────────┤
│  ► 3+ Months Ago (15 conversations) │  ← Collapsed
│                                     │
│  [Load More History...]             │  ← Fetches older months
└─────────────────────────────────────┘
```

### Accordion Behavior

1. **Pinned Section**
   - Always visible at top
   - Never collapsible
   - Shows up to 10 pinned conversations
   - Shows "View all pinned" if more than 10

2. **Last 7 Days** ⭐
   - **Always expanded** (cannot be collapsed)
   - Shows all conversations from the last 7 days
   - Chevron down (▼) for visual consistency
   - Most recent week always visible for quick access
   - If no conversations in last 7 days, shows "No recent conversations" message

3. **This Month**
   - Collapsed by default
   - Shows conversations from current month **excluding** last 7 days
   - Chevron right (►) indicates collapsed state
   - Click header to expand/collapse
   - Smooth CSS transition animation
   - Shows conversation count in header

4. **Last Month, 2 Months Ago, 3+ Months Ago**
   - Collapsed by default
   - Chevron right (►) indicates collapsed state
   - Click header to expand/collapse
   - Smooth CSS transition animation
   - Shows conversation count in header

5. **Load More Button**
   - Appears at bottom of 3+ Months Ago section
   - Fetches next batch of older conversations
   - Creates new accordion sections for newly loaded months
   - Disappears when no more history available

---

## Implementation

### Phase 1: Update Types

**File**: `margot-ui/src/types.ts`

```typescript
// Add accordion state
export interface AccordionState {
  last7Days: boolean;      // always true (cannot be collapsed)
  thisMonth: boolean;      // default: false
  lastMonth: boolean;      // default: false
  twoMonthsAgo: boolean;   // default: false  
  older: boolean;          // default: false
}

// Update conversation list state
export interface ConversationListState {
  conversations: Conversation[];
  isLoading: boolean;
  error: string | null;
  hasMore: boolean;
  currentPage: number;
  isLoadingMore: boolean;
  accordionState: AccordionState;  // NEW
  loadedMonths: string[];          // Track which months are loaded
}

// Month group structure
export interface MonthGroup {
  key: string;              // '2025-12', '2025-11', 'last7days', etc.
  label: string;           // 'Last 7 Days', 'December 2025', etc.
  conversations: Conversation[];
  isPinned: boolean;       // false for time groups
  relativeMonth: number;   // -1 = last 7 days, 0 = this month, 1 = last month, etc.
  isLast7Days: boolean;    // true for the last 7 days group
}
```

### Phase 2: Create Month Grouping Utility

**File**: `margot-ui/src/utils/monthGrouping.ts`

```typescript
import { Conversation, MonthGroup } from '../types';

interface GroupedByTime {
  pinned: Conversation[];
  last7Days: MonthGroup;
  thisMonth: MonthGroup;
  lastMonth: MonthGroup;
  twoMonthsAgo: MonthGroup;
  older: MonthGroup[];
}

export function groupConversationsByTime(
  conversations: Conversation[],
  now: Date = new Date()
): GroupedByTime {
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth();
  
  // Calculate 7 days ago
  const sevenDaysAgo = new Date(now);
  sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);
  sevenDaysAgo.setHours(0, 0, 0, 0);
  
  // Separate pinned conversations
  const pinned = conversations.filter(c => c.is_pinned);
  const unpinned = conversations.filter(c => !c.is_pinned);
  
  // Separate last 7 days from rest
  const last7DaysConversations = unpinned.filter(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    return date >= sevenDaysAgo;
  });
  
  const olderConversations = unpinned.filter(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    return date < sevenDaysAgo;
  });
  
  // Helper to get month key
  const getMonthKey = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
  
  // Helper to get relative month index
  const getRelativeMonth = (date: Date): number => {
    const yearDiff = currentYear - date.getFullYear();
    const monthDiff = currentMonth - date.getMonth();
    return yearDiff * 12 + monthDiff;
  };
  
  // Helper to format month label
  const formatMonthLabel = (date: Date, relativeMonth: number): string => {
    const monthNames = [
      'January', 'February', 'March', 'April', 'May', 'June',
      'July', 'August', 'September', 'October', 'November', 'December'
    ];
    
    if (relativeMonth === 0) return `This Month (${monthNames[date.getMonth()]} ${date.getFullYear()})`;
    if (relativeMonth === 1) return `Last Month (${monthNames[date.getMonth()]} ${date.getFullYear()})`;
    if (relativeMonth === 2) return `2 Months Ago (${monthNames[date.getMonth()]} ${date.getFullYear()})`;
    return `${monthNames[date.getMonth()]} ${date.getFullYear()}`;
  };
  
  // Group older conversations by month
  const monthGroups: Map<string, MonthGroup> = new Map();
  
  olderConversations.forEach(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    const key = getMonthKey(date);
    const relativeMonth = getRelativeMonth(date);
    
    if (!monthGroups.has(key)) {
      monthGroups.set(key, {
        key,
        label: formatMonthLabel(date, relativeMonth),
        conversations: [],
        isPinned: false,
        relativeMonth,
        isLast7Days: false
      });
    }
    
    monthGroups.get(key)!.conversations.push(conv);
  });
  
  // Sort conversations within each group by date (newest first)
  monthGroups.forEach(group => {
    group.conversations.sort((a, b) => {
      const dateA = new Date(a.last_message_at || a.created_at);
      const dateB = new Date(b.last_message_at || b.created_at);
      return dateB.getTime() - dateA.getTime();
    });
  });
  
  // Sort last 7 days conversations
  last7DaysConversations.sort((a, b) => {
    const dateA = new Date(a.last_message_at || a.created_at);
    const dateB = new Date(b.last_message_at || b.created_at);
    return dateB.getTime() - dateA.getTime();
  });
  
  // Sort month keys (newest first)
  const sortedKeys = Array.from(monthGroups.keys()).sort().reverse();
  
  // Categorize months
  const thisMonthKey = getMonthKey(now);
  
  // Build result
  const result: GroupedByTime = {
    pinned,
    last7Days: {
      key: 'last7days',
      label: 'Last 7 Days',
      conversations: last7DaysConversations,
      isPinned: false,
      relativeMonth: -1, // Special value for last 7 days
      isLast7Days: true
    },
    thisMonth: monthGroups.get(thisMonthKey) || {
      key: thisMonthKey,
      label: formatMonthLabel(now, 0),
      conversations: [],
      isPinned: false,
      relativeMonth: 0,
      isLast7Days: false
    },
    lastMonth: sortedKeys
      .filter(k => monthGroups.get(k)!.relativeMonth === 1)
      .map(k => monthGroups.get(k)!)[0] || {
        key: `${currentYear}-${String(currentMonth).padStart(2, '0')}`,
        label: formatMonthLabel(new Date(currentYear, currentMonth - 1), 1),
        conversations: [],
        isPinned: false,
        relativeMonth: 1,
        isLast7Days: false
      },
    twoMonthsAgo: sortedKeys
      .filter(k => monthGroups.get(k)!.relativeMonth === 2)
      .map(k => monthGroups.get(k)!)[0] || {
        key: `${currentYear}-${String(currentMonth - 1).padStart(2, '0')}`,
        label: formatMonthLabel(new Date(currentYear, currentMonth - 2), 2),
        conversations: [],
        isPinned: false,
        relativeMonth: 2,
        isLast7Days: false
      },
    older: sortedKeys
      .filter(k => {
        const group = monthGroups.get(k)!;
        return group.relativeMonth >= 3;
      })
      .map(k => monthGroups.get(k)!)
  };
  
  return result;
}

// Get unique months from conversation list
export function getUniqueMonths(conversations: Conversation[]): string[] {
  const months = new Set<string>();
  conversations.forEach(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
    months.add(key);
  });
  return Array.from(months).sort().reverse();
}
```

### Phase 3: Update Store

**File**: `margot-ui/src/store/conversationStore.ts`

```typescript
import { AccordionState, MonthGroup } from '../types';
import { groupConversationsByMonth } from '../utils/monthGrouping';

interface ConversationState {
  conversations: Conversation[];
  isLoading: boolean;
  error: string | null;
  hasMore: boolean;
  currentPage: number;
  isLoadingMore: boolean;
  accordionState: AccordionState;
  loadedMonths: string[];
}

const initialState: ConversationState = {
  conversations: [],
  isLoading: false,
  error: null,
  hasMore: false,
  currentPage: 1,
  isLoadingMore: false,
  accordionState: {
    last7Days: true,     // Always expanded
    thisMonth: false,    // Collapsed by default
    lastMonth: false,
    twoMonthsAgo: false,
    older: false
  },
  loadedMonths: []
};

// In store implementation
export const useConversationStore = create<ConversationState & ConversationActions>()(
  devtools(
    persist(
      (set, get) => ({
        ...initialState,
        
        // Toggle accordion section
        toggleAccordionSection: (section: keyof AccordionState) => {
          set((state) => ({
            accordionState: {
              ...state.accordionState,
              [section]: !state.accordionState[section]
            }
          }));
        },
        
        // Get grouped conversations (computed)
        getGroupedConversations: () => {
          const { conversations } = get();
          return groupConversationsByTime(conversations);
        },
        
        // Expand all sections
        expandAllSections: () => {
          set({
            accordionState: {
              last7Days: true,
              thisMonth: true,
              lastMonth: true,
              twoMonthsAgo: true,
              older: true
            }
          });
        },
        
        // Collapse all except last 7 days
        collapseAllExceptRecent: () => {
          set({
            accordionState: {
              last7Days: true,     // Always keep expanded
              thisMonth: false,
              lastMonth: false,
              twoMonthsAgo: false,
              older: false
            }
          });
        },
        
        // Existing loadConversations and loadMoreConversations...
        // (keep existing implementation)
      }),
      {
        name: 'conversation-store',
        partialize: (state) => ({
          accordionState: state.accordionState,
          loadedMonths: state.loadedMonths
        })
      }
    )
  )
);
```

### Phase 4: Create Accordion Components

**File**: `margot-ui/src/components/AccordionSection.tsx`

```typescript
import React, { ReactNode } from 'react';
import './AccordionSection.css';

interface AccordionSectionProps {
  title: string;
  count: number;
  isExpanded: boolean;
  onToggle: () => void;
  children: ReactNode;
  className?: string;
  isPinned?: boolean;
}

export const AccordionSection: React.FC<AccordionSectionProps> = ({
  title,
  count,
  isExpanded,
  onToggle,
  children,
  className = '',
  isPinned = false
}) => {
  return (
    <div className={`accordion-section ${className} ${isExpanded ? 'expanded' : ''}`}>
      <button
        className={`accordion-header ${isPinned ? 'pinned' : ''}`}
        onClick={onToggle}
        aria-expanded={isExpanded}
        aria-controls={`accordion-content-${title}`}
      >
        <span className="accordion-icon">
          {isPinned ? '📌' : isExpanded ? '▼' : '►'}
        </span>
        <span className="accordion-title">{title}</span>
        <span className="accordion-count">({count})</span>
      </button>
      
      <div
        id={`accordion-content-${title}`}
        className={`accordion-content ${isExpanded ? 'expanded' : ''}`}
        role="region"
        aria-labelledby={`accordion-header-${title}`}
      >
        {children}
      </div>
    </div>
  );
};
```

**File**: `margot-ui/src/components/AccordionSection.css`

```css
.accordion-section {
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.accordion-header {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 12px 16px;
  background: transparent;
  border: none;
  color: rgba(255, 255, 255, 0.9);
  cursor: pointer;
  text-align: left;
  transition: background-color 0.2s;
}

.accordion-header:hover {
  background: rgba(255, 255, 255, 0.05);
}

.accordion-header.pinned {
  cursor: default;
}

.accordion-header.pinned:hover {
  background: transparent;
}

.accordion-icon {
  width: 20px;
  margin-right: 8px;
  font-size: 12px;
  text-align: center;
}

.accordion-title {
  flex: 1;
  font-weight: 500;
  font-size: 14px;
}

.accordion-count {
  color: rgba(255, 255, 255, 0.5);
  font-size: 13px;
  margin-left: 8px;
}

.accordion-content {
  max-height: 0;
  overflow: hidden;
  transition: max-height 0.3s ease-out;
}

.accordion-content.expanded {
  max-height: 2000px; /* Adjust based on expected content */
  transition: max-height 0.3s ease-in;
}

/* Ensure content is visible when expanded */
.accordion-section.expanded .accordion-content {
  max-height: none;
  overflow: visible;
}
```

### Phase 5: Update ConversationList Component

**File**: `margot-ui/src/components/ConversationList.tsx`

```typescript
import React from 'react';
import { useConversationStore } from '../store/conversationStore';
import { AccordionSection } from './AccordionSection';
import { ConversationItem } from './ConversationItem';
import { groupConversationsByTime } from '../utils/monthGrouping';
import './ConversationList.css';

export const ConversationList: React.FC = () => {
  const {
    conversations,
    isLoading,
    isLoadingMore,
    hasMore,
    accordionState,
    toggleAccordionSection,
    loadMoreConversations
  } = useConversationStore();
  
  const grouped = groupConversationsByTime(conversations);
  
  if (isLoading) {
    return <div className="conversation-list-loading">Loading conversations...</div>;
  }
  
  if (conversations.length === 0) {
    return <div className="conversation-list-empty">No conversations yet</div>;
  }
  
  return (
    <div className="conversation-list" role="list" aria-label="Conversation list">
      {/* Pinned Section */}
      {grouped.pinned.length > 0 && (
        <AccordionSection
          title="Pinned"
          count={grouped.pinned.length}
          isExpanded={true}
          onToggle={() => {}} // No-op for pinned
          isPinned={true}
          className="pinned-section"
        >
          {grouped.pinned.map(conv => (
            <ConversationItem key={conv.id} conversation={conv} />
          ))}
        </AccordionSection>
      )}
      
      {/* Last 7 Days - Always Expanded */}
      <AccordionSection
        title="Last 7 Days"
        count={grouped.last7Days.conversations.length}
        isExpanded={true}  // Always expanded, ignores accordionState
        onToggle={() => {}} // No-op, cannot be collapsed
        className="last7days-section"
      >
        {grouped.last7Days.conversations.length > 0 ? (
          grouped.last7Days.conversations.map(conv => (
            <ConversationItem key={conv.id} conversation={conv} />
          ))
        ) : (
          <div className="no-recent-conversations">
            No conversations in the last 7 days
          </div>
        )}
      </AccordionSection>
      
      {/* This Month (excluding last 7 days) */}
      <AccordionSection
        title={grouped.thisMonth.label}
        count={grouped.thisMonth.conversations.length}
        isExpanded={accordionState.thisMonth}
        onToggle={() => toggleAccordionSection('thisMonth')}
      >
        {grouped.thisMonth.conversations.map(conv => (
          <ConversationItem key={conv.id} conversation={conv} />
        ))}
      </AccordionSection>
      
      {/* Last Month */}
      {grouped.lastMonth.conversations.length > 0 && (
        <AccordionSection
          title={grouped.lastMonth.label}
          count={grouped.lastMonth.conversations.length}
          isExpanded={accordionState.lastMonth}
          onToggle={() => toggleAccordionSection('lastMonth')}
        >
          {grouped.lastMonth.conversations.map(conv => (
            <ConversationItem key={conv.id} conversation={conv} />
          ))}
        </AccordionSection>
      )}
      
      {/* 2 Months Ago */}
      {grouped.twoMonthsAgo.conversations.length > 0 && (
        <AccordionSection
          title={grouped.twoMonthsAgo.label}
          count={grouped.twoMonthsAgo.conversations.length}
          isExpanded={accordionState.twoMonthsAgo}
          onToggle={() => toggleAccordionSection('twoMonthsAgo')}
        >
          {grouped.twoMonthsAgo.conversations.map(conv => (
            <ConversationItem key={conv.id} conversation={conv} />
          ))}
        </AccordionSection>
      )}
      
      {/* Older Months */}
      {grouped.older.length > 0 && (
        <AccordionSection
          title={`3+ Months Ago (${grouped.older.reduce((sum, g) => sum + g.conversations.length, 0)} conversations)`}
          count={grouped.older.reduce((sum, g) => sum + g.conversations.length, 0)}
          isExpanded={accordionState.older}
          onToggle={() => toggleAccordionSection('older')}
        >
          {grouped.older.map(monthGroup => (
            <div key={monthGroup.key} className="older-month-subgroup">
              <div className="older-month-header">{monthGroup.label}</div>
              {monthGroup.conversations.map(conv => (
                <ConversationItem key={conv.id} conversation={conv} />
              ))}
            </div>
          ))}
          
          {/* Load More Button */}
          {hasMore && (
            <button
              className="load-more-button"
              onClick={loadMoreConversations}
              disabled={isLoadingMore}
              aria-label="Load older conversations"
            >
              {isLoadingMore ? (
                <>
                  <span className="spinner" />
                  Loading more history...
                </>
              ) : (
                'Load More History'
              )}
            </button>
          )}
        </AccordionSection>
      )}
      
      {/* Show load more if no older months yet but has more pages */}
      {grouped.older.length === 0 && hasMore && (
        <button
          className="load-more-button"
          onClick={loadMoreConversations}
          disabled={isLoadingMore}
        >
          {isLoadingMore ? 'Loading...' : 'Load Older Conversations'}
        </button>
      )}
    </div>
  );
};
```

**File**: `margot-ui/src/components/ConversationList.css`

```css
.conversation-list {
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  height: 100%;
}

.conversation-list-loading,
.conversation-list-empty {
  padding: 24px;
  text-align: center;
  color: rgba(255, 255, 255, 0.5);
  font-size: 14px;
}

/* Pinned section styling */
.pinned-section .accordion-header {
  background: rgba(34, 197, 94, 0.1);
  border-left: 3px solid #22c55e;
}

.pinned-section .accordion-header .accordion-title {
  color: #22c55e;
  font-weight: 600;
}

/* Last 7 Days section styling */
.last7days-section .accordion-header {
  background: rgba(59, 130, 246, 0.1);
  border-left: 3px solid #3b82f6;
  cursor: default; /* Cannot be collapsed */
}

.last7days-section .accordion-header:hover {
  background: rgba(59, 130, 246, 0.1); /* No hover effect since always expanded */
}

.last7days-section .accordion-header .accordion-title {
  color: #60a5fa;
  font-weight: 600;
}

.last7days-section .accordion-header .accordion-icon {
  color: #60a5fa;
}

/* No recent conversations message */
.no-recent-conversations {
  padding: 16px;
  text-align: center;
  color: rgba(255, 255, 255, 0.4);
  font-size: 14px;
  font-style: italic;
}

/* Older month subgroups */
.older-month-subgroup {
  margin-left: 16px;
  border-left: 2px solid rgba(255, 255, 255, 0.1);
  padding-left: 12px;
  margin-bottom: 12px;
}

.older-month-header {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.5);
  padding: 8px 0;
  margin-bottom: 4px;
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

/* Load more button */
.load-more-button {
  width: calc(100% - 32px);
  margin: 16px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.7);
  cursor: pointer;
  font-size: 14px;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.load-more-button:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.1);
  color: white;
  border-color: rgba(255, 255, 255, 0.2);
}

.load-more-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.spinner {
  display: inline-block;
  width: 16px;
  height: 16px;
  border: 2px solid rgba(255, 255, 255, 0.3);
  border-top-color: white;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* Smooth scrollbar */
.conversation-list::-webkit-scrollbar {
  width: 6px;
}

.conversation-list::-webkit-scrollbar-track {
  background: transparent;
}

.conversation-list::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.2);
  border-radius: 3px;
}

.conversation-list::-webkit-scrollbar-thumb:hover {
  background: rgba(255, 255, 255, 0.3);
}
```

### Phase 6: Keyboard Navigation

**File**: `margot-ui/src/hooks/useAccordionKeyboard.ts`

```typescript
import { useCallback } from 'react';

export function useAccordionKeyboard(
  toggleSection: (section: string) => void
) {
  const handleKeyDown = useCallback((
    event: React.KeyboardEvent,
    section: string
  ) => {
    switch (event.key) {
      case 'Enter':
      case ' ':
        event.preventDefault();
        toggleSection(section);
        break;
      case 'ArrowDown':
        event.preventDefault();
        // Focus next accordion header
        const next = event.currentTarget.parentElement?.nextElementSibling?.querySelector('.accordion-header') as HTMLElement;
        next?.focus();
        break;
      case 'ArrowUp':
        event.preventDefault();
        // Focus previous accordion header
        const prev = event.currentTarget.parentElement?.previousElementSibling?.querySelector('.accordion-header') as HTMLElement;
        prev?.focus();
        break;
      case 'Home':
        event.preventDefault();
        // Focus first accordion header
        const first = event.currentTarget.closest('.conversation-list')?.querySelector('.accordion-header') as HTMLElement;
        first?.focus();
        break;
      case 'End':
        event.preventDefault();
        // Focus last accordion header
        const headers = event.currentTarget.closest('.conversation-list')?.querySelectorAll('.accordion-header');
        const last = headers?.[headers.length - 1] as HTMLElement;
        last?.focus();
        break;
    }
  }, [toggleSection]);
  
  return { handleKeyDown };
}
```

---

## Testing Checklist

### Accordion Functionality
- [ ] Load app with conversations across multiple months
- [ ] Verify "Last 7 Days" is always expanded and visible
- [ ] Verify "Last 7 Days" cannot be collapsed (click does nothing)
- [ ] Verify "This Month" (excluding last 7 days) is collapsed by default
- [ ] Verify "Last Month", "2 Months Ago", "3+ Months Ago" are collapsed
- [ ] Click each accordion header to expand/collapse
- [ ] Verify smooth CSS transition animation
- [ ] Verify conversation counts display correctly in headers
- [ ] Test with no conversations in last 7 days (shows "No recent conversations" message)
- [ ] Test with no older conversations (3+ months section hidden)
- [ ] Test with only current month conversations

### Pinned Conversations
- [ ] Pinned section always visible at top
- [ ] Pinned icon (📌) displays correctly
- [ ] Pinned section not collapsible
- [ ] Pinned styling (green border) applied
- [ ] Test with 10+ pinned (shows all if space permits)

### Pagination
- [ ] Click "Load More History" fetches older conversations
- [ ] Newly loaded months appear in "3+ Months Ago" section
- [ ] Loading spinner shows during fetch
- [ ] Button disables during loading
- [ ] Button disappears when no more pages
- [ ] New conversations append correctly to month groups

### Keyboard Navigation
- [ ] Tab navigates between accordion headers
- [ ] Enter/Space toggles accordion section
- [ ] ArrowDown moves focus to next section
- [ ] ArrowUp moves focus to previous section
- [ ] Home key moves to first section
- [ ] End key moves to last section
- [ ] ARIA attributes correct (aria-expanded, aria-controls)

### Integration
- [ ] Search filters conversations within visible sections
- [ ] Clicking search result expands containing section
- [ ] Pinning conversation moves it to pinned section
- [ ] Unpinning returns to appropriate month section (or Last 7 Days if recent)
- [ ] Deleting updates counts correctly
- [ ] Creating new conversation appears in "Last 7 Days" (if within 7 days)
- [ ] Creating older conversation appears in correct month section
- [ ] Sidebar scrolling smooth with many conversations

### Edge Cases
- [ ] Empty state (no conversations)
- [ ] Only pinned conversations
- [ ] No conversations in last 7 days (shows empty message)
- [ ] 50+ conversations in last 7 days
- [ ] 50+ conversations in single month
- [ ] Conversations spanning 12+ months
- [ ] Timezone edge cases (month boundaries, 7-day boundary)
- [ ] Rapid expand/collapse doesn't break animation
- [ ] Conversation exactly 7 days old (boundary condition)

---

## Success Criteria

- [ ] Conversations organized into time-based groups (Last 7 Days, months)
- [ ] Last 7 Days always visible and expanded, all other sections collapsed by default
- [ ] Accordion animations smooth (300ms transition)
- [ ] Pinned section distinct and always visible
- [ ] Last 7 Days section styled with blue accent (distinct from pinned green)
- [ ] "Load More" fetches additional months
- [ ] Keyboard navigation fully accessible
- [ ] Performance smooth with 200+ conversations
- [ ] Mobile responsive (touch-friendly accordion headers)
- [ ] ARIA-compliant for screen readers
- [ ] No regression in search/pin/delete functionality

---

## Performance Considerations

1. **Memoization**: Use `useMemo` for `groupConversationsByTime` result
2. **Virtualization**: Consider react-window if 500+ conversations  
3. **Lazy loading**: Only render visible accordion content
4. **Debounce**: Debounce accordion toggle to prevent rapid-fire clicks
5. **Date calculations**: `groupConversationsByTime` runs on every render, memoize it

---

## Future Enhancements

1. **Date Jump**: Dropdown to jump to specific month/year
2. **Month Search**: Filter to show only conversations from selected month
3. **Collapsible All**: "Collapse All" / "Expand All" buttons
4. **Month Stats**: Show message count, token usage per month
5. **Archive**: Archive old months to reduce load time

---

## Related Tickets

- `CONVERSATION-LIMIT-001.md` - Quick fix to increase limit to 100 (optional prerequisite)
- This ticket supersedes the flat pagination approach
