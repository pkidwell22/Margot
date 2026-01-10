---
title: Tailwind Design Patterns
category: tailwind_design
language: typescript
framework: react
confidence: 1.0
---

# Tailwind Design Patterns

## Overview

Tailwind CSS is a utility-first CSS framework. These patterns help maintain consistency, reduce repetition, and create maintainable styles in React applications.

## Benefits

- **Consistency**: Design tokens via configuration
- **Speed**: Build UIs without writing CSS
- **Maintainability**: Styles co-located with components
- **Performance**: Unused styles purged automatically

## Code Examples

### Component Variants with CVA

```typescript
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '../utils/cn';

const buttonVariants = cva(
  // Base styles
  'inline-flex items-center justify-center rounded-md font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground hover:bg-primary/90',
        destructive: 'bg-destructive text-destructive-foreground hover:bg-destructive/90',
        outline: 'border border-input bg-background hover:bg-accent hover:text-accent-foreground',
        ghost: 'hover:bg-accent hover:text-accent-foreground',
        link: 'text-primary underline-offset-4 hover:underline',
      },
      size: {
        sm: 'h-8 px-3 text-sm',
        md: 'h-10 px-4',
        lg: 'h-12 px-6 text-lg',
        icon: 'h-10 w-10',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'md',
    },
  }
);

interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

function Button({ className, variant, size, ...props }: ButtonProps) {
  return (
    <button
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  );
}

// Usage
<Button variant="destructive" size="lg">Delete</Button>
<Button variant="ghost" size="icon"><Icon /></Button>
```

### CN Utility Function

```typescript
// utils/cn.ts
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// Usage - merges and resolves conflicts
cn('px-4 py-2', 'px-6'); // => 'py-2 px-6' (px-6 wins)
cn('text-red-500', { 'text-green-500': isSuccess }); // conditional
cn(baseStyles, className); // allow override
```

### Responsive Layouts

```typescript
function ResponsiveGrid({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {children}
    </div>
  );
}

function ResponsiveNav() {
  return (
    <nav className="flex flex-col space-y-2 md:flex-row md:space-x-4 md:space-y-0">
      <a href="/" className="hover:text-primary">Home</a>
      <a href="/about" className="hover:text-primary">About</a>
    </nav>
  );
}

// Mobile-first responsive container
function Container({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-screen-xl px-4 sm:px-6 lg:px-8">
      {children}
    </div>
  );
}
```

### Dark Mode Support

```typescript
// tailwind.config.js
module.exports = {
  darkMode: 'class', // or 'media'
  // ...
};

// Component with dark mode
function Card({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-700 dark:bg-gray-800">
      {children}
    </div>
  );
}

// Text that adapts
function Heading({ children }: { children: ReactNode }) {
  return (
    <h2 className="text-2xl font-bold text-gray-900 dark:text-white">
      {children}
    </h2>
  );
}
```

### Animation Utilities

```typescript
// Custom animations in config
// tailwind.config.js
module.exports = {
  theme: {
    extend: {
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'slide-up': {
          '0%': { transform: 'translateY(10px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
      },
      animation: {
        'fade-in': 'fade-in 0.3s ease-out',
        'slide-up': 'slide-up 0.4s ease-out',
      },
    },
  },
};

// Usage
function Toast({ message }: { message: string }) {
  return (
    <div className="animate-slide-up rounded-lg bg-gray-900 px-4 py-2 text-white">
      {message}
    </div>
  );
}

// Built-in animations
<Spinner className="animate-spin" />
<div className="animate-pulse bg-gray-200 h-4 rounded" />
```

### Typography Patterns

```typescript
// Prose content with @tailwindcss/typography
function Article({ content }: { content: string }) {
  return (
    <article className="prose prose-lg prose-gray dark:prose-invert max-w-none">
      <div dangerouslySetInnerHTML={{ __html: content }} />
    </article>
  );
}

// Text truncation
function CardTitle({ title }: { title: string }) {
  return (
    <h3 className="truncate text-lg font-semibold" title={title}>
      {title}
    </h3>
  );
}

// Multi-line clamp
function CardDescription({ text }: { text: string }) {
  return (
    <p className="line-clamp-3 text-sm text-gray-600">
      {text}
    </p>
  );
}
```

## When to Use

- **Component libraries**: CVA for consistent variants
- **Design systems**: Custom theme in config
- **Responsive design**: Mobile-first breakpoints
- **Dark mode**: Class-based toggling
- **Animations**: Config-defined keyframes

## Common Pitfalls

- **String interpolation**: `bg-${color}-500` won't work (use CVA)
- **Too specific**: Avoid overly long class strings
- **Missing purge**: Ensure build includes all files
- **Inconsistent spacing**: Use design tokens consistently

## Related Patterns

- **Design Tokens**: Define in tailwind.config.js
- **Component Libraries**: shadcn/ui, Radix UI
- **CSS-in-JS Alternative**: Tailwind replaces styled-components
