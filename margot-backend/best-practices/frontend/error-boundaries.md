---
title: Error Boundaries
category: react_patterns
language: typescript
framework: react
confidence: 1.0
---

# Error Boundaries

## Overview

Error boundaries are React components that catch JavaScript errors in their child component tree, log those errors, and display a fallback UI instead of crashing the entire application.

## Benefits

- **Graceful Degradation**: App continues working despite errors
- **User Experience**: Show helpful error messages
- **Error Reporting**: Capture errors for debugging
- **Isolation**: Contain errors to specific sections

## Code Examples

### Basic Error Boundary

```typescript
import { Component, ReactNode, ErrorInfo } from 'react';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    // Log to error reporting service
    console.error('Error caught by boundary:', error);
    console.error('Component stack:', errorInfo.componentStack);

    // Send to monitoring (Sentry, LogRocket, etc.)
    // errorReporter.captureException(error, { extra: errorInfo });
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback || (
        <div className="error-fallback">
          <h2>Something went wrong</h2>
          <p>Please try refreshing the page</p>
        </div>
      );
    }

    return this.props.children;
  }
}
```

### Error Boundary with Reset

```typescript
interface ResetProps {
  children: ReactNode;
  fallback: (props: { error: Error; reset: () => void }) => ReactNode;
  onError?: (error: Error, errorInfo: ErrorInfo) => void;
}

interface ResetState {
  hasError: boolean;
  error: Error | null;
}

class ErrorBoundaryWithReset extends Component<ResetProps, ResetState> {
  state: ResetState = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): ResetState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.props.onError?.(error, errorInfo);
  }

  reset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError && this.state.error) {
      return this.props.fallback({
        error: this.state.error,
        reset: this.reset,
      });
    }

    return this.props.children;
  }
}

// Usage
function App() {
  return (
    <ErrorBoundaryWithReset
      fallback={({ error, reset }) => (
        <div>
          <p>Error: {error.message}</p>
          <button onClick={reset}>Try Again</button>
        </div>
      )}
      onError={(error) => sendToErrorService(error)}
    >
      <Dashboard />
    </ErrorBoundaryWithReset>
  );
}
```

### Strategic Boundary Placement

```typescript
function App() {
  return (
    <div className="app">
      {/* App-level boundary - catches critical errors */}
      <ErrorBoundary fallback={<CriticalErrorPage />}>
        <Header />

        <main>
          {/* Feature-level boundaries - isolate failures */}
          <ErrorBoundary fallback={<WidgetError name="Analytics" />}>
            <AnalyticsDashboard />
          </ErrorBoundary>

          <ErrorBoundary fallback={<WidgetError name="Activity" />}>
            <ActivityFeed />
          </ErrorBoundary>

          <ErrorBoundary fallback={<WidgetError name="Tasks" />}>
            <TaskList />
          </ErrorBoundary>
        </main>

        <Footer />
      </ErrorBoundary>
    </div>
  );
}

// Reusable widget error component
function WidgetError({ name }: { name: string }) {
  return (
    <div className="widget-error">
      <p>{name} is temporarily unavailable</p>
      <button onClick={() => window.location.reload()}>
        Refresh
      </button>
    </div>
  );
}
```

### Async Error Handling Hook

```typescript
// Error boundaries don't catch async errors - handle them explicitly
function useAsyncError() {
  const [, setError] = useState();

  return useCallback((error: Error) => {
    setError(() => {
      throw error; // Re-throw to trigger error boundary
    });
  }, []);
}

// Usage with async operations
function DataLoader() {
  const throwError = useAsyncError();

  const fetchData = async () => {
    try {
      const data = await api.getData();
      setData(data);
    } catch (error) {
      throwError(error as Error); // Triggers error boundary
    }
  };

  return <button onClick={fetchData}>Load Data</button>;
}
```

## When to Use

- **Route boundaries**: Wrap each route for isolation
- **Feature widgets**: Independent dashboard components
- **Third-party integrations**: Isolate external library failures
- **Forms and editors**: Prevent data loss on errors
- **Lazy-loaded components**: Catch loading failures

## Common Pitfalls

- **Async errors**: Error boundaries don't catch promise rejections
- **Event handlers**: Errors in onClick etc. aren't caught
- **Server components**: Different handling in SSR
- **Too broad**: One boundary for entire app loses context

## Related Patterns

- **Suspense**: For loading states (combine with boundaries)
- **Try-Catch**: For non-rendering errors
- **Error Reporting**: Sentry, LogRocket integration
