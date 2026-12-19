import React, { useEffect, useRef, useState } from 'react';
import { cn } from '@/lib/utils';

export interface OdometerStatItem {
  label: string;
  value: string;
  sublabel?: string;
  tone?: 'default' | 'positive' | 'negative' | 'cyan' | 'uv';
}

interface OdometerStatsProps {
  items: OdometerStatItem[];
  className?: string;
}

const DIGITS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9];

function RollingValue({ value, spinKey, tone }: { value: string; spinKey: number; tone?: OdometerStatItem['tone'] }) {
  const toneClass =
    tone === 'positive'
      ? 'text-[#10B981]'
      : tone === 'negative'
      ? 'text-[#F43F5E]'
      : tone === 'cyan'
      ? 'text-[#00D2FF]'
      : tone === 'uv'
      ? 'text-[#A855F7]'
      : 'text-[#F4F4F8]';

  let colIndex = 0;

  return (
    <span className={cn('inline-flex items-center h-[32px] text-[24px] leading-[32px] font-semibold tracking-tight mx-mono', toneClass)} aria-hidden="true">
      {value.split('').map((ch, idx) => {
        if (/\d/.test(ch)) {
          const digit = Number(ch);
          const delay = colIndex++ * 45;
          const offset = spinKey > 0 ? digit + 10 : digit;
          return (
            <span key={`${idx}-${spinKey}`} className="inline-block h-[32px] overflow-hidden">
              <span
                className="flex flex-col transition-transform duration-1000 ease-[cubic-bezier(.25,1.12,.4,1)] motion-reduce:transition-none"
                style={{
                  transform: `translateY(-${offset * 32}px)`,
                  transitionDelay: `${delay}ms`,
                }}
              >
                {DIGITS.map((d, j) => (
                  <span key={j} className="block h-[32px] text-center">
                    {d}
                  </span>
                ))}
              </span>
            </span>
          );
        }
        return (
          <span key={idx} className="inline-block">
            {ch === ' ' ? '\u00A0' : ch}
          </span>
        );
      })}
    </span>
  );
}

/**
 * Source 02 — Odometer Stats Card (#426):
 * Multi-stat hairline card with rolling odometer digits on mount & hover.
 */
export function OdometerStats({ items, className }: OdometerStatsProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false);
  const [spins, setSpins] = useState<number[]>(() => items.map(() => 0));
  const lastHover = useRef<number[]>([]);

  useEffect(() => {
    setSpins(items.map(() => (shown ? 1 : 0)));
  }, [items.length, shown]);

  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    if (typeof IntersectionObserver === 'undefined') {
      setShown(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          setShown(true);
          io.disconnect();
        }
      },
      { threshold: 0.3 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const triggerHover = (i: number) => {
    const now = Date.now();
    if (now - (lastHover.current[i] || 0) < 1100) return;
    lastHover.current[i] = now;
    setSpins((prev) => prev.map((v, idx) => (idx === i ? v + 1 : v)));
  };

  return (
    <div
      ref={rootRef}
      className={cn(
        'mx-card mx-bento-card grid divide-y md:divide-y-0 md:divide-x divide-[#23263A]',
        items.length === 4 ? 'grid-cols-2 md:grid-cols-4' : items.length === 2 ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1 md:grid-cols-3',
        className
      )}
    >
      {items.map((item, i) => (
        <div
          key={item.label}
          onPointerEnter={() => triggerHover(i)}
          aria-label={`${item.label}: ${item.value}`}
          className="flex flex-col gap-1.5 px-5 py-5 cursor-default"
        >
          <span className="text-[15px] text-[#9CA3AF]">{item.label}</span>
          <RollingValue value={item.value} spinKey={spins[i] || 0} tone={item.tone} />
          {item.sublabel && <span className="text-xs text-[#9CA3AF] mx-mono">{item.sublabel}</span>}
        </div>
      ))}
    </div>
  );
}
