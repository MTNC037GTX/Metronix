import React, { useMemo, useState } from 'react';
import { cn, formatRM } from '@/lib/utils';

export interface DonutSlice {
  name: string;
  value: number;
  color?: string;
}

interface ResplittingDonutProps {
  title: string;
  subtitle?: string;
  data: DonutSlice[];
  centerOverride?: { label: string; value: string; sub?: string; danger?: boolean };
  belowChart?: React.ReactNode;
  emptyText?: string;
  className?: string;
}

const PALETTE = ['#00D2FF', '#A855F7', '#10B981', '#F59E0B', '#38BDF8', '#F43F5E', '#818CF8', '#2DD4BF'];

/**
 * Source 06 — Donut That Re-Splits (#097):
 * Interactive SVG donut where hovering thickens a slice and clicking a legend item
 * toggles it off and smoothly re-splits the remaining circle & rolls the total.
 */
export function ResplittingDonut({
  title,
  subtitle,
  data,
  centerOverride,
  belowChart,
  emptyText = 'No breakdown data',
  className,
}: ResplittingDonutProps) {
  const [disabled, setDisabled] = useState<Set<string>>(new Set());
  const [hovered, setHovered] = useState<string | null>(null);

  const colored = useMemo(
    () =>
      data
        .filter((d) => Number(d.value) > 0)
        .map((d, i) => ({
          ...d,
          value: Number(d.value),
          color: d.color || PALETTE[i % PALETTE.length],
        })),
    [data]
  );

  const activeSlices = useMemo(
    () => colored.filter((d) => !disabled.has(d.name)),
    [colored, disabled]
  );

  const activeTotal = useMemo(
    () => activeSlices.reduce((sum, d) => sum + d.value, 0),
    [activeSlices]
  );

  const R = 96;
  const C = 2 * Math.PI * R;

  const segments = useMemo(() => {
    let offset = 0;
    return activeSlices.map((s) => {
      const share = activeTotal > 0 ? s.value / activeTotal : 0;
      const len = Math.max(0, share * C - 3);
      const seg = { ...s, share, len, offset };
      offset += share * C;
      return seg;
    });
  }, [activeSlices, activeTotal, C]);

  const toggleSlice = (name: string) => {
    setDisabled((prev) => {
      const next = new Set(prev);
      if (next.has(name)) {
        next.delete(name);
      } else if (colored.length - next.size > 1) {
        next.add(name);
      }
      return next;
    });
  };

  const hoveredSlice = segments.find((s) => s.name === hovered);

  return (
    <div className={cn('mx-card mx-bento-card p-5 flex flex-col gap-4', className)}>
      <div>
        <h3 className="text-[18px] font-medium text-[#F4F4F8]">{title}</h3>
        {subtitle && <p className="text-xs text-[#9CA3AF] mt-0.5">{subtitle}</p>}
      </div>

      {colored.length === 0 ? (
        <div className="h-[220px] flex items-center justify-center text-sm text-[#9CA3AF]">{emptyText}</div>
      ) : (
        <>
          <div className="relative mx-auto w-[244px] h-[244px]">
            <svg viewBox="0 0 244 244" className="w-full h-full -rotate-90 overflow-visible">
              <circle cx="122" cy="122" r={R} fill="none" stroke="#141625" strokeWidth="20" />
              {segments.map((seg) => {
                const isHover = hovered === seg.name;
                return (
                  <circle
                    key={seg.name}
                    cx="122"
                    cy="122"
                    r={R}
                    fill="none"
                    stroke={seg.color}
                    strokeWidth={isHover ? 26 : 20}
                    strokeDasharray={`${seg.len} ${C}`}
                    strokeDashoffset={-seg.offset}
                    strokeLinecap="butt"
                    opacity={hovered && !isHover ? 0.35 : 1}
                    className="cursor-pointer transition-[stroke-dasharray,stroke-dashoffset,stroke-width,opacity] duration-500 ease-[cubic-bezier(.3,1.1,.4,1)] motion-reduce:transition-none"
                    onPointerEnter={() => setHovered(seg.name)}
                    onPointerLeave={() => setHovered(null)}
                    onClick={() => toggleSlice(seg.name)}
                  />
                );
              })}
            </svg>
            <div className="pointer-events-none absolute inset-9 px-2 flex flex-col items-center justify-center text-center">
              {hoveredSlice ? (
                <>
                  <span className="text-[13px] text-[#9CA3AF] truncate max-w-[152px]">{hoveredSlice.name}</span>
                  <span className="text-[17px] leading-tight font-semibold text-[#F4F4F8] mx-mono mt-0.5 max-w-[156px] truncate">
                    {formatRM(hoveredSlice.value)}
                  </span>
                  <span className="text-[13px] font-medium text-[#00D2FF] mx-mono">
                    {(hoveredSlice.share * 100).toFixed(1)}%
                  </span>
                </>
              ) : centerOverride ? (
                <>
                  <span className="text-[13px] text-[#9CA3AF] truncate max-w-[152px]">{centerOverride.label}</span>
                  <span
                    className={cn(
                      'text-[17px] leading-tight font-semibold mx-mono mt-0.5 max-w-[156px] truncate',
                      centerOverride.danger ? 'text-[#F43F5E]' : 'text-[#F4F4F8]'
                    )}
                  >
                    {centerOverride.value}
                  </span>
                  {centerOverride.sub && (
                    <span className="text-[13px] text-[#9CA3AF] mx-mono truncate max-w-[152px]">{centerOverride.sub}</span>
                  )}
                </>
              ) : (
                <>
                  <span className="text-[13px] text-[#9CA3AF]">Active total</span>
                  <span className="text-[17px] leading-tight font-semibold text-[#F4F4F8] mx-mono mt-0.5 max-w-[156px] truncate">
                    {formatRM(activeTotal)}
                  </span>
                  <span className="text-[13px] text-[#9CA3AF] mx-mono">{activeSlices.length} items</span>
                </>
              )}
            </div>
          </div>

          {belowChart}

          <div className="grid grid-cols-2 gap-1.5 max-h-[156px] overflow-y-auto pr-0.5">
            {colored.map((item) => {
              const isOff = disabled.has(item.name);
              const pct = !isOff && activeTotal > 0 ? ((item.value / activeTotal) * 100).toFixed(0) : '0';
              return (
                <button
                  key={item.name}
                  type="button"
                  aria-pressed={!isOff}
                  onPointerEnter={() => !isOff && setHovered(item.name)}
                  onPointerLeave={() => setHovered(null)}
                  onClick={() => toggleSlice(item.name)}
                  className={cn(
                    'flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors',
                    isOff
                      ? 'bg-[#141625]/40 opacity-45'
                      : hovered === item.name
                      ? 'bg-[#1d2036] text-[#F4F4F8]'
                      : 'bg-[#141625] text-[#F4F4F8] hover:bg-[#1a1d30]'
                  )}
                >
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-[3px] border"
                    style={{
                      backgroundColor: isOff ? 'transparent' : item.color,
                      borderColor: item.color,
                    }}
                  />
                  <span className={cn('truncate flex-1', isOff && 'line-through')}>{item.name}</span>
                  <span className="text-[13px] text-[#9CA3AF] mx-mono">{pct}%</span>
                </button>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
