import React, { useMemo, useRef, useState } from 'react';
import { cn, formatRM, formatRMCompact } from '@/lib/utils';

export interface RibbonPoint {
  label: string;
  primary: number;
  secondary?: number;
}

interface ActivityRibbonProps {
  title: string;
  subtitle?: string;
  primaryLabel?: string;
  secondaryLabel?: string;
  primaryColor?: string;
  secondaryColor?: string;
  data: RibbonPoint[];
  height?: number;
  className?: string;
}

function buildSmoothPath(pts: { x: number; y: number }[]): string {
  if (pts.length === 0) return '';
  if (pts.length === 1) return `M${pts[0].x},${pts[0].y}`;
  let d = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`;
  }
  return d;
}

/**
 * Source 11 — ActivityRibbon:
 * Scrubbable smooth spline with clipped gradient fill up to the scrubber,
 * glowing vertical hairline + point dot, and full slider keyboard nav.
 */
export function ActivityRibbon({
  title,
  subtitle,
  primaryLabel = 'Income',
  secondaryLabel = 'Expense',
  primaryColor = '#10B981',
  secondaryColor = '#F43F5E',
  data,
  height = 220,
  className,
}: ActivityRibbonProps) {
  const safeData = data.length ? data : [{ label: 'Jan', primary: 0, secondary: 0 }];
  const [activeIdx, setActiveIdx] = useState(safeData.length - 1);
  const svgRef = useRef<SVGSVGElement>(null);
  const clipId = useMemo(() => `mx-rib-clip-${Math.random().toString(36).slice(2, 8)}`, []);
  const gradId = useMemo(() => `mx-rib-grad-${Math.random().toString(36).slice(2, 8)}`, []);

  const W = 640;
  const H = height;
  const padL = 56;
  const padR = 18;
  const padT = 18;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const hasSecondary = safeData.some((d) => d.secondary !== undefined);

  const { maxVal, primaryPts, secondaryPts, primaryPath, secondaryPath, areaPath } = useMemo(() => {
    const allVals = safeData.flatMap((d) => [d.primary, ...(d.secondary !== undefined ? [d.secondary] : [])]);
    const rawMax = Math.max(...allVals, 100);
    const maxV = Math.ceil(rawMax / 100) * 100;
    const xOf = (i: number) =>
      safeData.length === 1 ? padL + plotW / 2 : padL + (i / (safeData.length - 1)) * plotW;
    const yOf = (v: number) => padT + plotH - (Math.max(0, v) / maxV) * plotH;

    const pPts = safeData.map((d, i) => ({ x: xOf(i), y: yOf(d.primary) }));
    const sPts = hasSecondary ? safeData.map((d, i) => ({ x: xOf(i), y: yOf(d.secondary || 0) })) : [];
    const pPath = buildSmoothPath(pPts);
    const sPath = hasSecondary ? buildSmoothPath(sPts) : '';
    const aPath =
      pPts.length > 0
        ? `${pPath} L${pPts[pPts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${pPts[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`
        : '';
    return { maxVal: maxV, primaryPts: pPts, secondaryPts: sPts, primaryPath: pPath, secondaryPath: sPath, areaPath: aPath };
  }, [safeData, hasSecondary, plotW, plotH]);

  const clampedIdx = Math.max(0, Math.min(activeIdx, safeData.length - 1));
  const current = safeData[clampedIdx];
  const prev = clampedIdx > 0 ? safeData[clampedIdx - 1] : null;
  const deltaPct =
    prev && prev.primary > 0 ? (((current.primary - prev.primary) / prev.primary) * 100).toFixed(1) : null;
  const activePt = primaryPts[clampedIdx] || { x: padL, y: padT + plotH };
  const activeSecPt = secondaryPts[clampedIdx];

  const scrubFromClientX = (clientX: number) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const relX = ((clientX - rect.left) / rect.width) * W;
    const ratio = Math.max(0, Math.min(1, (relX - padL) / plotW));
    setActiveIdx(Math.round(ratio * (safeData.length - 1)));
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); setActiveIdx((i) => Math.max(0, i - 1)); }
    if (e.key === 'ArrowRight') { e.preventDefault(); setActiveIdx((i) => Math.min(safeData.length - 1, i + 1)); }
    if (e.key === 'Home') { e.preventDefault(); setActiveIdx(0); }
    if (e.key === 'End') { e.preventDefault(); setActiveIdx(safeData.length - 1); }
  };

  return (
    <div className={cn('mx-card mx-bento-card p-5 flex flex-col gap-3', className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-[18px] font-medium text-[#F4F4F8]">{title}</h3>
          {subtitle && <p className="text-xs text-[#9CA3AF] mt-0.5">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-4 text-xs mx-mono">
          <div className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: primaryColor }} />
            <span className="text-[#9CA3AF]">{primaryLabel}:</span>
            <span className="text-[#F4F4F8] font-medium">{formatRM(current.primary)}</span>
          </div>
          {hasSecondary && (
            <div className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: secondaryColor }} />
              <span className="text-[#9CA3AF]">{secondaryLabel}:</span>
              <span className="text-[#F4F4F8] font-medium">{formatRM(current.secondary || 0)}</span>
            </div>
          )}
          <span className="rounded-md bg-[#141625] border border-[#23263A] px-2 py-0.5 text-[#00D2FF]">
            {current.label}
            {deltaPct !== null && ` (${Number(deltaPct) >= 0 ? '+' : ''}${deltaPct}%)`}
          </span>
        </div>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        role="slider"
        tabIndex={0}
        aria-label={`${title} scrubber`}
        aria-valuemin={0}
        aria-valuemax={safeData.length - 1}
        aria-valuenow={clampedIdx}
        aria-valuetext={`${current.label}: ${formatRM(current.primary)}`}
        onKeyDown={handleKeyDown}
        onPointerMove={(e) => scrubFromClientX(e.clientX)}
        onClick={(e) => scrubFromClientX(e.clientX)}
        className="w-full h-auto cursor-crosshair select-none focus:outline-none focus-visible:ring-1 focus-visible:ring-[#00D2FF] rounded-lg"
      >
        <defs>
          <clipPath id={clipId}>
            <rect x={padL} y={0} width={Math.max(0, activePt.x - padL)} height={H} />
          </clipPath>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={primaryColor} stopOpacity="0.32" />
            <stop offset="100%" stopColor={primaryColor} stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* Horizontal grid lines */}
        {[0, 0.33, 0.66, 1].map((t, i) => {
          const y = padT + plotH * (1 - t);
          return (
            <g key={i}>
              <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#23263A" strokeDasharray={i === 0 ? undefined : '4 4'} />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="12.5" fill="#9CA3AF" className="mx-mono">
                {formatRMCompact(maxVal * t)}
              </text>
            </g>
          );
        })}

        {/* Clipped gradient area up to scrubber */}
        <path d={areaPath} fill={`url(#${gradId})`} clipPath={`url(#${clipId})`} />

        {/* Secondary curve (dashed expense) */}
        {hasSecondary && (
          <path d={secondaryPath} fill="none" stroke={secondaryColor} strokeWidth="2.2" strokeDasharray="5 4" opacity="0.9" />
        )}

        {/* Primary curve */}
        <path d={primaryPath} fill="none" stroke={primaryColor} strokeWidth="2.5" strokeLinecap="round" />

        {/* Vertical scrubber hairline */}
        <line x1={activePt.x} y1={padT} x2={activePt.x} y2={padT + plotH} stroke="#00D2FF" strokeWidth="1" strokeDasharray="3 3" opacity="0.7" />
        <circle cx={activePt.x} cy={activePt.y} r="5" fill={primaryColor} stroke="#0B0C14" strokeWidth="2.5" />
        {activeSecPt && (
          <circle cx={activeSecPt.x} cy={activeSecPt.y} r="4.5" fill={secondaryColor} stroke="#0B0C14" strokeWidth="2" />
        )}

        {/* X labels */}
        {safeData.map((d, i) => {
          const step = safeData.length > 8 ? 2 : 1;
          if (i % step !== 0 && i !== safeData.length - 1 && i !== clampedIdx) return null;
          return (
            <text
              key={d.label + i}
              x={primaryPts[i].x}
              y={H - 8}
              textAnchor="middle"
              fontSize="13"
              fill={i === clampedIdx ? '#00D2FF' : '#9CA3AF'}
              fontWeight={i === clampedIdx ? 600 : 400}
              className="mx-mono"
            >
              {d.label}
            </text>
          );
        })}
      </svg>
    </div>
  );
}
