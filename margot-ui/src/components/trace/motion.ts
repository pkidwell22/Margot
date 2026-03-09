import { useEffect, useLayoutEffect, useRef, useState } from 'react';


export const TRACE_OPEN_MS = 240;
export const TRACE_CLOSE_MS = 200;


export function useHeldValue(active: boolean, holdMs: number = 220): boolean {
  const [held, setHeld] = useState(active);

  useEffect(() => {
    if (active) {
      setHeld(true);
      return;
    }

    const timer = window.setTimeout(() => setHeld(false), holdMs);
    return () => window.clearTimeout(timer);
  }, [active, holdMs]);

  return held;
}


export function useDeferredContent(expanded: boolean, unmountDelayMs: number = TRACE_CLOSE_MS): boolean {
  const [ready, setReady] = useState(expanded);

  useEffect(() => {
    if (expanded) {
      const frame = requestAnimationFrame(() => setReady(true));
      return () => cancelAnimationFrame(frame);
    }

    const timer = window.setTimeout(() => setReady(false), unmountDelayMs);
    return () => window.clearTimeout(timer);
  }, [expanded, unmountDelayMs]);

  return ready;
}


export function useCollapsibleMotion(expanded: boolean, deps: ReadonlyArray<unknown> = []) {
  const shellRef = useRef<HTMLDivElement | null>(null);
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const frameRef = useRef<number | null>(null);
  const previousExpandedRef = useRef(expanded);

  useLayoutEffect(() => {
    const shell = shellRef.current;
    const body = bodyRef.current;

    if (!shell || !body) return;

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const nextHeight = Math.max(0, Math.ceil(body.getBoundingClientRect().height));

    if (frameRef.current != null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }

    shell.dataset.expanded = expanded ? 'true' : 'false';
    body.dataset.expanded = expanded ? 'true' : 'false';

    if (reduceMotion) {
      shell.style.height = expanded ? 'auto' : '0px';
      shell.style.opacity = expanded ? '1' : '0';
      shell.style.transform = 'translateY(0)';
      body.style.opacity = expanded ? '1' : '0';
      body.style.filter = 'none';
      previousExpandedRef.current = expanded;
      return;
    }

    if (previousExpandedRef.current === expanded) {
      shell.style.height = expanded ? `${nextHeight}px` : '0px';
      shell.style.opacity = expanded ? '1' : '0';
      shell.style.transform = expanded ? 'translateY(0)' : 'translateY(-4px)';
      body.style.opacity = expanded ? '1' : '0';
      body.style.filter = expanded ? 'blur(0px)' : 'blur(2px)';
      previousExpandedRef.current = expanded;
      return;
    }

    if (expanded) {
      shell.style.height = '0px';
      shell.style.opacity = '0';
      shell.style.transform = 'translateY(-4px)';
      body.style.opacity = '0';
      body.style.filter = 'blur(2px)';

      frameRef.current = requestAnimationFrame(() => {
        shell.style.height = `${nextHeight}px`;
        shell.style.opacity = '1';
        shell.style.transform = 'translateY(0)';
        body.style.opacity = '1';
        body.style.filter = 'blur(0px)';
        frameRef.current = null;
      });
      previousExpandedRef.current = true;
      return;
    }

    shell.style.height = `${nextHeight}px`;
    shell.style.opacity = '1';
    shell.style.transform = 'translateY(0)';
    body.style.opacity = '1';
    body.style.filter = 'blur(0px)';

    frameRef.current = requestAnimationFrame(() => {
      shell.style.height = '0px';
      shell.style.opacity = '0';
      shell.style.transform = 'translateY(-4px)';
      body.style.opacity = '0';
      body.style.filter = 'blur(2px)';
      frameRef.current = null;
    });
    previousExpandedRef.current = false;
  }, [expanded, ...deps]);

  useEffect(() => {
    const shell = shellRef.current;
    const body = bodyRef.current;

    if (!shell || !body || typeof ResizeObserver === 'undefined') return;

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const observer = new ResizeObserver(() => {
      if (!expanded) return;

      const nextHeight = Math.max(0, Math.ceil(body.getBoundingClientRect().height));
      shell.style.height = reduceMotion ? 'auto' : `${nextHeight}px`;
      shell.style.opacity = '1';
      shell.style.transform = 'translateY(0)';
      body.style.opacity = '1';
      body.style.filter = 'blur(0px)';
    });

    observer.observe(body);
    return () => observer.disconnect();
  }, [expanded, ...deps]);

  useEffect(() => {
    return () => {
      if (frameRef.current != null) cancelAnimationFrame(frameRef.current);
    };
  }, []);

  return {
    shellRef,
    bodyRef,
    shellStyle: {
      height: expanded ? 'auto' : '0px',
      opacity: expanded ? 1 : 0,
      transform: expanded ? 'translateY(0)' : 'translateY(-4px)',
      overflow: 'hidden',
       transition: `height ${expanded ? TRACE_OPEN_MS : TRACE_CLOSE_MS}ms cubic-bezier(0.22, 1, 0.36, 1), opacity ${TRACE_CLOSE_MS}ms ease, transform ${expanded ? TRACE_OPEN_MS : TRACE_CLOSE_MS}ms cubic-bezier(0.22, 1, 0.36, 1)`,
      willChange: 'height, opacity, transform',
    } as const,
    bodyStyle: {
      opacity: expanded ? 1 : 0,
      filter: expanded ? 'blur(0px)' : 'blur(2px)',
       transition: `opacity ${TRACE_CLOSE_MS}ms ease, filter ${expanded ? TRACE_OPEN_MS : TRACE_CLOSE_MS}ms cubic-bezier(0.22, 1, 0.36, 1)`,
      willChange: 'opacity, filter',
    } as const,
  };
}
