---
title: Accessibility Basics
category: accessibility
language: typescript
framework: react
confidence: 1.0
---

# Accessibility Basics

## Overview

Web accessibility (a11y) ensures that applications are usable by people with disabilities. This includes visual, auditory, motor, and cognitive impairments. Building accessible apps also improves UX for everyone.

## Benefits

- **Inclusive**: Reach all users regardless of ability
- **Legal Compliance**: Meet WCAG, ADA requirements
- **Better UX**: Keyboard navigation, clear focus states
- **SEO**: Semantic HTML improves search ranking

## Code Examples

### Semantic HTML Structure

```typescript
// Anti-pattern: div soup
function BadNav() {
  return (
    <div className="nav">
      <div className="nav-item" onClick={handleClick}>Home</div>
      <div className="nav-item" onClick={handleClick}>About</div>
    </div>
  );
}

// Better: Semantic elements
function GoodNav() {
  return (
    <nav aria-label="Main navigation">
      <ul>
        <li>
          <a href="/">Home</a>
        </li>
        <li>
          <a href="/about">About</a>
        </li>
      </ul>
    </nav>
  );
}
```

### Accessible Buttons

```typescript
interface ButtonProps {
  onClick: () => void;
  loading?: boolean;
  disabled?: boolean;
  children: ReactNode;
}

function AccessibleButton({
  onClick,
  loading,
  disabled,
  children,
}: ButtonProps) {
  return (
    <button
      onClick={onClick}
      disabled={disabled || loading}
      aria-busy={loading}
      aria-disabled={disabled}
    >
      {loading ? (
        <>
          <span className="sr-only">Loading</span>
          <Spinner aria-hidden="true" />
        </>
      ) : (
        children
      )}
    </button>
  );
}

// Icon-only button needs label
function IconButton({ icon, label, onClick }: IconButtonProps) {
  return (
    <button onClick={onClick} aria-label={label}>
      <span aria-hidden="true">{icon}</span>
    </button>
  );
}
```

### Form Accessibility

```typescript
function AccessibleForm() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const errorId = 'email-error';

  return (
    <form onSubmit={handleSubmit}>
      <div>
        <label htmlFor="email">
          Email address
          <span aria-hidden="true">*</span>
          <span className="sr-only">(required)</span>
        </label>

        <input
          id="email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-required="true"
          aria-invalid={!!error}
          aria-describedby={error ? errorId : undefined}
        />

        {error && (
          <p id={errorId} role="alert" className="error">
            {error}
          </p>
        )}
      </div>

      <button type="submit">Submit</button>
    </form>
  );
}
```

### Focus Management

```typescript
function Modal({ isOpen, onClose, title, children }: ModalProps) {
  const modalRef = useRef<HTMLDivElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (isOpen) {
      // Save current focus
      previousFocus.current = document.activeElement as HTMLElement;
      // Focus modal
      modalRef.current?.focus();
    } else {
      // Restore focus
      previousFocus.current?.focus();
    }
  }, [isOpen]);

  // Trap focus inside modal
  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') onClose();
    if (e.key === 'Tab') {
      // Implement focus trap logic
    }
  };

  if (!isOpen) return null;

  return (
    <div
      ref={modalRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-title"
      tabIndex={-1}
      onKeyDown={handleKeyDown}
    >
      <h2 id="modal-title">{title}</h2>
      {children}
      <button onClick={onClose}>Close</button>
    </div>
  );
}
```

### Screen Reader Utilities

```typescript
// Visually hidden but accessible to screen readers
const srOnly: CSSProperties = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  padding: 0,
  margin: '-1px',
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

function ScreenReaderOnly({ children }: { children: ReactNode }) {
  return <span style={srOnly}>{children}</span>;
}

// Live regions for dynamic updates
function StatusMessage({ message }: { message: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-atomic="true"
    >
      {message}
    </div>
  );
}

function ErrorAnnouncement({ error }: { error: string }) {
  return (
    <div
      role="alert"
      aria-live="assertive"
    >
      {error}
    </div>
  );
}
```

## When to Use

- **Always**: Accessibility should be built-in, not an afterthought
- **Forms**: Labels, error messages, required fields
- **Interactive elements**: Focus management, keyboard navigation
- **Dynamic content**: Live regions for updates
- **Images**: Alt text for informational images

## Common Pitfalls

- **Missing labels**: Forms without associated labels
- **Poor contrast**: Text that's hard to read
- **Mouse-only**: Features that require mouse hover
- **Focus traps**: Keyboard users getting stuck
- **Auto-playing media**: Unexpected audio/video

## Related Patterns

- **WCAG Guidelines**: Follow 2.1 AA at minimum
- **Testing Tools**: axe, WAVE, Lighthouse
- **Screen Reader Testing**: VoiceOver, NVDA
