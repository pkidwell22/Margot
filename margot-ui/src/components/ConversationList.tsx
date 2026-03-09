import {
  DndContext,
  DragEndEvent,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
} from 'react';
import { GroupedVirtuoso, GroupedVirtuosoHandle } from 'react-virtuoso';
import { AccordionState, Conversation, MonthGroup } from '../types';
import { useRovingFocus } from '../hooks/useRovingFocus';
import { groupConversationsByTime } from '../utils/monthGrouping';
import { ConversationItem } from './ConversationItem';
import { ConversationEmptyState } from './ConversationEmptyState';

export interface ConversationListProps {
  conversations: Conversation[];
  currentId: string | null;
  recordingConversationId?: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onPin: (id: string) => void;
  onEdit: (id: string) => void;
  onExport?: (id: string) => void;
  loading: boolean;
  error?: Error | null;
  onRetry?: () => void;
  isSearching?: boolean;
  hasMore?: boolean;
  isLoadingMore?: boolean;
  onLoadMore?: () => Promise<void> | void;
  accordionState?: AccordionState;
  onToggleAccordion?: (key: string) => void;
  onReorderPinned?: (orderedIds: string[]) => void;
  scrollParent?: HTMLElement | null;
  navSlot?: React.ReactNode;
  headerSlot?: React.ReactNode;
}

export interface ConversationListHandle {
  focusActiveEntry: () => void;
}

type GroupRow =
  | {
      type: 'conversation';
      conversation: Conversation;
      focusIndex: number;
      groupKey: string;
    }
  | {
      type: 'empty';
      key: string;
      message: string;
    }
  | {
      type: 'collapsed-placeholder';
      key: string;
    };

interface RenderGroup {
  key: string;
  title: string;
  count: number;
  conversationIds: string[];
  isAlwaysExpanded: boolean;
  isExpanded: boolean;
  accentColor?: string;
  rows: GroupRow[];
  headerFocusIndex: number;
}

type FocusableEntry =
  | {
      type: 'header';
      key: string;
      groupIndex: number;
      isCollapsible: boolean;
      isExpanded: boolean;
    }
  | {
      type: 'conversation';
      conversationId: string;
      groupIndex: number;
      itemIndex: number;
    };

interface ReorderMeta {
  canMoveUp: boolean;
  canMoveDown: boolean;
  onMoveUp: () => void;
  onMoveDown: () => void;
}

interface DragHandleMeta {
  showDragHandle: boolean;
  dragHandleProps?: React.HTMLAttributes<HTMLButtonElement>;
  isDragging?: boolean;
}

interface SortablePinnedConversationProps {
  conversation: Conversation;
  entryFocusIndex: number;
  reorderMeta: ReorderMeta;
  canDrag: boolean;
  renderConversationItem: (
    conversation: Conversation,
    entryFocusIndex: number,
    reorderMeta?: ReorderMeta,
    dragMeta?: DragHandleMeta
  ) => React.ReactNode;
}

function SortablePinnedConversation({
  conversation,
  entryFocusIndex,
  reorderMeta,
  canDrag,
  renderConversationItem,
}: SortablePinnedConversationProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({
    id: conversation.id,
    disabled: !canDrag,
  });

  const style: React.CSSProperties = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  const dragHandleProps = canDrag
    ? ({ ...attributes, ...listeners } as React.HTMLAttributes<HTMLButtonElement>)
    : undefined;

  return (
    <div ref={setNodeRef} style={style} className="conversation-sortable-row">
      {renderConversationItem(conversation, entryFocusIndex, reorderMeta, {
        showDragHandle: canDrag,
        dragHandleProps,
        isDragging,
      })}
    </div>
  );
}

export const ConversationList = forwardRef<ConversationListHandle, ConversationListProps>(function ConversationList({
  conversations,
  currentId,
  recordingConversationId,
  onSelect,
  onDelete,
  onPin,
  onEdit,
  onExport,
  loading,
  error,
  onRetry,
  isSearching = false,
  hasMore = false,
  isLoadingMore = false,
  onLoadMore,
  accordionState = {},
  onToggleAccordion,
  onReorderPinned,
  scrollParent,
  navSlot,
  headerSlot,
}: ConversationListProps, ref) {
  const listContainerRef = useRef<HTMLDivElement>(null);
  const virtuosoRef = useRef<GroupedVirtuosoHandle | null>(null);
  const formatAccordionTitle = (title: string) => {
    return title.replace(/[A-Z][A-Z0-9-]*/g, (word) => {
      if (/^\d+$/.test(word)) {
        return word;
      }

      const lower = word.toLowerCase();
      return lower.charAt(0).toUpperCase() + lower.slice(1);
    });
  };

  const renderConversationItem = (
    conversation: Conversation,
    entryFocusIndex: number,
    reorderMeta?: ReorderMeta,
    dragMeta?: DragHandleMeta
  ) => (
    <ConversationItem
      key={conversation.id}
      conversation={conversation}
      isSelected={conversation.id === currentId}
      isRecording={conversation.id === recordingConversationId}
      onSelect={() => onSelect(conversation.id)}
      onDelete={() => onDelete(conversation.id)}
      onPin={() => onPin(conversation.id)}
      onEdit={() => onEdit(conversation.id)}
      onExport={onExport ? () => onExport(conversation.id) : undefined}
      tabIndex={focusIndex === entryFocusIndex ? 0 : -1}
      focusIndex={entryFocusIndex}
      onFocus={() => setFocusIndex(entryFocusIndex)}
      canMoveUp={reorderMeta?.canMoveUp}
      canMoveDown={reorderMeta?.canMoveDown}
      onMoveUp={reorderMeta?.onMoveUp}
      onMoveDown={reorderMeta?.onMoveDown}
      showDragHandle={dragMeta?.showDragHandle}
      dragHandleProps={dragMeta?.dragHandleProps}
      isDragging={dragMeta?.isDragging}
    />
  );

  const resolveExpandedState = (group: MonthGroup): boolean => {
    if (group.isAlwaysExpanded) {
      return true;
    }

    return accordionState[group.key] ?? group.defaultExpanded;
  };

  const grouped = useMemo(
    () => groupConversationsByTime(conversations),
    [conversations]
  );

  const shouldRenderLast7DaysSection = grouped.last7Days.conversations.length > 0;

  const groupedModel = useMemo(() => {
    let nextFocusIndex = 0;
    const focusableEntries: FocusableEntry[] = [];
    const groups: RenderGroup[] = [];

    const resolveSectionExpanded = (key: string, defaultExpanded = true): boolean => {
      return accordionState[key] ?? defaultExpanded;
    };

    const pushGroup = ({
      key,
      title,
      count,
      isAlwaysExpanded,
      isExpanded,
      accentColor,
      conversations: groupConversations,
      emptyMessage,
    }: {
      key: string;
      title: string;
      count: number;
      isAlwaysExpanded: boolean;
      isExpanded: boolean;
      accentColor?: string;
      conversations: Conversation[];
      emptyMessage?: string;
    }) => {
      const groupIndex = groups.length;
      const headerFocusIndex = nextFocusIndex;
      nextFocusIndex += 1;

      focusableEntries.push({
        type: 'header',
        key,
        groupIndex,
        isCollapsible: !isAlwaysExpanded,
        isExpanded,
      });

      const rows: GroupRow[] = [];

      if (isExpanded) {
        if (groupConversations.length > 0) {
          groupConversations.forEach((conversation, itemIndex) => {
            const focusIndex = nextFocusIndex;
            nextFocusIndex += 1;

            rows.push({
              type: 'conversation',
              conversation,
              focusIndex,
              groupKey: key,
            });

            focusableEntries.push({
              type: 'conversation',
              conversationId: conversation.id,
              groupIndex,
              itemIndex,
            });
          });
        } else if (emptyMessage) {
          rows.push({ type: 'empty', key: `${key}-empty`, message: emptyMessage });
        }
      }
      // Collapsed groups have 0 rows — Virtuoso renders only the group header

      groups.push({
        key,
        title,
        count,
        conversationIds: groupConversations.map((conversation) => conversation.id),
        isAlwaysExpanded,
        isExpanded,
        accentColor,
        rows,
        headerFocusIndex,
      });
    };

    if (grouped.pinned.length > 0) {
      pushGroup({
        key: 'pinned',
        title: 'Pinned',
        count: grouped.pinned.length,
        isAlwaysExpanded: false,
        isExpanded: resolveSectionExpanded('pinned', true),
        accentColor: '#22c55e',
        conversations: grouped.pinned,
      });
    }

    if (grouped.today.conversations.length > 0) {
      pushGroup({
        key: grouped.today.key,
        title: grouped.today.label,
        count: grouped.today.conversations.length,
        isAlwaysExpanded: false,
        isExpanded: resolveSectionExpanded(grouped.today.key, true),
        accentColor: '#22c55e',
        conversations: grouped.today.conversations,
      });
    }

    if (grouped.yesterday.conversations.length > 0) {
      pushGroup({
        key: grouped.yesterday.key,
        title: grouped.yesterday.label,
        count: grouped.yesterday.conversations.length,
        isAlwaysExpanded: false,
        isExpanded: resolveSectionExpanded(grouped.yesterday.key, true),
        accentColor: '#22c55e',
        conversations: grouped.yesterday.conversations,
      });
    }

    if (shouldRenderLast7DaysSection) {
      pushGroup({
        key: grouped.last7Days.key,
        title: grouped.last7Days.label,
        count: grouped.last7Days.conversations.length,
        isAlwaysExpanded: false,
        isExpanded: resolveSectionExpanded(grouped.last7Days.key, true),
        accentColor: '#22c55e',
        conversations: grouped.last7Days.conversations,
      });
    }

    grouped.monthGroups.forEach((group) => {
      const isExpanded = resolveExpandedState(group);
      pushGroup({
        key: group.key,
        title: group.label,
        count: group.conversations.length,
        isAlwaysExpanded: false,
        isExpanded,
        conversations: group.conversations,
      });
    });

    return {
      groups,
      groupCounts: groups.map((group) => group.rows.length),
      focusableEntries,
    };
  }, [grouped, shouldRenderLast7DaysSection, accordionState]);

  const pinnedConversationIds = useMemo(
    () => grouped.pinned.map((conversation) => conversation.id),
    [grouped.pinned]
  );

  const pinnedPositionById = useMemo(
    () => new Map(pinnedConversationIds.map((conversationId, index) => [conversationId, index])),
    [pinnedConversationIds]
  );

  const handlePinnedReorder = useCallback(
    (fromIndex: number, toIndex: number) => {
      if (!onReorderPinned || fromIndex === toIndex) {
        return;
      }

      if (
        fromIndex < 0 ||
        toIndex < 0 ||
        fromIndex >= pinnedConversationIds.length ||
        toIndex >= pinnedConversationIds.length
      ) {
        return;
      }

      const nextPinnedOrder = [...pinnedConversationIds];
      const [movedId] = nextPinnedOrder.splice(fromIndex, 1);
      nextPinnedOrder.splice(toIndex, 0, movedId);
      onReorderPinned(nextPinnedOrder);
    },
    [onReorderPinned, pinnedConversationIds]
  );

  const canDragPinnedConversations = Boolean(onReorderPinned) && pinnedConversationIds.length > 1;

  const dragSensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 6,
      },
    })
  );

  const handlePinnedDragEnd = useCallback(
    (event: DragEndEvent) => {
      if (!onReorderPinned) {
        return;
      }

      const { active, over } = event;
      if (!over || active.id === over.id) {
        return;
      }

      const previousIndex = pinnedConversationIds.indexOf(String(active.id));
      const nextIndex = pinnedConversationIds.indexOf(String(over.id));
      if (previousIndex < 0 || nextIndex < 0) {
        return;
      }

      onReorderPinned(arrayMove(pinnedConversationIds, previousIndex, nextIndex));
    },
    [onReorderPinned, pinnedConversationIds]
  );

  const searchFocusableEntries = useMemo<FocusableEntry[]>(
    () =>
      conversations.map((conversation, index) => ({
        type: 'conversation',
        conversationId: conversation.id,
        groupIndex: 0,
        itemIndex: index,
      })),
    [conversations]
  );

  const activeFocusableEntries = isSearching
    ? searchFocusableEntries
    : groupedModel.focusableEntries;

  const {
    focusIndex,
    setFocusIndex,
    moveNext,
    movePrevious,
    moveFirst,
    moveLast,
  } = useRovingFocus(activeFocusableEntries.length, 0);

  const focusElementByIndex = useCallback((targetIndex: number, attempt = 0) => {
    const element = listContainerRef.current?.querySelector<HTMLElement>(
      `[data-focus-index="${targetIndex}"]`
    );

    if (element) {
      element.focus();
      return;
    }

    if (attempt >= 8) {
      return;
    }

    window.setTimeout(() => {
      focusElementByIndex(targetIndex, attempt + 1);
    }, 25);
  }, []);

  const resolvePreferredFocusIndex = useCallback(() => {
    if (activeFocusableEntries.length === 0) {
      return -1;
    }

    if (currentId) {
      const selectedEntryIndex = activeFocusableEntries.findIndex(
        (entry) => entry.type === 'conversation' && entry.conversationId === currentId
      );
      if (selectedEntryIndex >= 0) {
        return selectedEntryIndex;
      }
    }

    if (focusIndex >= 0 && focusIndex < activeFocusableEntries.length) {
      return focusIndex;
    }

    return 0;
  }, [activeFocusableEntries, currentId, focusIndex]);

  useImperativeHandle(
    ref,
    () => ({
      focusActiveEntry: () => {
        const targetIndex = resolvePreferredFocusIndex();
        if (targetIndex < 0) {
          return;
        }

        setFocusIndex(targetIndex);
        focusElementByIndex(targetIndex);
      },
    }),
    [resolvePreferredFocusIndex, setFocusIndex, focusElementByIndex]
  );

  const toggleAccordionByFocusEntry = useCallback(
    (entry: FocusableEntry, expand?: boolean) => {
      if (entry.type !== 'header' || !entry.isCollapsible) {
        return;
      }

      if (typeof expand === 'boolean') {
        if (expand && entry.isExpanded) {
          return;
        }

        if (!expand && !entry.isExpanded) {
          return;
        }
      }

      onToggleAccordion?.(entry.key);
    },
    [onToggleAccordion]
  );

  const activeFocusableEntriesRef = useRef(activeFocusableEntries);
  activeFocusableEntriesRef.current = activeFocusableEntries;

  useEffect(() => {
    if (!currentId) {
      return;
    }

    const selectedEntryIndex = activeFocusableEntriesRef.current.findIndex(
      (entry) => entry.type === 'conversation' && entry.conversationId === currentId
    );

    if (selectedEntryIndex >= 0) {
      setFocusIndex(selectedEntryIndex);
    }
  }, [currentId, setFocusIndex]);

  // Scroll-to-focus is opt-in: set this ref to true before changing focusIndex
  // to request a scroll. Prevents unwanted jumps from accordion toggles, re-renders, etc.
  const scrollOnNextFocusRef = useRef(false);

  useEffect(() => {
    if (focusIndex < 0 || focusIndex >= activeFocusableEntries.length) {
      return;
    }

    if (!scrollOnNextFocusRef.current) {
      return;
    }
    scrollOnNextFocusRef.current = false;

    const entry = activeFocusableEntries[focusIndex];

    if (!isSearching) {
      if (entry.type === 'header') {
        virtuosoRef.current?.scrollToIndex({
          groupIndex: entry.groupIndex,
          index: 0,
          align: 'start',
          behavior: 'auto',
        });
      } else {
        virtuosoRef.current?.scrollToIndex({
          groupIndex: entry.groupIndex,
          index: entry.itemIndex,
          align: 'center',
          behavior: 'auto',
        });
      }
    }

    focusElementByIndex(focusIndex);
  }, [focusIndex, activeFocusableEntries, isSearching, focusElementByIndex]);

  const handleListKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const target = event.target as HTMLElement;
    const focusableTarget = target.closest<HTMLElement>('[data-focus-index]');

    if (!focusableTarget) {
      return;
    }

    if (target.closest('.conversation-menu')) {
      return;
    }

    const rawFocusIndex = focusableTarget.dataset.focusIndex;
    if (!rawFocusIndex) {
      return;
    }

    const currentFocusIndex = Number(rawFocusIndex);
    if (!Number.isInteger(currentFocusIndex)) {
      return;
    }

    if (currentFocusIndex !== focusIndex) {
      setFocusIndex(currentFocusIndex);
    }

    const focusedEntry = activeFocusableEntries[currentFocusIndex];
    if (!focusedEntry) {
      return;
    }

    if (event.key === 'ArrowDown') {
      event.preventDefault();
      scrollOnNextFocusRef.current = true;
      moveNext();
      return;
    }

    if (event.key === 'ArrowUp') {
      event.preventDefault();
      scrollOnNextFocusRef.current = true;
      movePrevious();
      return;
    }

    if (event.key === 'Home') {
      event.preventDefault();
      scrollOnNextFocusRef.current = true;
      moveFirst();
      return;
    }

    if (event.key === 'End') {
      event.preventDefault();
      scrollOnNextFocusRef.current = true;
      moveLast();
      return;
    }

    if (focusedEntry.type === 'header') {
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        toggleAccordionByFocusEntry(focusedEntry, true);
        return;
      }

      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        toggleAccordionByFocusEntry(focusedEntry, false);
        return;
      }

      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        toggleAccordionByFocusEntry(focusedEntry);
      }
    }
  };

  let listContent: React.ReactNode;

  if (loading) {
    listContent = (
      <div className="conversation-list-loading" role="status" aria-label="Loading conversations">
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="conversation-skeleton">
            <div className="conversation-skeleton-title" />
            <div className="conversation-skeleton-preview" />
            <div className="conversation-skeleton-meta" />
          </div>
        ))}
      </div>
    );
  } else if (error && conversations.length === 0) {
    listContent = (
      <ConversationEmptyState
        type="error"
        error={error}
        action={
          onRetry
            ? {
                label: 'Try Again',
                onClick: onRetry,
              }
            : undefined
        }
      />
    );
  } else if (conversations.length === 0) {
    listContent = (
      <ConversationEmptyState
        type={isSearching ? 'no-results' : 'no-conversations'}
      />
    );
  } else if (isSearching) {
    listContent = conversations.map((conversation, index) =>
      renderConversationItem(conversation, index)
    );
  } else {
    listContent = (
      <DndContext
        sensors={dragSensors}
        collisionDetection={closestCenter}
        onDragEnd={handlePinnedDragEnd}
      >
        <SortableContext
          items={pinnedConversationIds}
          strategy={verticalListSortingStrategy}
        >
          <GroupedVirtuoso
            ref={virtuosoRef}
            groupCounts={groupedModel.groupCounts}
            customScrollParent={scrollParent ?? undefined}
            overscan={240}
            increaseViewportBy={{ top: 320, bottom: 320 }}
            scrollSeekConfiguration={{
              enter: (velocity) => Math.abs(velocity) > 500,
              exit: (velocity) => Math.abs(velocity) < 60,
            }}
            groupContent={(groupIndex) => {
              const group = groupedModel.groups[groupIndex];
              const isHeaderFocused = focusIndex === group.headerFocusIndex;
              return (
                <div className="accordion-header-row">
                  <button
                    type="button"
                    className={`accordion-header ${group.isAlwaysExpanded ? 'accordion-header-static' : ''}`}
                    onClick={() => {
                      setFocusIndex(group.headerFocusIndex);
                      if (!group.isAlwaysExpanded) {
                        onToggleAccordion?.(group.key);
                      }
                    }}
                    onFocus={() => setFocusIndex(group.headerFocusIndex)}
                    tabIndex={isHeaderFocused ? 0 : -1}
                    data-focus-index={group.headerFocusIndex}
                    aria-expanded={group.isExpanded}
                    aria-disabled={group.isAlwaysExpanded}
                    style={group.accentColor ? { borderLeftColor: group.accentColor } : undefined}
                  >
                    <span className="accordion-title">{formatAccordionTitle(group.title)}</span>
                    <span className="accordion-count">{group.count}</span>
                  </button>

                </div>
              );
            }}
            itemContent={(itemIndex, groupIndex) => {
              const row = groupedModel.groups[groupIndex]?.rows[itemIndex];
              if (!row) {
                return null;
              }

              if (row.type === 'conversation') {
                const pinnedPosition =
                  !isSearching && row.groupKey === 'pinned'
                    ? pinnedPositionById.get(row.conversation.id)
                    : undefined;

                const reorderMeta =
                  pinnedPosition === undefined
                    ? undefined
                    : {
                        canMoveUp: pinnedPosition > 0,
                        canMoveDown: pinnedPosition < pinnedConversationIds.length - 1,
                        onMoveUp: () => handlePinnedReorder(pinnedPosition, pinnedPosition - 1),
                        onMoveDown: () => handlePinnedReorder(pinnedPosition, pinnedPosition + 1),
                      };

                if (reorderMeta && row.groupKey === 'pinned') {
                  return (
                    <SortablePinnedConversation
                      conversation={row.conversation}
                      entryFocusIndex={row.focusIndex}
                      reorderMeta={reorderMeta}
                      canDrag={canDragPinnedConversations}
                      renderConversationItem={renderConversationItem}
                    />
                  );
                }

                return renderConversationItem(
                  row.conversation,
                  row.focusIndex,
                  reorderMeta
                );
              }

              if (row.type === 'empty') {
                return <div className="accordion-empty-state">{row.message}</div>;
              }

              return null;
            }}
            components={{
              ScrollSeekPlaceholder: () => (
                <div className="conversation-virtual-placeholder" aria-hidden="true" />
              ),
              Footer: () =>
                hasMore && onLoadMore ? (
                  <div className="load-more-container">
                    <button
                      className="load-more-button"
                      type="button"
                      onClick={onLoadMore}
                      disabled={isLoadingMore}
                      aria-label="Load older conversations"
                    >
                      {isLoadingMore ? (
                        <>
                          <span className="load-more-spinner" aria-hidden="true" />
                          Loading...
                        </>
                      ) : (
                        'Load More History'
                      )}
                    </button>
                  </div>
                ) : null,
            }}
          />
        </SortableContext>
      </DndContext>
    );
  }

  return (
    <div
      ref={listContainerRef}
      className={`conversation-list ${isSearching ? 'conversation-list-search-results' : ''}`}
      onKeyDown={handleListKeyDown}
    >
      {navSlot}

      {headerSlot}

      {listContent}
    </div>
  );
});
