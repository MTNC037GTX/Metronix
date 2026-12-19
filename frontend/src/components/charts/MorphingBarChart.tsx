import React, { useMemo, useState } from 'react';
import { cn, formatRM, formatRMCompact } from '@/lib/utils';

export interface BarDatum {
  label: string;
  value: number;
}

export interface BarMode {
  id: string;
  label: string;
  data: BarDatum[];
}

interface MorphingBarChartProps {
  title: string;
  subtitle?: string;
  modes: BarMode[];
  accentColor?: string;
  showAvgLine?: boolean;
  emptyText?: string;
  className?: string;
}

/**
 * Source 05 — Bar Chart That Changes Shape (#095):
 * Segmented mode switcher (e.g. M/Q/Y or Series), smooth morphing bars,
 * dashed Avg reference line, hover/pin selection, and Left/Right keyboard nav.
 */
export function MorphingBarChart({
  title,
  subtitle,
  modes,
  accentColor = '#00D2FF',
  showAvgLine = true,
  emptyText = 'No data available',
  className,
}: MorphingBarChartProps) {
  const [modeId, setModeId] = useState(modes[0]?.id ?? '');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [pinnedIdx, setPinnedIdx] = useState<number | null>(null);

  const activeMode = modes.find((m) => m.id === modeId) ?? modes[0];
  const data = activeMode?.data ?? [];

  const { maxVal, avgVal, totalVal } = useMemo(() => {
    const vals = data.map((d) => Math.max(0, d.value));
    const maxV = Math.max(...vals, 1);
    const sumV = vals.reduce((a, b) => a + b, 0);
    const avgV = vals.length ? sumV / vals.length : 0;
    return { maxVal: maxV, avgVal: avgV, totalVal: sumV };
  }, [data]);

  const focusedIdx = hoverIdx ?? pinnedIdx;
  const focused = focusedIdx !== null ? data[focusedIdx] : null;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!data.length) return;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      setPinnedIdx((p) => (p === null ? 0 : Math.min(data.length - 1, p + 1)));
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setPinnedIdx((p) => (p === null ? data.length - 1 : Math.max(0, p - 1)));
    } else if (e.key === 'Escape') {
      setPinnedIdx(null);
    }
  };

  const avgPct = Math.min(100, (avgVal / maxVal) * 100);

  return (
    <div
      className={cn('mx-card mx-bento-card p-5 flex flex-col gap-4', className)}
      tabIndex={0}
      onKeyDown={handleKeyDown}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs text-[#9CA3AF]">{title}</p>
          <div className="mt-1 flex items-baseline gap-2.5">
            <span className="text-2xl font-semibold text-[#F4F4F8] mx-mono">
              {focused ? formatRM(focused.value) : formatRM(totalVal)}
            </span>
            <span className="text-xs text-[#9CA3AF] mx-mono">
              {focused ? focused.label : subtitle || `Avg ${formatRMCompact(avgVal)}`}
            </span>
          </div>
        </div>

        {modes.length > 1 && (
          <div className="inline-flex rounded-xl bg-[#141625] p-1 border border-[#23263A]">
            {modes.map((m) => {
              const active = m.id === activeMode?.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    setModeId(m.id);
                    setPinnedIdx(null);
                    setHoverIdx(null);
                  }}
                  className={cn(
                    'px-2.5 py-1 text-xs font-medium rounded-lg transition-colors',
                    active ? 'bg-[#00D2FF] text-[#07090F] font-semibold' : 'text-[#9CA3AF] hover:text-[#F4F4F8]'
                  )}
                >
                  {m.label}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {data.length === 0 ? (
        <div className="h-[210px] flex items-center justify-center text-sm text-[#9CA3AF]">{emptyText}</div>
      ) : (
        <div className="relative h-[220px] pt-3 pr-12" onPointerLeave={() => setHoverIdx(null)}>
          {/* Grid hairlines */}
          {[0, 50, 100].map((pct) => (
            <div
              key={pct}
              className="absolute left-0 right-0 border-t border-dashed border-[#23263A]/80 pointer-events-none"
              style={{ bottom: `calc(28px + ${pct}% * 0.84)` }}
            >
              <span className="absolute right-0 -top-2.5 text-[12px] text-[#9CA3AF] mx-mono">
                {formatRMCompact((maxVal * pct) / 100)}
              </span>
            </div>
          ))}

          {/* Avg dashed reference line */}
          {showAvgLine && avgVal > 0 && (
            <div
              className="absolute left-0 right-11 border-t border-dashed border-[#00D2FF] transition-all duration-500 motion-reduce:transition-none pointer-events-none z-10"
              style={{ bottom: `calc(28px + ${avgPct}% * 0.84)` }}
            >
              <span className="absolute -right-11 -top-2.5 rounded bg-[#00D2FF] px-1.5 py-0.5 text-[12px] font-semibold text-[#07090F] mx-mono">
                Avg
              </span>
            </div>
          )}

          {/* Morphing bars */}
          <div className="absolute inset-0 right-12 flex items-end gap-1.5 pb-[28px]">
            {data.map((d, i) => {
              const pct = Math.max(2, (Math.max(0, d.value) / maxVal) * 84);
              const isFocused = focusedIdx === i;
              const isPinned = pinnedIdx === i;
              const isLast = i === data.length - 1;
              return (
                <button
                  key={`${activeMode.id}-${d.label}-${i}`}
                  type="button"
                  onPointerEnter={() => setHoverIdx(i)}
                  onClick={() => setPinnedIdx((p) => (p === i ? null : i))}
                  className="group relative flex-1 min-w-0 h-full flex flex-col justify-end items-center focus:outline-none"
                  aria-label={`${d.label}: ${formatRM(d.value)}`}
                >
                  <span
                    className={cn(
                      'w-full max-w-[34px] rounded-t-md transition-[height,background-color,opacity,box-shadow] duration-500 ease-[cubic-bezier(.3,1.15,.5,1)] motion-reduce:transition-none',
                      focusedIdx !== null && !isFocused && 'opacity-45',
                      isPinned && 'ring-2 ring-[#00D2FF] ring-offset-1 ring-offset-[#0B0C14]'
                    )}
                    style={{
                      height: `${pct}%`,
                      background: isFocused
                        ? accentColor
                        : isLast
                        ? 'linear-gradient(in oklch 180deg, #00D2FF, #A855F7)'
                        : '#23263A',
                    }}
                  />
                  <span
                    className={cn(
                      'absolute -bottom-6 text-[10.5px] truncate max-w-full mx-mono transition-colors',
                      isFocused ? 'text-[#F4F4F8] font-medium' : 'text-[#9CA3AF]'
                    )}
                  >
                    {d.label}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
