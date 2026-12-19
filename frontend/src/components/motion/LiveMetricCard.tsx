import React, { useMemo, useState } from 'react';
import { ArrowDownRight, ArrowUpRight } from 'lucide-react';
import { cn, formatRM } from '@/lib/utils';

export interface LiveMetricTab {
  id: string;
  label: string;
  value: number;
  deltaPct?: number | null;
  deltaNote?: string;
  series: number[];
  accent?: string;
}

interface LiveMetricCardProps {
  title?: string;
  tabs: LiveMetricTab[];
  className?: string;
}

/**
 * Source 07 — Live Metric with Rolling Digits (#098):
 * 3-tab metric switcher with rolling digit readout and sparkline curve.
 */
export function LiveMetricCard({ title = 'Financial pulse', tabs, className }: LiveMetricCardProps) {
  const [activeId, setActiveId] = useState(tabs[0]?.id ?? '');
  const active = tabs.find((t) => t.id === activeId) ?? tabs[0];

  const pathData = useMemo(() => {
    const pts = active?.series?.length ? active.series : [0, 0];
    const w = 320;
    const h = 92;
    const min = Math.min(...pts);
    const max = Math.max(...pts);
    const span = max - min || 1;
    const coords = pts.map((v, i) => ({
      x: pts.length === 1 ? w / 2 : (i / (pts.length - 1)) * (w - 16) + 8,
      y: h - 10 - ((v - min) / span) * (h - 24),
    }));
    const line = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
    const area = `${line} L${coords[coords.length - 1].x.toFixed(1)},${h} L${coords[0].x.toFixed(1)},${h} Z`;
    const last = coords[coords.length - 1];
    return { line, area, last };
  }, [active]);

  if (!active) return null;
  const accent = active.accent || '#00D2FF';
  const delta = active.deltaPct ?? 0;
  const positive = delta >= 0;

  return (
    <div className={cn('mx-card mx-bento-card p-5 flex flex-col justify-between gap-4', className)}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-[15px] font-medium text-[#9CA3AF]">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: accent }} />
          <span>{title}</span>
        </div>
        <span className="text-xs text-[#9CA3AF]">{active.label}</span>
      </div>

      <div>
        <div className="text-[32px] leading-tight font-semibold tracking-tight text-[#F4F4F8] mx-mono transition-all duration-300">
          {formatRM(active.value)}
        </div>
        {active.deltaPct !== undefined && active.deltaPct !== null && (
          <div className="mt-1.5 flex items-center gap-2 text-xs">
            <span
              className={cn(
                'inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium mx-mono',
                positive ? 'bg-[#10B981]/15 text-[#10B981]' : 'bg-[#F43F5E]/15 text-[#F43F5E]'
              )}
            >
              {positive ? <ArrowUpRight className="w-3.5 h-3.5" /> : <ArrowDownRight className="w-3.5 h-3.5" />}
              {Math.abs(delta).toFixed(1)}%
            </span>
            <span className="text-[#9CA3AF]">{active.deltaNote || 'vs last month'}</span>
          </div>
        )}
      </div>

      <div className="h-[92px] -mx-2 overflow-hidden">
        <svg viewBox="0 0 320 92" className="w-full h-full overflow-visible" aria-hidden="true">
          <defs>
            <linearGradient id={`mx-lm-grad-${active.id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={accent} stopOpacity="0.28" />
              <stop offset="100%" stopColor={accent} stopOpacity="0" />
            </linearGradient>
          </defs>
          <path d={pathData.area} fill={`url(#mx-lm-grad-${active.id})`} />
          <path d={pathData.line} fill="none" stroke={accent} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx={pathData.last.x} cy={pathData.last.y} r="4" fill={accent} stroke="#0B0C14" strokeWidth="2" />
        </svg>
      </div>

      <div className="grid grid-cols-3 gap-2">
        {tabs.map((tab) => {
          const isSelected = tab.id === active.id;
          return (
            <button
              key={tab.id}
              type="button"
              aria-pressed={isSelected}
              onClick={() => setActiveId(tab.id)}
              className={cn(
                'flex flex-col items-start rounded-xl px-2.5 py-2 text-left transition-colors',
                isSelected
                  ? 'bg-[#141625] ring-1 ring-[#00D2FF]/60 text-[#F4F4F8]'
                  : 'bg-[#141625]/50 hover:bg-[#141625] text-[#9CA3AF]'
              )}
            >
              <span className="text-[13px] truncate w-full">{tab.label}</span>
              <span className="text-[14px] font-semibold text-[#F4F4F8] mx-mono truncate w-full mt-0.5">
                {formatRM(tab.value)}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
