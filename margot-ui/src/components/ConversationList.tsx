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
  useState,
} from 'react';
import { GroupedVirtuoso, GroupedVirtuosoHandle } from 'react-virtuoso';
import { AccordionState, Conversation, MonthGroup } from '../types';
import { useRovingFocus } from '../hooks/useRovingFocus';
import { groupConversationsByTime } from '../utils/monthGrouping';
import { ConversationItem } from './ConversationItem';
import { ConversationEmptyState } from './ConversationEmptyState';

function formatMonthKey(monthKey: string): string {
  const [yearText, monthText] = monthKey.split('-');
  const year = Number(yearText);
  const month = Number(monthText);

  if (!Number.isInteger(year) || !Number.isInteger(month) || month < 1 || month > 12) {
    return monthKey;
  }

  return new Date(year, month - 1, 1).toLocaleDateString('en-US', {
    month: 'long',
    year: 'numeric',
  });
}

function isValidMonthKey(monthKey: string): boolean {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(monthKey);
}

export interface ConversationListProps {
  conversations: Conversation[];
  currentId: string | null;
  isSelectMode?: boolean;
  selectedConversationIds?: string[];
  recordingConversationId?: string | null;
  onSelect: (id: string) => void;
  onToggleSelectConversation?: (
    id: string,
    orderedConversationIds: string[],
    options?: { shiftKey?: boolean }
  ) => void;
  onToggleSelectGroup?: (ids: string[]) => void;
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

function JumpToMonthDropdown({
  value,
  options,
  hasOptions,
  disabled,
  onChange,
}: {
  value: string;
  options: { key: string; label: string; count: number }[];
  hasOptions: boolean;
  disabled: boolean;
  onChange: (e: { target: { value: string } }) => void;
}) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [isOpen]);

  const selectedLabel = options.find((o) => o.key === value);

  return (
    <div className="jump-month-dropdown" ref={dropdownRef}>
      <button
        type="button"
        className="jump-month-dropdown-toggle"
        onClick={() => !disabled && setIsOpen(!isOpen)}
        disabled={disabled}
      >
        <span>{selectedLabel ? `${selectedLabel.label} (${selectedLabel.count})` : (hasOptions ? 'Jump to month' : 'No loaded months yet')}</span>
        <svg width="10" height="10" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {isOpen && (
        <div className="jump-month-dropdown-menu">
          {options.map((option) => (
            <button
              key={option.key}
              type="button"
              className={`jump-month-dropdown-item ${option.key === value ? 'active' : ''}`}
              onClick={() => {
                onChange({ target: { value: option.key } });
                setIsOpen(false);
              }}
            >
              {option.label} ({option.count})
            </button>
          ))}
          {options.length === 0 && (
            <div className="jump-month-dropdown-item" style={{ opacity: 0.5 }}>No months loaded</div>
          )}
        </div>
      )}
    </div>
  );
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
  isSelectMode = false,
  selectedConversationIds = [],
  recordingConversationId,
  onSelect,
  onToggleSelectConversation,
  onToggleSelectGroup,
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
  const jumpPaginationInFlightRef = useRef(false);
  const jumpPaginationAttemptsRef = useRef(0);
  const jumpPaginationCompletedLoadsRef = useRef(0);
  const jumpPaginationObservedLoadsRef = useRef(0);
  const jumpPaginationStallCountRef = useRef(0);
  const jumpPaginationSnapshotRef = useRef<{ monthCount: number; conversationCount: number } | null>(
    null
  );
  const [jumpMonthValue, setJumpMonthValue] = useState('');
  const [pendingJumpMonthKey, setPendingJumpMonthKey] = useState<string | null>(null);
  const [jumpToDateStatus, setJumpToDateStatus] = useState<{
    tone: 'info' | 'warning' | 'error';
    message: string;
  } | null>(null);
  const selectedConversationIdSet = useMemo(
    () => new Set(selectedConversationIds),
    [selectedConversationIds]
  );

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
      isSelectMode={isSelectMode}
      isChecked={selectedConversationIdSet.has(conversation.id)}
      isRecording={conversation.id === recordingConversationId}
      onSelect={() => onSelect(conversation.id)}
      onToggleSelect={(shiftKey) =>
        onToggleSelectConversation?.(
          conversation.id,
          orderedSelectableConversationIds,
          { shiftKey }
        )
      }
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
      showDragHandle={!isSelectMode && dragMeta?.showDragHandle}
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

  const loadedMonthJumpOptions = useMemo(
    () =>
      grouped.monthGroups.map((group) => ({
        key: group.key,
        label: group.label,
        count: group.conversations.length,
      })),
    [grouped.monthGroups]
  );

  const loadedMonthKeySet = useMemo(
    () => new Set(grouped.monthGroups.map((group) => group.key)),
    [grouped.monthGroups]
  );

  const shouldRenderLast7DaysSection =
    grouped.last7Days.conversations.length > 0 || grouped.monthGroups.length > 0;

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

    if (shouldRenderLast7DaysSection) {
      pushGroup({
        key: grouped.last7Days.key,
        title: grouped.last7Days.label,
        count: grouped.last7Days.conversations.length,
        isAlwaysExpanded: false,
        isExpanded: resolveSectionExpanded(grouped.last7Days.key, true),
        accentColor: '#22c55e',
        conversations: grouped.last7Days.conversations,
        emptyMessage: 'No conversations in the last 7 days',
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

  const orderedSelectableConversationIds = useMemo(() => {
    if (isSearching) {
      return conversations.map((conversation) => conversation.id);
    }

    const orderedIds: string[] = [];
    groupedModel.groups.forEach((group) => {
      group.rows.forEach((row) => {
        if (row.type === 'conversation') {
          orderedIds.push(row.conversation.id);
        }
      });
    });

    return orderedIds;
  }, [isSearching, conversations, groupedModel]);

  const pinnedConversationIds = useMemo(
    () => grouped.pinned.map((conversation) => conversation.id),
    [grouped.pinned]
  );

  const groupJumpMetaByKey = useMemo(
    () =>
      new Map(
        groupedModel.groups.map((group, groupIndex) => [
          group.key,
          {
            groupIndex,
            headerFocusIndex: group.headerFocusIndex,
            isExpanded: group.isExpanded,
            isCollapsible: !group.isAlwaysExpanded,
          },
        ])
      ),
    [groupedModel.groups]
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
  const canDragPinnedConversationsInView = !isSelectMode && canDragPinnedConversations;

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

  const focusAndScrollToGroupHeader = useCallback(
    (groupKey: string, behavior: 'auto' | 'smooth' = 'auto') => {
      const targetGroup = groupJumpMetaByKey.get(groupKey);
      if (!targetGroup) {
        return;
      }

      virtuosoRef.current?.scrollToIndex({
        groupIndex: targetGroup.groupIndex,
        index: 0,
        align: 'start',
        behavior,
      });

      setFocusIndex(targetGroup.headerFocusIndex);
      focusElementByIndex(targetGroup.headerFocusIndex);
    },
    [focusElementByIndex, groupJumpMetaByKey, setFocusIndex]
  );

  const jumpToGroup = useCallback(
    (groupKey: string): boolean => {
      const targetGroup = groupJumpMetaByKey.get(groupKey);
      if (!targetGroup) {
        return false;
      }

      if (targetGroup.isCollapsible && !targetGroup.isExpanded) {
        onToggleAccordion?.(groupKey);
      }

      focusAndScrollToGroupHeader(groupKey);
      return true;
    },
    [focusAndScrollToGroupHeader, groupJumpMetaByKey, onToggleAccordion]
  );

  const handleJumpToMonthChange = (event: React.ChangeEvent<HTMLSelectElement>) => {
    const targetMonthKey = event.target.value;
    setJumpMonthValue(targetMonthKey);
    setJumpToDateStatus(null);

    if (!targetMonthKey) {
      return;
    }

    if (!jumpToGroup(targetMonthKey)) {
      setJumpToDateStatus({
        tone: 'warning',
        message: `${formatMonthKey(targetMonthKey)} is not currently loaded.`,
      });
      setJumpMonthValue('');
      return;
    }

    setJumpMonthValue('');
  };

  const targetMonthInputRef = useRef<HTMLInputElement>(null);

  const handleLoadAndJumpToMonth = () => {
    if (pendingJumpMonthKey) {
      return;
    }

    const normalizedMonth = targetMonthInputRef.current?.value ?? '';
    if (!normalizedMonth) {
      setJumpToDateStatus({
        tone: 'warning',
        message: 'Select a month first.',
      });
      return;
    }

    if (!isValidMonthKey(normalizedMonth)) {
      setJumpToDateStatus({
        tone: 'warning',
        message: 'Month format must be YYYY-MM.',
      });
      return;
    }

    setJumpToDateStatus(null);

    if (jumpToGroup(normalizedMonth)) {
      if (targetMonthInputRef.current) targetMonthInputRef.current.value = '';
      setPendingJumpMonthKey(null);
      jumpPaginationAttemptsRef.current = 0;
      return;
    }

    if (!onLoadMore || !hasMore) {
      setPendingJumpMonthKey(null);
      setJumpToDateStatus({
        tone: 'warning',
        message: `${formatMonthKey(normalizedMonth)} is outside loaded history and no older pages remain.`,
      });
      return;
    }

    jumpPaginationAttemptsRef.current = 0;
    jumpPaginationCompletedLoadsRef.current = 0;
    jumpPaginationObservedLoadsRef.current = 0;
    jumpPaginationStallCountRef.current = 0;
    jumpPaginationSnapshotRef.current = {
      monthCount: loadedMonthJumpOptions.length,
      conversationCount: conversations.length,
    };
    setPendingJumpMonthKey(normalizedMonth);
    setJumpToDateStatus({
      tone: 'info',
      message: `Loading older history for ${formatMonthKey(normalizedMonth)}...`,
    });
  };

  const handleCancelPendingJump = () => {
    if (!pendingJumpMonthKey) {
      return;
    }

    setPendingJumpMonthKey(null);
    jumpPaginationAttemptsRef.current = 0;
    jumpPaginationCompletedLoadsRef.current = 0;
    jumpPaginationObservedLoadsRef.current = 0;
    jumpPaginationStallCountRef.current = 0;
    jumpPaginationSnapshotRef.current = null;
    setJumpToDateStatus({
      tone: 'warning',
      message: `Canceled jump to ${formatMonthKey(pendingJumpMonthKey)}.`,
    });
  };

  useEffect(() => {
    if (!pendingJumpMonthKey) {
      jumpPaginationAttemptsRef.current = 0;
      jumpPaginationCompletedLoadsRef.current = 0;
      jumpPaginationObservedLoadsRef.current = 0;
      jumpPaginationStallCountRef.current = 0;
      jumpPaginationSnapshotRef.current = null;
      return;
    }

    if (isSearching) {
      setPendingJumpMonthKey(null);
      setJumpToDateStatus(null);
      return;
    }

    if (loadedMonthKeySet.has(pendingJumpMonthKey)) {
      const didJump = jumpToGroup(pendingJumpMonthKey);

      setPendingJumpMonthKey(null);
      if (targetMonthInputRef.current) targetMonthInputRef.current.value = '';
      jumpPaginationAttemptsRef.current = 0;

      if (!didJump) {
        setJumpToDateStatus({
          tone: 'error',
          message: `Found ${formatMonthKey(pendingJumpMonthKey)} but failed to navigate to it.`,
        });
      } else {
        setJumpToDateStatus(null);
      }

      return;
    }

    if (jumpPaginationCompletedLoadsRef.current > jumpPaginationObservedLoadsRef.current) {
      const previousSnapshot = jumpPaginationSnapshotRef.current;
      const currentSnapshot = {
        monthCount: loadedMonthJumpOptions.length,
        conversationCount: conversations.length,
      };

      const addedHistory = previousSnapshot
        ? currentSnapshot.monthCount > previousSnapshot.monthCount ||
          currentSnapshot.conversationCount > previousSnapshot.conversationCount
        : true;

      jumpPaginationObservedLoadsRef.current = jumpPaginationCompletedLoadsRef.current;
      jumpPaginationSnapshotRef.current = currentSnapshot;

      if (!addedHistory) {
        jumpPaginationStallCountRef.current += 1;

        if (jumpPaginationStallCountRef.current >= 3) {
          setPendingJumpMonthKey(null);
          jumpPaginationAttemptsRef.current = 0;
          setJumpToDateStatus({
            tone: 'warning',
            message:
              'Older pages loaded but no additional history was returned. Stopped jump to avoid looping.',
          });
          return;
        }
      } else {
        jumpPaginationStallCountRef.current = 0;
      }
    }

    if (!onLoadMore || !hasMore) {
      setPendingJumpMonthKey(null);
      jumpPaginationAttemptsRef.current = 0;
      setJumpToDateStatus({
        tone: 'warning',
        message: `${formatMonthKey(pendingJumpMonthKey)} was not found before reaching the end of history.`,
      });
      return;
    }

    if (isLoadingMore || jumpPaginationInFlightRef.current) {
      return;
    }

    if (jumpPaginationAttemptsRef.current >= 25) {
      setPendingJumpMonthKey(null);
      jumpPaginationAttemptsRef.current = 0;
      setJumpToDateStatus({
        tone: 'warning',
        message: `Stopped after multiple attempts. ${formatMonthKey(pendingJumpMonthKey)} could not be loaded.`,
      });
      return;
    }

    jumpPaginationAttemptsRef.current += 1;
    jumpPaginationInFlightRef.current = true;

    Promise.resolve(onLoadMore())
      .catch((err) => {
        const errorMessage = err instanceof Error ? err.message : 'Failed to load older history';
        setPendingJumpMonthKey(null);
        setJumpToDateStatus({
          tone: 'error',
          message: errorMessage,
        });
        jumpPaginationAttemptsRef.current = 0;
      })
      .finally(() => {
        jumpPaginationCompletedLoadsRef.current += 1;
        jumpPaginationInFlightRef.current = false;
      });
  }, [
    pendingJumpMonthKey,
    loadedMonthKeySet,
    loadedMonthJumpOptions.length,
    conversations.length,
    hasMore,
    isLoadingMore,
    isSearching,
    jumpToGroup,
    onLoadMore,
  ]);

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

  // Loading state
  if (loading) {
    return (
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
  }

  // Error state
  if (error && conversations.length === 0) {
    return (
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
  }

  // Empty state - different messages for search vs no conversations
  if (conversations.length === 0) {
    return (
      <ConversationEmptyState
        type={isSearching ? 'no-results' : 'no-conversations'}
      />
    );
  }

  if (isSearching) {
    return (
      <div
        ref={listContainerRef}
        className="conversation-list conversation-list-search-results"
        onKeyDown={handleListKeyDown}
      >
        {conversations.map((conversation, index) =>
          renderConversationItem(conversation, index)
        )}
      </div>
    );
  }

  const isJumpPending = Boolean(pendingJumpMonthKey);
  const hasLoadedMonthOptions = loadedMonthJumpOptions.length > 0;
  const shouldShowJumpControls = hasLoadedMonthOptions || hasMore || isJumpPending;
  const disableMonthSelectors = isLoadingMore || isJumpPending;

  return (
    <div
      ref={listContainerRef}
      className="conversation-list"
      onKeyDown={handleListKeyDown}
    >
      {shouldShowJumpControls && (
        <div className="conversation-jump-to-date" onKeyDown={(e) => e.stopPropagation()}>
          <JumpToMonthDropdown
            value={jumpMonthValue}
            options={loadedMonthJumpOptions}
            hasOptions={hasLoadedMonthOptions}
            disabled={disableMonthSelectors || !hasLoadedMonthOptions}
            onChange={handleJumpToMonthChange}
          />

          <div className="conversation-jump-to-date-row">
            <button
              type="button"
              className="conversation-jump-to-date-button"
              onClick={handleLoadAndJumpToMonth}
              disabled={isLoadingMore || isJumpPending}
            >
              {isJumpPending ? 'Loading...' : 'Load & Jump'}
            </button>
            <input
              ref={targetMonthInputRef}
              type="month"
              className="conversation-jump-to-date-input"
              placeholder="Search"
              onKeyDown={(event) => {
                event.stopPropagation();
                if (event.key === 'Enter') {
                  event.preventDefault();
                  handleLoadAndJumpToMonth();
                }
              }}
              aria-label="Choose a month to load and jump"
              disabled={disableMonthSelectors}
            />
            {isJumpPending && (
              <button
                type="button"
                className="conversation-jump-to-date-button conversation-jump-to-date-button-secondary"
                onClick={handleCancelPendingJump}
              >
                Cancel
              </button>
            )}
          </div>

          {jumpToDateStatus && (
            <div
              className={`conversation-jump-to-date-status conversation-jump-to-date-status-${jumpToDateStatus.tone}`}
              role={jumpToDateStatus.tone === 'error' ? 'alert' : 'status'}
              aria-live="polite"
            >
              {jumpToDateStatus.message}
            </div>
          )}
        </div>
      )}

      {navSlot}

      {headerSlot}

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
              const allGroupItemsSelected =
                group.conversationIds.length > 0 &&
                group.conversationIds.every((id) => selectedConversationIdSet.has(id));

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
                    <span
                      className={`accordion-chevron ${group.isExpanded ? 'accordion-chevron-expanded' : ''}`}
                      aria-hidden="true"
                    >
                      <svg width="12" height="12" viewBox="0 0 12 12" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path d="M4 2L8 6L4 10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </span>
                    <span className="accordion-title">{group.title}</span>
                    <span className="accordion-count">{group.count}</span>
                  </button>

                  {isSelectMode && onToggleSelectGroup && group.conversationIds.length > 0 && (
                    <button
                      type="button"
                      className="accordion-group-select-button"
                      onClick={() => onToggleSelectGroup(group.conversationIds)}
                    >
                      {allGroupItemsSelected ? 'Clear Group' : 'Select All'}
                    </button>
                  )}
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

                if (reorderMeta && row.groupKey === 'pinned' && !isSelectMode) {
                  return (
                    <SortablePinnedConversation
                      conversation={row.conversation}
                      entryFocusIndex={row.focusIndex}
                      reorderMeta={reorderMeta}
                      canDrag={canDragPinnedConversationsInView}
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
                      disabled={isLoadingMore || isJumpPending}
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
    </div>
  );
});
