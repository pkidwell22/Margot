import { useCallback, useEffect, useState } from 'react';

export function useRovingFocus(itemCount: number, initialIndex = 0) {
  const [focusIndex, setFocusIndex] = useState(
    itemCount > 0 ? Math.min(initialIndex, itemCount - 1) : -1
  );

  useEffect(() => {
    setFocusIndex((previousIndex) => {
      if (itemCount <= 0) {
        return -1;
      }

      if (previousIndex < 0) {
        return Math.min(initialIndex, itemCount - 1);
      }

      if (previousIndex >= itemCount) {
        return itemCount - 1;
      }

      return previousIndex;
    });
  }, [itemCount, initialIndex]);

  const moveNext = useCallback(() => {
    setFocusIndex((previousIndex) => {
      if (itemCount <= 0) {
        return -1;
      }
      if (previousIndex < 0) {
        return 0;
      }
      return Math.min(previousIndex + 1, itemCount - 1);
    });
  }, [itemCount]);

  const movePrevious = useCallback(() => {
    setFocusIndex((previousIndex) => {
      if (itemCount <= 0) {
        return -1;
      }
      if (previousIndex < 0) {
        return 0;
      }
      return Math.max(previousIndex - 1, 0);
    });
  }, [itemCount]);

  const moveFirst = useCallback(() => {
    setFocusIndex(itemCount > 0 ? 0 : -1);
  }, [itemCount]);

  const moveLast = useCallback(() => {
    setFocusIndex(itemCount > 0 ? itemCount - 1 : -1);
  }, [itemCount]);

  return {
    focusIndex,
    setFocusIndex,
    moveNext,
    movePrevious,
    moveFirst,
    moveLast,
  };
}
