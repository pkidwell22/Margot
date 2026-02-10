import {
  Conversation,
  GroupedConversationsByTime,
  MonthGroup,
} from '../types';

const MONTH_YEAR_FORMATTER = new Intl.DateTimeFormat('en-US', {
  month: 'long',
  year: 'numeric',
});

function getConversationDate(conversation: Conversation): Date {
  return new Date(conversation.last_message_at || conversation.created_at);
}

function sortByRecency(a: Conversation, b: Conversation): number {
  return getConversationDate(b).getTime() - getConversationDate(a).getTime();
}

function sortPinnedConversations(a: Conversation, b: Conversation): number {
  const aOrder = a.pin_order;
  const bOrder = b.pin_order;

  if (aOrder !== null && bOrder !== null && aOrder !== bOrder) {
    return aOrder - bOrder;
  }
  if (aOrder !== null && bOrder === null) {
    return -1;
  }
  if (aOrder === null && bOrder !== null) {
    return 1;
  }

  return sortByRecency(a, b);
}

function toMonthKey(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

function toMonthLabel(monthKey: string, now: Date): string {
  const [yearText, monthText] = monthKey.split('-');
  const year = Number(yearText);
  const month = Number(monthText) - 1;

  const monthDate = new Date(year, month, 1);
  const formatted = MONTH_YEAR_FORMATTER.format(monthDate);
  const relativeMonthOffset =
    (now.getFullYear() - year) * 12 + (now.getMonth() - month);

  if (relativeMonthOffset === 0) {
    return `This Month - ${formatted}`;
  }

  if (relativeMonthOffset === 1) {
    return `Last Month - ${formatted}`;
  }

  return formatted;
}

export function groupConversationsByTime(
  conversations: Conversation[],
  now: Date = new Date()
): GroupedConversationsByTime {
  const pinned = conversations.filter((conversation) => conversation.is_pinned);
  const unpinned = conversations.filter((conversation) => !conversation.is_pinned);

  pinned.sort(sortPinnedConversations);

  const sevenDaysAgo = new Date(now);
  sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);
  sevenDaysAgo.setHours(0, 0, 0, 0);

  const last7DaysConversations: Conversation[] = [];
  const monthlyConversationMap = new Map<string, Conversation[]>();

  for (const conversation of unpinned) {
    const date = getConversationDate(conversation);

    if (date >= sevenDaysAgo) {
      last7DaysConversations.push(conversation);
      continue;
    }

    const monthKey = toMonthKey(date);
    const conversationsForMonth = monthlyConversationMap.get(monthKey);
    if (conversationsForMonth) {
      conversationsForMonth.push(conversation);
    } else {
      monthlyConversationMap.set(monthKey, [conversation]);
    }
  }

  last7DaysConversations.sort(sortByRecency);

  const monthGroups: MonthGroup[] = Array.from(monthlyConversationMap.entries())
    .sort(([aKey], [bKey]) => bKey.localeCompare(aKey))
    .map(([monthKey, monthConversations]) => {
      monthConversations.sort(sortByRecency);

      return {
        key: monthKey,
        label: toMonthLabel(monthKey, now),
        conversations: monthConversations,
        isAlwaysExpanded: false,
        defaultExpanded: false,
      };
    });

  return {
    pinned,
    last7Days: {
      key: 'last7days',
      label: 'Last 7 Days',
      conversations: last7DaysConversations,
      isAlwaysExpanded: true,
      defaultExpanded: true,
    },
    monthGroups,
  };
}
