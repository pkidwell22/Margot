---
title: Component Composition
category: react_patterns
language: typescript
framework: react
confidence: 1.0
---

# Component Composition

## Overview

Component composition is the practice of building complex UIs by combining smaller, focused components. It favors composition over inheritance and eliminates prop drilling.

## Benefits

- **Flexibility**: Components adapt to different contexts
- **Reusability**: Small components work in many scenarios
- **Maintainability**: Changes isolated to specific components
- **No Prop Drilling**: Avoid passing props through intermediate components

## Code Examples

### Compound Components Pattern

```typescript
import { createContext, useContext, useState, ReactNode } from 'react';

// Context for internal state
const AccordionContext = createContext<{
  openItems: Set<string>;
  toggle: (id: string) => void;
} | null>(null);

function Accordion({ children }: { children: ReactNode }) {
  const [openItems, setOpenItems] = useState<Set<string>>(new Set());

  const toggle = (id: string) => {
    setOpenItems(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  return (
    <AccordionContext.Provider value={{ openItems, toggle }}>
      <div className="accordion">{children}</div>
    </AccordionContext.Provider>
  );
}

function AccordionItem({ id, title, children }: {
  id: string;
  title: string;
  children: ReactNode
}) {
  const context = useContext(AccordionContext);
  if (!context) throw new Error('AccordionItem must be inside Accordion');

  const isOpen = context.openItems.has(id);

  return (
    <div className="accordion-item">
      <button onClick={() => context.toggle(id)}>{title}</button>
      {isOpen && <div className="accordion-content">{children}</div>}
    </div>
  );
}

// Usage - Clean, declarative API
function FAQ() {
  return (
    <Accordion>
      <AccordionItem id="q1" title="How do I get started?">
        Follow our quick start guide...
      </AccordionItem>
      <AccordionItem id="q2" title="What are the pricing options?">
        We offer three tiers...
      </AccordionItem>
    </Accordion>
  );
}
```

### Render Props Pattern

```typescript
interface MousePosition {
  x: number;
  y: number;
}

function MouseTracker({
  render
}: {
  render: (position: MousePosition) => ReactNode
}) {
  const [position, setPosition] = useState({ x: 0, y: 0 });

  useEffect(() => {
    const handleMove = (e: MouseEvent) => {
      setPosition({ x: e.clientX, y: e.clientY });
    };
    window.addEventListener('mousemove', handleMove);
    return () => window.removeEventListener('mousemove', handleMove);
  }, []);

  return <>{render(position)}</>;
}

// Usage - Consumer controls rendering
function App() {
  return (
    <MouseTracker
      render={({ x, y }) => (
        <div>Mouse at: {x}, {y}</div>
      )}
    />
  );
}
```

### Children as Function (Headless Components)

```typescript
interface UseToggleReturn {
  isOn: boolean;
  toggle: () => void;
  setOn: () => void;
  setOff: () => void;
}

function Toggle({
  children
}: {
  children: (props: UseToggleReturn) => ReactNode
}) {
  const [isOn, setIsOn] = useState(false);

  const toggle = () => setIsOn(prev => !prev);
  const setOn = () => setIsOn(true);
  const setOff = () => setIsOn(false);

  return <>{children({ isOn, toggle, setOn, setOff })}</>;
}

// Usage - Full control over rendering
function App() {
  return (
    <Toggle>
      {({ isOn, toggle }) => (
        <button onClick={toggle}>
          {isOn ? 'ON' : 'OFF'}
        </button>
      )}
    </Toggle>
  );
}
```

## When to Use

- **Shared state across siblings**: Compound components with context
- **Flexible rendering**: Render props or children as function
- **UI libraries**: Building reusable component systems
- **Complex widgets**: Tabs, accordions, dropdowns, modals

## Common Pitfalls

- **Over-engineering**: Simple props work fine for basic cases
- **Context misuse**: Not all state needs context
- **Performance**: Memoize context values to prevent re-renders
- **Type complexity**: Keep TypeScript interfaces clean

## Related Patterns

- **Custom Hooks**: Extract stateful logic without UI
- **Higher-Order Components**: Wrap components (less common now)
- **Context API**: Share state without prop drilling
