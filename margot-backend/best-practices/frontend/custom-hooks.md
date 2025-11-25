---
title: Custom Hooks Pattern
category: react_patterns
language: typescript
framework: react
confidence: 1.0
---

# Custom Hooks Pattern

## Overview

Custom hooks extract reusable stateful logic from components, keeping them focused on presentation while encapsulating complex behavior in testable, shareable functions.

## Benefits

- **Separation of Concerns**: Components handle UI, hooks handle logic
- **Reusability**: Share logic across multiple components
- **Testability**: Test business logic in isolation
- **Readability**: Cleaner, more focused components

## Code Examples

### Data Fetching Hook

```typescript
import { useState, useEffect } from 'react';

interface UseDataResult<T> {
  data: T | null;
  loading: boolean;
  error: Error | null;
  refetch: () => void;
}

function useData<T>(url: string): UseDataResult<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const json = await response.json();
      setData(json);
    } catch (e) {
      setError(e instanceof Error ? e : new Error('Unknown error'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [url]);

  return { data, loading, error, refetch: fetchData };
}

// Usage
function UserProfile({ userId }: { userId: string }) {
  const { data: user, loading, error } = useData<User>(`/api/users/${userId}`);

  if (loading) return <Spinner />;
  if (error) return <ErrorMessage error={error} />;
  return <div>{user?.name}</div>;
}
```

### Local Storage Hook

```typescript
function useLocalStorage<T>(key: string, initialValue: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const stored = localStorage.getItem(key);
      return stored ? JSON.parse(stored) : initialValue;
    } catch {
      return initialValue;
    }
  });

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(value));
  }, [key, value]);

  return [value, setValue] as const;
}

// Usage
function Settings() {
  const [theme, setTheme] = useLocalStorage('theme', 'dark');
  return <ThemeToggle value={theme} onChange={setTheme} />;
}
```

### Debounced Value Hook

```typescript
function useDebounce<T>(value: T, delay: number): T {
  const [debouncedValue, setDebouncedValue] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedValue(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);

  return debouncedValue;
}

// Usage
function SearchInput() {
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebounce(query, 300);

  useEffect(() => {
    if (debouncedQuery) performSearch(debouncedQuery);
  }, [debouncedQuery]);

  return <input value={query} onChange={e => setQuery(e.target.value)} />;
}
```

## When to Use

- **Complex state logic**: Multiple related state variables
- **Side effects**: API calls, subscriptions, timers
- **Browser APIs**: localStorage, geolocation, media queries
- **Form handling**: Validation, submission, field state
- **Repeated patterns**: Logic used in 2+ components

## Common Pitfalls

- **Not following rules of hooks**: Always call at top level, never conditionally
- **Missing dependencies**: Include all dependencies in useEffect arrays
- **Over-abstraction**: Don't create hooks for trivial one-off logic
- **Side effects in render**: Put side effects in useEffect, not the hook body

## Related Patterns

- **Component Composition**: Combine with hooks for flexible architecture
- **Context API**: Share hook state across component tree
- **Render Props**: Alternative pattern for sharing logic (less common now)
