import React, { useEffect, useState } from 'react';
import { Download, FileText } from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { BorderGlow } from '@/components/motion/BorderGlow';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { fetchView, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';

interface ReportPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

const DATASETS = [
  { id: 'transactions', label: 'Transactions' },
  { id: 'assets', label: 'Assets' },
  { id: 'liabilities', label: 'Liabilities' },
  { id: 'investments', label: 'Investments' },
];

export function ReportPage({ onFlashes }: ReportPageProps) {
  const [year, setYear] = useState(new Date().getFullYear());
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchView('report', { year })
      .then((res) => {
        if (!active) return;
        setData(res);
        onFlashes(res.flashes);
      })
      .catch(() => {})
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [year]);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={2} />
        <SkeletonCard tall rows={4} />
      </div>
    );
  }

  const r = data?.report || {};
  const maxNw = Math.max(Math.abs(Number(r.nw_start || 0)), Math.abs(Number(r.nw_end || 0)), 1);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Yearly Report ({r.year || year})</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Annual summary, net worth delta, and PDF / CSV / JSON exports</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Report year"
            value={r.year || year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="mx-input w-32 mx-mono"
          >
            {(r.years || [year]).map((y: number) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <a href={`/report/pdf?year=${r.year || year}`} target="_blank" rel="noreferrer">
            <GlassButton
              material="tinted"
              size="md"
              className="bg-[#00D2FF] text-[#07090F] font-semibold"
              icon={<FileText className="w-4 h-4" />}
            >
              Download PDF
            </GlassButton>
          </a>
        </div>
      </div>

      <OdometerStats
        items={[
          { label: 'Yearly income', value: formatRM(r.total_income), tone: 'positive' },
          { label: 'Yearly expense', value: formatRM(r.total_expense), tone: 'negative' },
          { label: 'Net cashflow', value: formatRM(r.net_cash_flow, true), sublabel: `Savings rate ${r.savings_rate || 0}%`, tone: 'cyan' },
          {
            label: 'Net worth delta',
            value: formatRM(r.nw_change, true),
            tone: Number(r.nw_change || 0) >= 0 ? 'positive' : 'negative',
          },
        ]}
      />

      {/* Net Worth Start vs End Comparison */}
      <BorderGlow rotating className="p-6 space-y-4">
        <h2 className="text-[18px] font-medium text-[#F4F4F8]">Net worth start vs end of year</h2>
        <div className="space-y-3">
          <div className="space-y-1">
            <div className="flex justify-between text-xs mx-mono">
              <span className="text-[#9CA3AF]">Start ({r.nw_start_label})</span>
              <span className="text-[#F4F4F8] font-medium">{formatRM(r.nw_start)}</span>
            </div>
            <div className="h-3 w-full rounded-full bg-[#141625] overflow-hidden">
              <div
                className="h-full rounded-full bg-[#A855F7]"
                style={{ width: `${Math.min(100, (Math.max(0, Number(r.nw_start || 0)) / maxNw) * 100)}%` }}
              />
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex justify-between text-xs mx-mono">
              <span className="text-[#9CA3AF]">End ({r.nw_end_label})</span>
              <span className="text-[#00D2FF] font-semibold">{formatRM(r.nw_end)}</span>
            </div>
            <div className="h-3 w-full rounded-full bg-[#141625] overflow-hidden">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${Math.min(100, (Math.max(0, Number(r.nw_end || 0)) / maxNw) * 100)}%`,
                  background: 'linear-gradient(in oklch 90deg, #00D2FF, #10B981)',
                }}
              />
            </div>
          </div>
        </div>
      </BorderGlow>

      {/* Data Exports */}
      <div className="mx-card p-5 space-y-3">
        <h2 className="text-[18px] font-medium text-[#F4F4F8]">Export datasets</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {DATASETS.map((ds) => (
            <div key={ds.id} className="rounded-xl border border-[#23263A] bg-[#141625]/60 p-3.5 flex items-center justify-between gap-2">
              <span className="text-sm font-medium text-[#F4F4F8]">{ds.label}</span>
              <div className="flex items-center gap-1.5">
                <a
                  href={`/report/export?year=${r.year || year}&dataset=${ds.id}&format=csv`}
                  className="mx-btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                >
                  <Download className="w-3 h-3" /> CSV
                </a>
                <a
                  href={`/report/export?year=${r.year || year}&dataset=${ds.id}&format=json`}
                  className="mx-btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                >
                  JSON
                </a>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Monthly Breakdown Table */}
      <div className="mx-card p-5">
        <h2 className="text-[18px] font-medium text-[#F4F4F8] mb-3">Monthly summary</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[#23263A] text-left text-xs text-[#9CA3AF]">
              <th className="pb-2.5 font-medium">Month</th>
              <th className="pb-2.5 font-medium text-right">Income</th>
              <th className="pb-2.5 font-medium text-right">Expense</th>
              <th className="pb-2.5 font-medium text-right">Net flow</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#23263A]/60 mx-mono">
            {(r.monthly_rows || []).map((row: any) => (
              <tr key={row.month} className="hover:bg-[#141625]/60">
                <td className="py-2.5 text-[#F4F4F8] font-sans">{row.month}</td>
                <td className="py-2.5 text-right text-[#10B981]">{formatRM(row.income)}</td>
                <td className="py-2.5 text-right text-[#F43F5E]">{formatRM(row.expense)}</td>
                <td className={cn('py-2.5 text-right font-medium', row.net >= 0 ? 'text-[#00D2FF]' : 'text-[#F43F5E]')}>
                  {formatRM(row.net, true)}
                </td>
              </tr>
            ))}
          </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
