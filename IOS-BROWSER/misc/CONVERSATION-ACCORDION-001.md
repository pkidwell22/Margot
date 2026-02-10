# Ticket: Implement Conversation Pagination with Monthly Accordion Groups

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 4-5 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-PAGINATION-001 (pagination state in store), CONVERSATION-API-CONTRACT-001, CONVERSATION-STATE-CONSISTENCY-001

---

## Problem

The current conversation list is limited to 50-100 conversations in a flat list. Users with extensive conversation history cannot access older conversations, and the flat list becomes unwieldy. The current grouping system (Today, Yesterday, Last 7 days, Last 30 days, Older) provides no collapse/expand capability and doesn't scale well.

## Solution

Replace the existing 6-group system with **collapsible accordion groups organized by time period**:
- **Pinned** — Always visible, non-collapsible
- **Last 7 Days** — Always expanded, cannot be collapsed
- **This Month** — Collapsible, collapsed by default
- **Last Month** — Collapsible, collapsed by default
- **2 Months Ago** — Collapsible, collapsed by default  
- **3+ Months Ago** — Collapsible, with "Load More History" button

---

## Codebase Audit Findings

### What currently exists (must be replaced/modified)

**`src/utils/dateGrouping.ts`** — Current grouping logic:
- Groups conversations into 6 categories: `pinned`, `today`, `yesterday`, `lastWeek`, `lastMonth`, `older`
- Uses simple date math with local `Date()` constructor (no timezone handling)
- Interface: `GroupedConversations` with those 6 fields
- **Action**: Replace with new `monthGrouping.ts` utility. Keep `dateGrouping.ts` until migration complete, then delete.

**`src/components/ConversationList.tsx`** — Current rendering:
- Renders 6 hardcoded groups in this order: Today (lines ~88-97), Pinned (lines ~80-87), Yesterday, Last 7 days, Last 30 days, Older
- **Bug**: Pinned renders after Today — should be first (fix as part of this ticket)
- Uses `groupConversations()` from `dateGrouping.ts` 
- Each group rendered via `<ConversationGroup>` component
- No collapse/expand logic whatsoever — all groups always visible
- **Action**: Replace entire rendering logic with accordion-based groups

**`src/components/ConversationGroup.tsx`** — Current group component:
- Simple presentational component: renders header text + conversation items
- **No collapse logic** — just renders `<div className="conversation-group">` with header and items
- Existing CSS classes: `conversation-group`, `conversation-group-header`, `conversation-group-items`
- **Action**: Either enhance with collapse logic or replace with new `AccordionSection.tsx`
- **Recommendation**: Create new `AccordionSection.tsx` for clean separation. Keep `ConversationGroup.tsx` temporarily for search results rendering (which doesn't need accordion).

**`src/types.ts`** — Current types:
- `GroupedConversations` interface with 6 fixed fields
- `ConversationListResponse` with `has_more`, `total` (used by pagination ticket)
- **Action**: Add `MonthGroup`, `AccordionState` types. Deprecate `GroupedConversations`.

**`src/store/conversationStore.ts`** — Current store:
- Zustand with `persist` middleware — only persists `currentId` via `partialize`
- 5-minute cache TTL via `lastFetchedAt`
- No accordion state tracked
- **Action**: Add `accordionState` to store and to `partialize` for persistence

**`src/App.tsx`** — Current wiring:
- Passes `conversations` array as prop to `ConversationList`
- ConversationList does its own grouping internally via `groupConversations()`
- **Action**: Grouping should move to store as computed value (memoized), or stay in component with `useMemo`

### Props currently passed to ConversationList (from App.tsx ~line 517):
```
conversations, currentId, onSelect, onDelete, onPin, onEdit, onExport,
recordingConversationId, loading, error, onRetry, isSearching
```
Plus from PAGINATION-001: `hasMore, isLoadingMore, onLoadMore`

---

## Design Specification

### Visual Layout

```
┌─────────────────────────────────────┐
│  📌 Pinned (3)                      │  ← Non-collapsible, always visible
│  ├─ Meeting notes from Dec 19       │
│  ├─ Architecture reference          │
│  └─ Quick commands cheatsheet       │
├─────────────────────────────────────┤
│  ▼ Last 7 Days (4)                  │  ← Always expanded, cannot collapse
│  ├─ Today's conversation            │
│  ├─ Yesterday's chat                │
│  ├─ Dec 18 - Code review            │
│  └─ Dec 17 - Bug fix discussion     │
├─────────────────────────────────────┤
│  ► This Month — December 2025 (6)   │  ← Collapsed by default, click to expand
├─────────────────────────────────────┤
│  ► Last Month — November 2025 (8)   │  ← Collapsed by default
├─────────────────────────────────────┤
│  ► October 2025 (12)                │  ← Collapsed by default
├─────────────────────────────────────┤
│  ► Older (15)                       │  ← Collapsed by default
│                                     │
│  [Load More History...]             │  ← From PAGINATION-001
└─────────────────────────────────────┘
```

### Accordion Behavior

1. **Pinned Section**: Always visible at top. Non-collapsible. Shows pin icon (📌). Green accent border.
2. **Last 7 Days**: Always expanded. Cannot be collapsed. Chevron ▼ for visual consistency. Blue accent border. Shows "No recent conversations" if empty.
3. **This Month**: Excludes conversations already in Last 7 Days. Collapsed by default. Click header to toggle. Shows count in header. Smooth CSS transition.
4. **Last Month / 2 Months Ago**: Same behavior as This Month.
5. **Older (3+ Months)**: Contains sub-groups by month. Collapsed by default. Load More button at bottom (from PAGINATION-001).

### State Persistence
Accordion expand/collapse state persisted to localStorage via Zustand `persist` middleware. Uses absolute month keys (e.g., `"2025-12": true`) so state is stable across sessions. Only user-toggled sections are persisted — defaults apply to sections the user hasn't interacted with.

---

## Implementation

### Phase 1: Add Types

**File**: `margot-ui/src/types.ts`

```typescript
// Accordion expand/collapse state — keys are section identifiers
export interface AccordionState {
  [key: string]: boolean;  // e.g., "last7days": true, "2025-12": false, "2025-11": true
}

// Month group structure for rendering
export interface MonthGroup {
  key: string;              // 'last7days', '2025-12', '2025-11', etc.
  label: string;            // 'Last 7 Days', 'This Month — December 2025', etc.
  conversations: Conversation[];
  isAlwaysExpanded: boolean; // true for last7days and pinned
  defaultExpanded: boolean;  // initial state if not in persisted accordionState
}
```

Note: `GroupedConversations` (the old interface) remains temporarily for backward compatibility during migration. Remove after ConversationList is fully migrated.

### Phase 2: Create Month Grouping Utility

**File**: `margot-ui/src/utils/monthGrouping.ts`

This replaces the logic in `dateGrouping.ts`. Key differences:
- Groups by calendar months instead of relative day ranges
- Separates "Last 7 Days" from monthly groups to avoid overlap
- Returns `MonthGroup[]` array instead of fixed-field object
- Handles pinned conversations separately

```typescript
import { Conversation, MonthGroup } from '../types';

export interface GroupedByTime {
  pinned: Conversation[];
  last7Days: MonthGroup;
  monthGroups: MonthGroup[];  // This Month, Last Month, older months in order
}

export function groupConversationsByTime(
  conversations: Conversation[],
  now: Date = new Date()
): GroupedByTime {
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth();
  
  // Calculate 7 days ago boundary (midnight)
  const sevenDaysAgo = new Date(now);
  sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);
  sevenDaysAgo.setHours(0, 0, 0, 0);
  
  // Separate pinned from unpinned
  const pinned = conversations.filter(c => c.is_pinned);
  const unpinned = conversations.filter(c => !c.is_pinned);
  
  // Split into last 7 days vs older
  const last7DaysConvs: Conversation[] = [];
  const olderConvs: Conversation[] = [];
  
  unpinned.forEach(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    if (date >= sevenDaysAgo) {
      last7DaysConvs.push(conv);
    } else {
      olderConvs.push(conv);
    }
  });
  
  // Sort within last 7 days (newest first)
  last7DaysConvs.sort((a, b) => {
    const dateA = new Date(a.last_message_at || a.created_at).getTime();
    const dateB = new Date(b.last_message_at || b.created_at).getTime();
    return dateB - dateA;
  });
  
  // Group older conversations by month
  const monthMap = new Map<string, Conversation[]>();
  
  olderConvs.forEach(conv => {
    const date = new Date(conv.last_message_at || conv.created_at);
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
    if (!monthMap.has(key)) monthMap.set(key, []);
    monthMap.get(key)!.push(conv);
  });
  
  // Sort conversations within each month (newest first)
  monthMap.forEach(convs => {
    convs.sort((a, b) => {
      const dateA = new Date(a.last_message_at || a.created_at).getTime();
      const dateB = new Date(b.last_message_at || b.created_at).getTime();
      return dateB - dateA;
    });
  });
  
  // Build month groups sorted newest-first
  const sortedKeys = Array.from(monthMap.keys()).sort().reverse();
  
  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];
  
  const getRelativeMonth = (year: number, month: number): number => {
    return (currentYear - year) * 12 + (currentMonth - month);
  };
  
  const formatLabel = (key: string): string => {
    const [yearStr, monthStr] = key.split('-');
    const year = parseInt(yearStr);
    const month = parseInt(monthStr) - 1; // 0-indexed
    const relative = getRelativeMonth(year, month);
    const monthName = monthNames[month];
    
    if (relative === 0) return `This Month — ${monthName} ${year}`;
    if (relative === 1) return `Last Month — ${monthName} ${year}`;
    return `${monthName} ${year}`;
  };
  
  const monthGroups: MonthGroup[] = sortedKeys.map(key => ({
    key,
    label: formatLabel(key),
    conversations: monthMap.get(key)!,
    isAlwaysExpanded: false,
    defaultExpanded: false,
  }));
  
  return {
    pinned,
    last7Days: {
      key: 'last7days',
      label: 'Last 7 Days',
      conversations: last7DaysConvs,
      isAlwaysExpanded: true,
      defaultExpanded: true,
    },
    monthGroups,
  };
}
```

### Phase 3: Update Store

**File**: `margot-ui/src/store/conversationStore.ts`

Add accordion state and actions:

```typescript
// Add to state interface:
accordionState: Record<string, boolean>;  // key → expanded

// Add to initial state:
accordionState: {},  // empty = all use defaults

// Add actions:
toggleAccordionSection: (key: string) => {
  set((state) => ({
    accordionState: {
      ...state.accordionState,
      [key]: !(state.accordionState[key] ?? false)  // default collapsed
    }
  }));
},

isAccordionExpanded: (key: string, defaultExpanded: boolean) => {
  const { accordionState } = get();
  return accordionState[key] ?? defaultExpanded;
},

// Update persist partialize to include accordion state:
partialize: (state) => ({
  currentId: state.currentId,
  accordionState: state.accordionState,  // NEW: persist accordion state
})
```

### Phase 4: Create AccordionSection Component

**File**: `margot-ui/src/components/AccordionSection.tsx`

```typescript
import React, { ReactNode } from 'react';

interface AccordionSectionProps {
  title: string;
  count: number;
  isExpanded: boolean;
  onToggle: () => void;
  isAlwaysExpanded?: boolean;  // true = cannot collapse (pinned, last7days)
  accentColor?: string;        // optional left border color
  icon?: string;               // optional icon (📌 for pinned)
  children: ReactNode;
}

export const AccordionSection: React.FC<AccordionSectionProps> = ({
  title, count, isExpanded, onToggle, isAlwaysExpanded = false,
  accentColor, icon, children
}) => {
  const handleClick = () => {
    if (!isAlwaysExpanded) onToggle();
  };

  return (
    <div className={`accordion-section ${isExpanded ? 'expanded' : ''}`}>
      <button
        className={`accordion-header ${isAlwaysExpanded ? 'always-expanded' : ''}`}
        onClick={handleClick}
        aria-expanded={isExpanded}
        style={accentColor ? { borderLeftColor: accentColor } : undefined}
        tabIndex={isAlwaysExpanded ? -1 : 0}
      >
        <span className="accordion-chevron">
          {icon || (isExpanded ? '▼' : '►')}
        </span>
        <span className="accordion-title">{title}</span>
        {count > 0 && <span className="accordion-count">({count})</span>}
      </button>
      
      <div className={`accordion-body ${isExpanded ? 'expanded' : ''}`}>
        {isExpanded && children}
      </div>
    </div>
  );
};
```

**Note on CSS**: The existing CSS classes `conversation-group`, `conversation-group-header`, `conversation-group-items` from ConversationGroup.tsx should NOT be reused. New accordion classes avoid conflicts. CSS for AccordionSection:

```css
.accordion-section {
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.accordion-header {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 10px 16px;
  background: transparent;
  border: none;
  border-left: 3px solid transparent;
  color: rgba(255, 255, 255, 0.85);
  cursor: pointer;
  text-align: left;
  font-size: 13px;
  transition: background-color 0.15s;
}

.accordion-header:hover:not(.always-expanded) {
  background: rgba(255, 255, 255, 0.04);
}

.accordion-header.always-expanded {
  cursor: default;
}

.accordion-chevron {
  width: 18px;
  margin-right: 8px;
  font-size: 11px;
  text-align: center;
  transition: transform 0.2s;
}

.accordion-title {
  flex: 1;
  font-weight: 500;
}

.accordion-count {
  color: rgba(255, 255, 255, 0.4);
  font-size: 12px;
  margin-left: 6px;
}

.accordion-body {
  max-height: 0;
  overflow: hidden;
  transition: max-height 0.25s ease-out;
}

.accordion-body.expanded {
  max-height: none;
  overflow: visible;
}
```

### Phase 5: Replace ConversationList Rendering

**File**: `margot-ui/src/components/ConversationList.tsx`

This is the core change. Replace the current 6-group rendering with accordion sections.

**Key changes:**
1. Replace `groupConversations()` import (from `dateGrouping.ts`) with `groupConversationsByTime()` (from `monthGrouping.ts`)
2. Replace `<ConversationGroup>` components with `<AccordionSection>` components
3. Add accordion state from store (via props or direct store access)
4. Render pinned → last7days → monthGroups in order (fixes existing pinned-after-today bug)

```typescript
import { AccordionSection } from './AccordionSection';
import { groupConversationsByTime } from '../utils/monthGrouping';
import { useMemo } from 'react';

// Inside component:
const grouped = useMemo(
  () => groupConversationsByTime(conversations),
  [conversations]
);

// If searching, fall back to flat list (no accordion)
if (isSearching) {
  return (
    <div className="conversation-list">
      {conversations.map(conv => (
        <ConversationItem key={conv.id} conversation={conv} /* ...props */ />
      ))}
    </div>
  );
}

// Accordion rendering:
return (
  <div className="conversation-list">
    {/* Pinned - always expanded */}
    {grouped.pinned.length > 0 && (
      <AccordionSection
        title="Pinned"
        count={grouped.pinned.length}
        isExpanded={true}
        onToggle={() => {}}
        isAlwaysExpanded={true}
        icon="📌"
        accentColor="#22c55e"
      >
        {grouped.pinned.map(conv => (
          <ConversationItem key={conv.id} conversation={conv} /* ...props */ />
        ))}
      </AccordionSection>
    )}

    {/* Last 7 Days - always expanded */}
    <AccordionSection
      title="Last 7 Days"
      count={grouped.last7Days.conversations.length}
      isExpanded={true}
      onToggle={() => {}}
      isAlwaysExpanded={true}
      accentColor="#3b82f6"
    >
      {grouped.last7Days.conversations.length > 0 ? (
        grouped.last7Days.conversations.map(conv => (
          <ConversationItem key={conv.id} conversation={conv} /* ...props */ />
        ))
      ) : (
        <div className="accordion-empty">No conversations in the last 7 days</div>
      )}
    </AccordionSection>

    {/* Monthly groups */}
    {grouped.monthGroups.map(group => (
      group.conversations.length > 0 && (
        <AccordionSection
          key={group.key}
          title={group.label}
          count={group.conversations.length}
          isExpanded={accordionState[group.key] ?? group.defaultExpanded}
          onToggle={() => toggleAccordionSection(group.key)}
        >
          {group.conversations.map(conv => (
            <ConversationItem key={conv.id} conversation={conv} /* ...props */ />
          ))}
        </AccordionSection>
      )
    ))}

    {/* Load More - from PAGINATION-001 */}
    {hasMore && onLoadMore && (
      <div className="load-more-container">
        <button onClick={onLoadMore} disabled={isLoadingMore} className="load-more-button">
          {isLoadingMore ? 'Loading...' : 'Load More History'}
        </button>
      </div>
    )}
  </div>
);
```

### Phase 6: Update App.tsx Props

Add accordion props to ConversationList (or have ConversationList read from store directly):

```typescript
// Option A: Pass as props (consistent with existing pattern)
const { accordionState, toggleAccordionSection } = useConversationStore();

<ConversationList
  /* ...existing props... */
  accordionState={accordionState}
  onToggleAccordion={toggleAccordionSection}
/>

// Option B: ConversationList reads store directly (simpler, but breaks prop pattern)
// In ConversationList.tsx:
// const { accordionState, toggleAccordionSection } = useConversationStore();
```

**Recommendation**: Option A for consistency. App.tsx is already the single source of truth for ConversationList props.

### Phase 7: Cleanup

After migration is verified:
1. Delete `src/utils/dateGrouping.ts`
2. Delete `GroupedConversations` type from `types.ts`
3. Optionally remove `ConversationGroup.tsx` if no longer used (check if search results still use it)

---

## Search Integration

When `isSearching` is true, the accordion is bypassed entirely. Search results render as a flat list (matching current behavior). This avoids the complexity of expanding accordion sections to show search matches.

If desired later, search could auto-expand sections containing matches — but that's a separate enhancement.

## Cross-Cutting Guardrails

- Ensure section/grouping logic consumes the shared list contract (`CONVERSATION-API-CONTRACT-001.md`)
- Ensure local persisted accordion state follows shared consistency rules (`CONVERSATION-STATE-CONSISTENCY-001.md`)
- Validate accordion interactions in the cross-feature integration matrix before release

---

## Keyboard Accessibility

AccordionSection headers are `<button>` elements, so they're keyboard-focusable by default. Additional keyboard handling:

- **Enter/Space**: Toggle section (handled by button click)
- **ArrowDown/ArrowUp**: Move focus between accordion headers  
- **Home/End**: Jump to first/last header

Implement via a `useAccordionKeyboard` hook that attaches `onKeyDown` to each accordion header. This is optional for MVP but recommended for accessibility compliance.

---

## Timezone Handling

The current `dateGrouping.ts` uses local `Date()` with no explicit timezone handling. The new `monthGrouping.ts` follows the same approach for consistency. Both `last_message_at` and `created_at` come from the backend as ISO 8601 strings (with timezone info), and `new Date()` in JavaScript correctly interprets these.

**Edge case**: A conversation at 11:59 PM on Jan 31 vs 12:01 AM on Feb 1 will sort into different months based on the user's local timezone. This is acceptable behavior and matches how date-based UIs work.

---

## Testing Checklist

### Accordion Functionality
- [ ] Last 7 Days always expanded, cannot be collapsed
- [ ] Pinned always visible at top, cannot be collapsed
- [ ] This Month collapsed by default, click to expand
- [ ] Last Month / older months collapsed by default
- [ ] Conversation counts correct in each header
- [ ] Smooth expand/collapse animation
- [ ] Empty Last 7 Days shows "No recent conversations" message
- [ ] Empty months are hidden (not rendered)
- [ ] Pinned conversations do NOT appear in month groups (no duplicates)

### State Persistence
- [ ] Expand a section → reload app → section still expanded
- [ ] Collapse a section → reload app → section still collapsed
- [ ] Accordion state survives across sessions (localStorage via Zustand persist)
- [ ] New month groups start collapsed (default) even if adjacent months are expanded

### Pagination Integration
- [ ] Load More button appears at bottom of list
- [ ] Loading more conversations → new ones appear in correct month groups
- [ ] Newly loaded month groups start collapsed
- [ ] Load More works whether accordion sections are expanded or collapsed

### Search Integration
- [ ] Searching → accordion replaced with flat list
- [ ] Clear search → accordion restored with correct expand/collapse state
- [ ] Search results don't break accordion state

### Migration from Old Grouping
- [ ] Old "Today, Yesterday, Last 7 days, Last 30 days, Older" groups no longer render
- [ ] Conversations previously in "Today" now appear in "Last 7 Days"
- [ ] Conversations previously in "Last 30 days" now appear in correct month
- [ ] Pinned conversations now render FIRST (fixes existing ordering bug)

### Edge Cases
- [ ] Only pinned conversations (no month groups)
- [ ] No conversations at all (empty state)
- [ ] 50+ conversations in Last 7 Days
- [ ] Conversations spanning 12+ months
- [ ] Pin a conversation from a month group → moves to pinned section
- [ ] Unpin a conversation → appears in correct month group
- [ ] Delete last conversation in a month → section disappears

### Performance
- [ ] `groupConversationsByTime` memoized with `useMemo` (not recomputed on every render)
- [ ] 200+ conversations render smoothly
- [ ] Accordion expand/collapse is instant (no lag)
- [ ] Sidebar scroll performance unchanged

---

## Success Criteria

- [ ] Conversations organized into collapsible time-based groups
- [ ] Pinned → Last 7 Days → Monthly groups rendering order (fixes existing bug)
- [ ] Last 7 Days always expanded; all other sections collapsed by default
- [ ] Accordion state persisted across sessions
- [ ] Smooth animations on expand/collapse
- [ ] Load More works within accordion layout
- [ ] Search bypasses accordion (flat list)
- [ ] No regression in pin/delete/edit/export functionality
- [ ] Keyboard accessible (tab to headers, enter to toggle)

---

## Files Changed Summary

| File | Action | Description |
|------|--------|-------------|
| `src/types.ts` | Modify | Add `AccordionState`, `MonthGroup` types |
| `src/utils/monthGrouping.ts` | **Create** | New month-based grouping logic |
| `src/components/AccordionSection.tsx` | **Create** | New collapsible section component |
| `src/components/AccordionSection.css` | **Create** | Accordion styles |
| `src/components/ConversationList.tsx` | **Major rewrite** | Replace 6-group rendering with accordion |
| `src/store/conversationStore.ts` | Modify | Add `accordionState`, toggle action, persist config |
| `src/App.tsx` | Modify | Pass accordion props to ConversationList |
| `src/utils/dateGrouping.ts` | **Delete** (after migration) | Replaced by monthGrouping.ts |
| `src/components/ConversationGroup.tsx` | **Deprecate** | May keep for search results, or remove |

---

## Related Tickets

- `CONVERSATION-LIMIT-001.md` — Quick fix to increase limit to 100 (prerequisite)
- `CONVERSATION-PAGINATION-001.md` — Load More button and pagination state (prerequisite for Load More within accordion)
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-STATE-CONSISTENCY-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
