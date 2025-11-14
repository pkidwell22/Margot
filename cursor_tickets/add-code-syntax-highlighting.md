# Add Syntax Highlighting for Code Blocks (Text Color Only)

## Priority: P2 - Visual Enhancement
**Time Estimate:** 15-20 minutes  
**Complexity:** Low - Minimal styling changes

---

## Problem Statement

Code blocks currently display in plain white monospace text. We want syntax highlighting with **colored text only** - no backgrounds, borders, or boxes. Just text color changes on the existing black background.

---

## Required Implementation

### 1. Install Dependencies (5 min)

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-ui
npm install react-syntax-highlighter
npm install --save-dev @types/react-syntax-highlighter
```

### 2. Update ChatMessage Component (10 min)

**File:** `src/components/ChatMessage.tsx`

Add imports at the top:
```typescript
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
```

Replace the `code` component in ReactMarkdown:
```typescript
code: ({node, inline, className, children, ...props}: any) => {
  const match = /language-(\w+)/.exec(className || '');
  const language = match ? match[1] : '';
  
  return !inline && language ? (
    <SyntaxHighlighter
      style={oneDark}
      language={language}
      PreTag="div"
      customStyle={{
        background: 'transparent',  // No background
        padding: 0,                  // No padding
        margin: 0,                   // No margin
        fontSize: '14px',
        fontFamily: 'Monaco, Menlo, Courier New, monospace',
      }}
      codeTagProps={{
        style: {
          background: 'transparent',  // No background on code tag either
        }
      }}
      {...props}
    >
      {String(children).replace(/\n$/, '')}
    </SyntaxHighlighter>
  ) : (
    <code className="markdown-code-inline" {...props}>
      {children}
    </code>
  );
}
```

### 3. Keep Existing Inline Code Styling

**No changes needed** - keep your current inline code styling as-is.

---

## What This Does

**Before:**
```
def hello():
    print("Hello!")
```
All text is white/gray monospace.

**After:**
```python
def hello():           # 'def' in purple/pink
    print("Hello!")    # 'print' in yellow, "Hello!" in green
```
Keywords, strings, functions get different colors - **but no background boxes**.

---

## Text Colors You'll Get

Using the `oneDark` theme (transparent background):
- **Keywords** (def, async, const, let): Purple/pink (#C678DD)
- **Strings** ("hello", 'world'): Green (#98C379)
- **Functions** (print, console.log): Yellow (#E5C07B)
- **Comments** (# comment, // comment): Gray (#5C6370)
- **Numbers** (123, 3.14): Orange (#D19A66)
- **Operators** (+, -, =): White/cyan (#ABB2BF)

---

## Testing

Send these messages to Margot:

**Test 1: Python**
````
Write me a Python function:
```python
def calculate(x, y):
    result = x + y
    return result
```
````

Expected: `def`, `return` are purple, `result` is white, strings/numbers colored.

**Test 2: JavaScript**
````
Show me JavaScript:
```javascript
async function fetchData() {
    const response = await fetch('/api');
    return response.json();
}
```
````

Expected: `async`, `function`, `const`, `await`, `return` are purple, strings are green.

**Test 3: Inline code stays the same**
```
Use the `fetch()` function
```

Expected: Inline code looks the same as before (white with your current styling).

---

## Success Criteria

- [ ] npm packages installed
- [ ] Code blocks show colored syntax (keywords, strings, etc.)
- [ ] **No backgrounds** - completely transparent
- [ ] **No borders or boxes** - just colored text
- [ ] Black background shows through
- [ ] Inline code unchanged
- [ ] Works with Python, JavaScript, Bash, JSON, etc.

---

## Files Modified

- `src/components/ChatMessage.tsx` - Add SyntaxHighlighter with transparent background

**That's it.** No CSS changes needed, no new styles, just colored text.

---

## Definition of Done

When you ask Margot for code, you see:
- ✅ Purple/pink keywords
- ✅ Green strings  
- ✅ Yellow functions
- ✅ Colored syntax on black background
- ✅ No boxes, no backgrounds, no borders
- ✅ Just beautiful colored text

Simple and clean! 🎨
