import React, { useMemo, useState } from 'react';
import { cn, formatRM, formatRMCompact } from '@/lib/utils';

export interface LineSeries {
  key: string;
  label: string;
  color: string;
  values: (number | null)[];
  dashed?: boolean;
}

interface LineChart9Props {
  title: string;
  subtitle?: string;
  labels: string[];
  series: LineSeries[];
  height?: number;
  headerRight?: React.ReactNode;
  className?: string;
}

/**
 * Source 01 — LineChart9:
 * Dot-grid background, glowing SVG line drop-shadow, High/Low/Change header stats, and interactive hover crosshair.
 */
export function LineChart9({
  title,
  subtitle,
  labels,
  series,
  height = 250,
  headerRight,
  className,
}: LineChart9Props) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const uid = useMemo(() => Math.random().toString(36).slice(2, 8), []);

  const W = 720;
  const H = height;
  const padL = 64;
  const padR = 20;
  const padT = 18;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const primary = series[0];
  const validPrimary = (primary?.values || []).filter((v): v is number => v !== null && !Number.isNaN(v));
  const high = validPrimary.length ? Math.max(...validPrimary) : 0;
  const low = validPrimary.length ? Math.min(...validPrimary) : 0;
  const firstVal = validPrimary[0] ?? 0;
  const lastVal = validPrimary[validPrimary.length - 1] ?? 0;
  const change = lastVal - firstVal;

  const { minV, maxV, paths, coordsBySeries } = useMemo(() => {
    const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null && !Number.isNaN(v)));
    const mn = all.length ? Math.min(0, ...all) : 0;
    const mx = all.length ? Math.max(100, ...all) : 100;
    const span = mx - mn || 1;
    const xOf = (i: number) =>
      labels.length <= 1 ? padL + plotW / 2 : padL + (i / (labels.length - 1)) * plotW;
    const yOf = (v: number) => padT + plotH - ((v - mn) / span) * plotH;

    const cbs: Record<string, ({ x: number; y: number; v: number } | null)[]> = {};
    const ps: Record<string, string> = {};

    series.forEach((s) => {
      const pts = s.values.map((v, i) => (v === null ? null : { x: xOf(i), y: yOf(v), v }));
      cbs[s.key] = pts;
      let d = '';
      let started = false;
      pts.forEach((pt) => {
        if (!pt) {
          started = false;
          return;
        }
        d += `${started ? ' L' : 'M'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`;
        started = true;
      });
      ps[s.key] = d;
    });
    return { minV: mn, maxV: mx, paths: ps, coordsBySeries: cbs };
  }, [series, labels, plotW, plotH]);

  const activeIdx = hoverIdx !== null ? hoverIdx : Math.max(0, labels.length - 1);

  return (
    <div className={cn('mx-card mx-bento-card p-5 space-y-4', className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-[18px] font-medium text-[#F4F4F8]">{title}</h3>
          {subtitle && <p className="text-xs text-[#9CA3AF] mt-0.5">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-3">{headerRight}</div>
      </div>

      {/* High / Low / Change stats strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-y border-[#23263A] py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-5 mx-mono">
          <div>
            <span className="text-[#9CA3AF] mr-1.5">High</span>
            <span className="text-[#F4F4F8] font-medium">{formatRM(high)}</span>
          </div>
          <div>
            <span className="text-[#9CA3AF] mr-1.5">Low</span>
            <span className="text-[#F4F4F8] font-medium">{formatRM(low)}</span>
          </div>
          <div>
            <span className="text-[#9CA3AF] mr-1.5">Change</span>
            <span className={cn('font-medium', change >= 0 ? 'text-[#10B981]' : 'text-[#F43F5E]')}>
              {formatRM(change, true)}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          {series.map((s) => {
            const pt = coordsBySeries[s.key]?.[activeIdx];
            return (
              <div key={s.key} className="flex items-center gap-1.5 mx-mono">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.color }} />
                <span className="text-[#9CA3AF]">{s.label}:</span>
                <span className="text-[#F4F4F8] font-medium">{pt ? formatRM(pt.v) : '--'}</span>
              </div>
            );
          })}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto select-none"
        onPointerLeave={() => setHoverIdx(null)}
        onPointerMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const relX = ((e.clientX - rect.left) / rect.width) * W;
          const ratio = Math.max(0, Math.min(1, (relX - padL) / plotW));
          setHoverIdx(Math.round(ratio * Math.max(0, labels.length - 1)));
        }}
      >
        <defs>
          <pattern id={`dotGrid-${uid}`} width="16" height="16" patternUnits="userSpaceOnUse">
            <circle cx="2" cy="2" r="1" fill="#23263A" opacity="0.65" />
          </pattern>
          <filter id={`lineGlow-${uid}`} x="-10%" y="-20%" width="120%" height="140%">
            <feDropShadow dx="0" dy="4" stdDeviation="4" floodColor="#00D2FF" floodOpacity="0.3" />
          </filter>
        </defs>

        <rect x={padL} y={padT} width={plotW} height={plotH} fill={`url(#dotGrid-${uid})`} rx="8" />

        {[0, 0.33, 0.66, 1].map((t, i) => {
          const y = padT + plotH * (1 - t);
          const v = minV + (maxV - minV) * t;
          return (
            <g key={i}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#23263A" opacity="0.55" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="12.5" fill="#9CA3AF" className="mx-mono">
                {formatRMCompact(v)}
              </text>
            </g>
          );
        })}

        {series.map((s, idx) => (
          <path
            key={s.key}
            d={paths[s.key]}
            fill="none"
            stroke={s.color}
            strokeWidth={idx === 0 ? 2.6 : 2}
            strokeDasharray={s.dashed ? '6 4' : undefined}
            strokeLinecap="round"
            strokeLinejoin="round"
            filter={idx === 0 ? `url(#lineGlow-${uid})` : undefined}
          />
        ))}

        {/* Active hover column & dots */}
        {labels.length > 0 && (() => {
          const x = labels.length === 1 ? padL + plotW / 2 : padL + (activeIdx / (labels.length - 1)) * plotW;
          return (
            <g>
              <line x1={x} y1={padT} x2={x} y2={padT + plotH} stroke="#00D2FF" strokeDasharray="3 3" opacity="0.55" />
              {series.map((s) => {
                const pt = coordsBySeries[s.key]?.[activeIdx];
                if (!pt) return null;
                return <circle key={s.key} cx={pt.x} cy={pt.y} r="4.5" fill={s.color} stroke="#0B0C14" strokeWidth="2" />;
              })}
            </g>
          );
        })()}

        {labels.map((lbl, i) => {
          const step = labels.length > 10 ? 2 : 1;
          if (i % step !== 0 && i !== labels.length - 1 && i !== activeIdx) return null;
          const x = labels.length <= 1 ? padL + plotW / 2 : padL + (i / (labels.length - 1)) * plotW;
          return (
            <text
              key={lbl + i}
              x={x}
              y={H - 8}
              textAnchor="middle"
              fontSize="13"
              fill={i === activeIdx ? '#00D2FF' : '#9CA3AF'}
              className="mx-mono"
            >
              {lbl}
            </text>
          );
        })}
      </svg>
    </div>
  );
}
