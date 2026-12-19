import React, { useEffect, useRef } from 'react';
import { cn } from '@/lib/utils';

interface MagicBentoProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  plain?: boolean;
}

/**
 * Source 10 (MagicBento):
 * Drives subtle inner cursor spotlight and click shockwave ripple across `.mx-card` surfaces
 * using a single rAF-batched read-then-write pass to avoid per-pixel layout thrashing.
 */
export function MagicBento({ className, children, plain = false, ...rest }: MagicBentoProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const rafRef = useRef<number | null>(null);
  const posRef = useRef<{ x: number; y: number } | null>(null);
  const litCardsRef = useRef<WeakSet<HTMLElement>>(new WeakSet());

  useEffect(() => {
    return () => {
      if (rafRef.current != null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, []);

  const flushPointer = () => {
    rafRef.current = null;
    const root = containerRef.current;
    const pos = posRef.current;
    if (!root || !pos) return;

    // Read pass: gather all rects before mutating any styles
    const cards = Array.from(root.querySelectorAll<HTMLElement>('.mx-card, .mx-bento-card'));
    const rects = cards.map((card) => card.getBoundingClientRect());
    const lit = litCardsRef.current;

    // Write pass: update nearby cards, and only reset cards that were previously lit
    for (let i = 0; i < cards.length; i++) {
      const card = cards[i];
      const r = rects[i];
      const dist = Math.hypot(
        Math.max(r.left - pos.x, 0, pos.x - r.right),
        Math.max(r.top - pos.y, 0, pos.y - r.bottom)
      );
      if (dist < 220) {
        const near = Math.max(0, 1 - dist / 220);
        card.style.setProperty('--mb-x', `${(pos.x - r.left).toFixed(1)}px`);
        card.style.setProperty('--mb-y', `${(pos.y - r.top).toFixed(1)}px`);
        card.style.setProperty('--mb-near', near.toFixed(2));
        lit.add(card);
      } else if (lit.has(card)) {
        card.style.setProperty('--mb-near', '0');
        lit.delete(card);
      }
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    posRef.current = { x: e.clientX, y: e.clientY };
    if (rafRef.current == null) {
      rafRef.current = window.requestAnimationFrame(flushPointer);
    }
  };

  const handlePointerLeave = () => {
    if (rafRef.current != null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    posRef.current = null;
    const root = containerRef.current;
    if (!root) return;
    const lit = litCardsRef.current;
    root.querySelectorAll<HTMLElement>('.mx-card, .mx-bento-card').forEach((card) => {
      if (lit.has(card)) {
        card.style.setProperty('--mb-near', '0');
        lit.delete(card);
      }
    });
  };

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const target = (e.target as HTMLElement | null)?.closest<HTMLElement>('.mx-card');
    if (!target || (e.target as HTMLElement).closest('input, select, textarea, button, a')) return;
    const r = target.getBoundingClientRect();
    const size = Math.max(r.width, r.height) * 0.9;
    const ripple = document.createElement('span');
    ripple.className = 'mx-bento-ripple';
    ripple.style.width = `${size}px`;
    ripple.style.height = `${size}px`;
    ripple.style.left = `${e.clientX - r.left}px`;
    ripple.style.top = `${e.clientY - r.top}px`;
    target.appendChild(ripple);
    window.setTimeout(() => {
      ripple.remove();
    }, 560);
  };

  return (
    <div
      ref={containerRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      onClick={handleClick}
      className={cn(plain ? '' : 'grid gap-4', className)}
      {...rest}
    >
      {children}
    </div>
  );
}
