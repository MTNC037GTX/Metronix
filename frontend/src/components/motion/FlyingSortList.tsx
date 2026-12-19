import React, { useMemo, useRef, useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface SortOption<T> {
  key: string;
  label: string;
  compare: (a: T, b: T) => number;
}

interface FlyingSortListProps<T extends { id: string | number }> {
  items: T[];
  sortOptions: SortOption<T>[];
  defaultSortKey?: string;
  rowHeight?: number;
  renderRow: (item: T, rankDelta: number) => React.ReactNode;
  emptyMessage?: string;
  className?: string;
}

/**
 * Source 04 — Sort List with Flying Rows (#317):
 * Segmented sort pills that smoothly translate rows to their new rank with lift/recede & rank delta.
 */
export function FlyingSortList<T extends { id: string | number }>({
  items,
  sortOptions,
  defaultSortKey,
  rowHeight = 56,
  renderRow,
  emptyMessage = 'No records found',
  className,
}: FlyingSortListProps<T>) {
  const [sortKey, setSortKey] = useState(defaultSortKey || sortOptions[0]?.key || '');
  const [desc, setDesc] = useState(true);
  const prevRanks = useRef<Map<string | number, number>>(new Map());

  const sorted = useMemo(() => {
    const opt = sortOptions.find((o) => o.key === sortKey);
    if (!opt) return items;
    const copy = [...items].sort((a, b) => (desc ? -opt.compare(a, b) : opt.compare(a, b)));
    return copy;
  }, [items, sortOptions, sortKey, desc]);

  const deltas = useMemo(() => {
    const nextMap = new Map<string | number, number>();
    const out = new Map<string | number, number>();
    sorted.forEach((item, idx) => {
      const prev = prevRanks.current.get(item.id);
      out.set(item.id, prev === undefined ? 0 : prev - idx);
      nextMap.set(item.id, idx);
    });
    prevRanks.current = nextMap;
    return out;
  }, [sorted]);

  const handleSortClick = (key: string) => {
    if (key === sortKey) {
      setDesc((d) => !d);
    } else {
      setSortKey(key);
      setDesc(true);
    }
  };

  return (
    <div className={cn('space-y-3', className)}>
      <div className="inline-flex flex-wrap gap-1 rounded-xl bg-[#141625] p-1 border border-[#23263A]">
        {sortOptions.map((opt) => {
          const active = opt.key === sortKey;
          return (
            <button
              key={opt.key}
              type="button"
              aria-pressed={active}
              onClick={() => handleSortClick(opt.key)}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors',
                active
                  ? 'bg-[#0B0C14] text-[#00D2FF] ring-1 ring-[#00D2FF]/40'
                  : 'text-[#9CA3AF] hover:text-[#F4F4F8]'
              )}
            >
              <span>{opt.label}</span>
              {active && (desc ? <ArrowDown className="w-3 h-3" /> : <ArrowUp className="w-3 h-3" />)}
            </button>
          );
        })}
      </div>

      {sorted.length === 0 ? (
        <div className="py-10 text-center text-sm text-[#9CA3AF]">{emptyMessage}</div>
      ) : (
        <div
          className="relative w-full"
          style={{ height: `${sorted.length * (rowHeight + 6)}px` }}
        >
          {sorted.map((item, idx) => {
            const delta = deltas.get(item.id) ?? 0;
            return (
              <div
                key={item.id}
                className={cn(
                  'absolute left-0 right-0 top-0 rounded-xl border border-[#363E62] bg-[#0B0C14] px-4 flex items-center transition-[transform,box-shadow,border-color] duration-300 ease-[cubic-bezier(.3,1.1,.4,1)] motion-reduce:transition-none hover:border-[#00D2FF]/75 hover:shadow-[0_0_20px_-6px_rgba(0,210,255,0.45)]',
                  delta > 0 && 'z-10',
                  delta < 0 && 'z-0 opacity-95'
                )}
                style={{
                  height: `${rowHeight}px`,
                  transform: `translateY(${idx * (rowHeight + 6)}px)`,
                }}
              >
                {renderRow(item, delta)}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
