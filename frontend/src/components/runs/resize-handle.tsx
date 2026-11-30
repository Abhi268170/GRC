"use client";

import { useRef, useState } from "react";

/** A panel width the viewer chose, remembered in this browser. */
export function useStoredWidth(key: string, initial: number) {
  const [width, setWidth] = useState(() => {
    try {
      const stored = typeof window === "undefined" ? 0 : Number(localStorage.getItem(key));
      return Number.isFinite(stored) && stored > 0 ? stored : initial;
    } catch { return initial; }
  });
  const save = (w: number) => {
    try { localStorage.setItem(key, String(Math.round(w))); } catch { /* storage unavailable */ }
  };
  const reset = () => {
    setWidth(initial);
    try { localStorage.removeItem(key); } catch { /* storage unavailable */ }
  };
  return { width, setWidth, save, reset };
}

/**
 * The bar between two panels: drag it (or use the arrow keys) to change a panel's width, double-click to
 * go back to the standard width. `grows` is the direction that makes the panel wider.
 */
export function ResizeHandle({ label, width, min, max, grows, onResize, onDone, onReset, onDragging, className = "" }: {
  label: string; width: number; min: number; max: number; grows: "left" | "right";
  onResize: (width: number) => void; onDone: (width: number) => void; onReset: () => void;
  onDragging?: (dragging: boolean) => void; className?: string;
}) {
  const drag = useRef<{ x: number; from: number; last: number } | null>(null);
  const [active, setActive] = useState(false);
  const sign = grows === "right" ? 1 : -1;
  const clamp = (w: number) => Math.round(Math.min(max, Math.max(min, w)));

  const finish = () => {
    if (!drag.current) return;
    const { last } = drag.current;
    drag.current = null;
    setActive(false);
    onDragging?.(false);
    onDone(last);
  };

  return (
    <div role="separator" aria-orientation="vertical" aria-label={label} tabIndex={0}
      aria-valuenow={Math.round(width)} aria-valuemin={min} aria-valuemax={Math.round(max)}
      title="Drag to resize. Double-click to reset."
      className={`group relative w-3 cursor-col-resize touch-none select-none outline-none ${className}`}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault(); // no text selection while dragging
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, from: width, last: width };
        setActive(true);
        onDragging?.(true);
      }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        const next = clamp(drag.current.from + sign * (e.clientX - drag.current.x));
        drag.current.last = next;
        onResize(next);
      }}
      onPointerUp={finish}
      onPointerCancel={finish}
      onDoubleClick={onReset}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const step = (e.shiftKey ? 48 : 16) * (e.key === "ArrowRight" ? 1 : -1);
        const next = clamp(width + sign * step);
        onResize(next);
        onDone(next);
      }}>
      {/* Always visible, so the panels read as resizable; stronger on hover and while dragging. */}
      <span className={`absolute inset-y-0 left-1/2 my-auto h-12 w-1 -translate-x-1/2 rounded-full transition-[background-color,height] ${active ? "h-16 bg-primary" : "bg-muted-foreground/35 group-hover:h-16 group-hover:bg-muted-foreground/70 group-focus-visible:bg-primary"}`} />
    </div>
  );
}
