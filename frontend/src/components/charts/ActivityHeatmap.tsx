import React, { useState } from 'react';
import { cn, formatRM } from '@/lib/utils';

export interface HeatmapDay {
  date: string;
  label: string;
  short: string;
  count: number;
  total: number;
  level: number; // 0..4
}

interface ActivityHeatmapProps {
  title?: string;
  subtitle?: string;
  days: HeatmapDay[];
  className?: string;
}

const LEVEL_COLORS = [
  'bg-[#141625]',
  'bg-[#00D2FF]/25',
  'bg-[#00D2FF]/50',
  'bg-[#A855F7]/70',
  'bg-[#00D2FF]',
];

/**
 * Source 08 — Weekly Contribution / Activity Grid (#151):
 * 84-day (12-week x 7-day) daily spend intensity heatmap with slider and direct cell click.
 */
export function ActivityHeatmap({
  title = 'Daily spend intensity (84 days)',
  subtitle = 'Slide or click any day to inspect transaction count and spend',
  days,
  className,
}: ActivityHeatmapProps) {
  const [selectedIdx, setSelectedIdx] = useState(Math.max(0, days.length - 1));
  const clamped = Math.max(0, Math.min(selectedIdx, Math.max(0, days.length - 1)));
  const current = days[clamped];

  if (!days.length) {
    return (
      <div className={cn('mx-card p-5 text-sm text-[#9CA3AF]', className)}>
        No daily spend data available.
      </div>
    );
  }

  return (
    <div className={cn('mx-card mx-bento-card p-5 flex flex-col gap-3', className)}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-[18px] font-medium text-[#F4F4F8]">{title}</h3>
          <p className="text-xs text-[#9CA3AF] mt-0.5">{subtitle}</p>
        </div>
        {current && (
          <div className="text-right">
            <div className="text-xs text-[#9CA3AF] mx-mono">{current.label}</div>
            <div className="text-sm font-semibold text-[#00D2FF] mx-mono">
              {formatRM(current.total)} · {current.count} {current.count === 1 ? 'txn' : 'txns'}
            </div>
          </div>
        )}
      </div>

      <div
        className="grid grid-flow-col gap-1.5"
        style={{ gridTemplateColumns: 'repeat(12, minmax(0, 1fr))', gridTemplateRows: 'repeat(7, 18px)' }}
      >
        {days.map((d, i) => {
          const isChosen = i === clamped;
          return (
            <button
              key={d.date}
              type="button"
              onClick={() => setSelectedIdx(i)}
              title={`${d.label}: ${formatRM(d.total)} (${d.count} txns)`}
              aria-label={`${d.label}: ${formatRM(d.total)}`}
              className={cn(
                'rounded-[4px] transition-transform duration-150 focus:outline-none',
                LEVEL_COLORS[d.level] || LEVEL_COLORS[0],
                isChosen && 'ring-2 ring-[#F4F4F8] ring-offset-1 ring-offset-[#0B0C14] -translate-y-0.5'
              )}
            />
          );
        })}
      </div>

      <div className="flex items-center gap-3 pt-1">
        <span className="text-[13px] text-[#9CA3AF] mx-mono shrink-0">{days[0]?.short}</span>
        <input
          type="range"
          min={0}
          max={days.length - 1}
          value={clamped}
          aria-label="Inspect day in 84-day activity grid"
          aria-valuetext={current ? `${current.label}: ${formatRM(current.total)}` : ''}
          onChange={(e) => setSelectedIdx(Number(e.target.value))}
          className="w-full accent-[#00D2FF] cursor-pointer"
        />
        <span className="text-[13px] text-[#9CA3AF] mx-mono shrink-0">{days[days.length - 1]?.short}</span>
      </div>
    </div>
  );
}
