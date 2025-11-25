---
title: State Management with Zustand
category: react_patterns
language: typescript
framework: react
confidence: 1.0
---

# State Management with Zustand

## Overview

Zustand is a lightweight state management library that provides a simple API for managing global state in React applications without the boilerplate of Redux.

## Benefits

- **Minimal Boilerplate**: No actions, reducers, or providers
- **TypeScript-First**: Excellent type inference
- **No Context Wrapper**: Access state from anywhere
- **Selective Subscriptions**: Components only re-render when their slice changes
- **DevTools Support**: Compatible with Redux DevTools

## Code Examples

### Basic Store

```typescript
import { create } from 'zustand';

interface UserState {
  user: User | null;
  isAuthenticated: boolean;
  login: (credentials: Credentials) => Promise<void>;
  logout: () => void;
}

const useUserStore = create<UserState>((set) => ({
  user: null,
  isAuthenticated: false,

  login: async (credentials) => {
    const user = await authApi.login(credentials);
    set({ user, isAuthenticated: true });
  },

  logout: () => {
    set({ user: null, isAuthenticated: false });
  },
}));

// Usage in component
function Profile() {
  const user = useUserStore((state) => state.user);
  const logout = useUserStore((state) => state.logout);

  return (
    <div>
      <span>{user?.name}</span>
      <button onClick={logout}>Logout</button>
    </div>
  );
}
```

### Store with Computed Values

```typescript
interface CartState {
  items: CartItem[];
  addItem: (item: CartItem) => void;
  removeItem: (id: string) => void;
  clearCart: () => void;
}

const useCartStore = create<CartState>((set, get) => ({
  items: [],

  addItem: (item) =>
    set((state) => ({
      items: [...state.items, item],
    })),

  removeItem: (id) =>
    set((state) => ({
      items: state.items.filter((item) => item.id !== id),
    })),

  clearCart: () => set({ items: [] }),
}));

// Computed values with selectors
const selectTotalItems = (state: CartState) => state.items.length;
const selectTotalPrice = (state: CartState) =>
  state.items.reduce((sum, item) => sum + item.price * item.quantity, 0);

function CartSummary() {
  const totalItems = useCartStore(selectTotalItems);
  const totalPrice = useCartStore(selectTotalPrice);

  return (
    <div>
      <span>{totalItems} items</span>
      <span>${totalPrice.toFixed(2)}</span>
    </div>
  );
}
```

### Async Actions with Loading States

```typescript
interface TodoState {
  todos: Todo[];
  loading: boolean;
  error: string | null;
  fetchTodos: () => Promise<void>;
  addTodo: (text: string) => Promise<void>;
}

const useTodoStore = create<TodoState>((set, get) => ({
  todos: [],
  loading: false,
  error: null,

  fetchTodos: async () => {
    set({ loading: true, error: null });
    try {
      const todos = await api.getTodos();
      set({ todos, loading: false });
    } catch (e) {
      set({ error: 'Failed to fetch todos', loading: false });
    }
  },

  addTodo: async (text) => {
    set({ loading: true });
    try {
      const todo = await api.createTodo({ text });
      set((state) => ({
        todos: [...state.todos, todo],
        loading: false,
      }));
    } catch (e) {
      set({ error: 'Failed to add todo', loading: false });
    }
  },
}));
```

### Persisted Store

```typescript
import { create } from 'zustand';
import { persist } from 'zustand/middleware';

interface SettingsState {
  theme: 'light' | 'dark';
  language: string;
  setTheme: (theme: 'light' | 'dark') => void;
  setLanguage: (lang: string) => void;
}

const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      theme: 'dark',
      language: 'en',
      setTheme: (theme) => set({ theme }),
      setLanguage: (language) => set({ language }),
    }),
    {
      name: 'settings-storage', // localStorage key
    }
  )
);
```

## When to Use

- **Global UI state**: Theme, sidebar, modals
- **User session**: Authentication, preferences
- **Application data**: Cached API responses
- **Cross-component communication**: When props become unwieldy

## Common Pitfalls

- **Over-globalizing**: Not everything needs global state
- **Large selectors**: Keep selectors focused for performance
- **Missing TypeScript**: Always define state interface
- **Forgetting cleanup**: Reset stores on logout/unmount when needed

## Related Patterns

- **React Query/TanStack Query**: For server state (API data)
- **Context API**: For truly local shared state
- **Custom Hooks**: Combine with Zustand for reusable logic
