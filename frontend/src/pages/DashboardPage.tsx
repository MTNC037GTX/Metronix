import React, { useEffect, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Plus } from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { BorderGlow } from '@/components/motion/BorderGlow';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { LiveMetricCard } from '@/components/motion/LiveMetricCard';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { ActivityRibbon } from '@/components/charts/ActivityRibbon';
import { ResplittingDonut } from '@/components/charts/ResplittingDonut';
import { fetchView, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';
import type { PageId } from '@/components/layout/AppShell';

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

interface DashboardPageProps {
  onNavigate: (page: PageId) => void;
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function DashboardPage({ onNavigate, onFlashes }: DashboardPageProps) {
  const [year, setYear] = useState<number>(new Date().getFullYear());
  const [month, setMonth] = useState<number>(new Date().getMonth() + 1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchView('dashboard', { year, month })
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
  }, [year, month]);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <SkeletonCard className="lg:col-span-2" rows={3} />
          <SkeletonCard rows={4} />
        </div>
        <SkeletonCard tall rows={2} />
      </div>
    );
  }

  if (!data) return null;

  const totalBudget = Number(data.budget_summary?.total_budget || 0);
  const totalSpent = Number(data.budget_summary?.total_spent || 0);
  const budgetLeft = totalBudget - totalSpent;
  const isOverBudget = budgetLeft < 0;

  const ribbonData = (data.income_expense || []).map((row: any) => ({
    label: row.month,
    primary: Number(row.income || 0),
    secondary: Number(row.expense || 0),
  }));

  const activeBudgetRows = (data.budget_categories || []).filter(
    (c: any) => Number(c.budget) > 0 || Number(c.spent) > 0
  );
  const budgetDonutSlices = activeBudgetRows.map((c: any) => ({
    name: c.name,
    value: Math.max(Number(c.spent || 0), 0.01),
  }));

  const netSeries = (data.income_expense || []).map((r: any) => Number(r.income || 0) - Number(r.expense || 0));
  const incomeSeries = (data.income_expense || []).map((r: any) => Number(r.income || 0));
  const expenseSeries = (data.income_expense || []).map((r: any) => Number(r.expense || 0));

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Financial Dashboard</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Liquidity, monthly cashflow, budget countdown, and active goals</p>
        </div>
        <div className="flex items-center gap-3">
          <select
            aria-label="Filter month"
            value={data.selected_month ?? month}
            onChange={(e) => setMonth(Number(e.target.value))}
            className="mx-input w-36"
          >
            {MONTHS.map((m, i) => (
              <option key={m} value={i + 1}>
                {m}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter year"
            value={data.selected_year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="mx-input w-32 mx-mono"
          >
            {(data.years || [year]).map((y: number) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          <GlassButton
            material="tinted"
            size="md"
            className="bg-[#00D2FF] text-[#07090F] font-semibold"
            icon={<Plus className="w-4 h-4" />}
            onClick={() => onNavigate('transaction')}
          >
            Add transaction
          </GlassButton>
        </div>
      </div>

      {/* Bento Top Row */}
      <div className="grid gap-4 grid-cols-1 lg:grid-cols-3">
        <div className="lg:col-span-2 flex flex-col gap-4">
          {/* Focal Liquid Assets Hero Card (.mx-glow-card) */}
          <BorderGlow rotating className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <span className="text-xs font-medium text-[#9CA3AF]">Liquid assets</span>
                <div className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#F4F4F8] mx-mono mt-1">
                  {formatRM(data.liquid_balance)}
                </div>
                <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-[#9CA3AF] mx-mono">
                  <span>
                    Total balance: <strong className="text-[#F4F4F8] font-medium">{formatRM(data.total_balance)}</strong>
                  </span>
                  <span>
                    Non-liquid assets: <strong className="text-[#F4F4F8] font-medium">{formatRM(data.non_liquid_balance)}</strong>
                  </span>
                </div>
              </div>

              <span
                className={cn(
                  'inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium mx-mono',
                  Number(data.percent_change) >= 0
                    ? 'bg-[#10B981]/15 text-[#10B981]'
                    : 'bg-[#F43F5E]/15 text-[#F43F5E]'
                )}
              >
                {Number(data.percent_change) >= 0 ? (
                  <ArrowUpRight className="w-3.5 h-3.5" />
                ) : (
                  <ArrowDownRight className="w-3.5 h-3.5" />
                )}
                {Math.abs(Number(data.percent_change || 0)).toFixed(1)}% vs last month
              </span>
            </div>

            <div className="mt-5 pt-4 border-t border-[#23263A]">
              <OdometerStats
                className="border-0 bg-transparent"
                items={[
                  {
                    label: 'Monthly income',
                    value: formatRM(data.income),
                    sublabel: `${Number(data.income_change) >= 0 ? '+' : ''}${data.income_change}% vs last month`,
                    tone: 'positive',
                  },
                  {
                    label: 'Monthly expense',
                    value: formatRM(data.expense),
                    sublabel: `${Number(data.expense_change) >= 0 ? '+' : ''}${data.expense_change}% vs last month`,
                    tone: 'negative',
                  },
                  {
                    label: 'Monthly net flow',
                    value: formatRM(Number(data.income || 0) - Number(data.expense || 0), true),
                    sublabel: `${MONTHS[Number(data.selected_month ?? month) - 1]?.slice(0, 3) || ''} ${data.selected_year}`,
                    tone: Number(data.income || 0) >= Number(data.expense || 0) ? 'cyan' : 'negative',
                  },
                ]}
              />
            </div>
          </BorderGlow>

          {/* Source 11: Scrubbable Income vs Expense Spline */}
          <ActivityRibbon
            title={`Income vs Expense (${data.selected_year})`}
            subtitle="Hover, click, or use arrow keys to scrub monthly figures"
            data={ribbonData}
          />
        </div>

        {/* Right Column: Budget Utilization Re-Splitting Donut + Live Metric Pulse */}
        <div className="flex flex-col gap-4">
          <ResplittingDonut
            title="Budget utilization"
            subtitle="Active monthly budgets · click legend to re-split"
            data={
              budgetDonutSlices.length
                ? budgetDonutSlices
                : totalBudget > 0
                ? [
                    { name: 'Spent', value: totalSpent, color: '#F43F5E' },
                    { name: 'Remaining', value: Math.max(0, budgetLeft), color: '#00D2FF' },
                  ]
                : []
            }
            centerOverride={{
              label: isOverBudget ? 'Over budget' : 'Budget left',
              value: formatRM(Math.abs(budgetLeft)),
              sub: totalBudget > 0 ? `of ${formatRM(totalBudget)}` : 'No active budget',
              danger: isOverBudget,
            }}
            belowChart={
              activeBudgetRows.length > 0 ? (
                <div className="space-y-1.5 max-h-[160px] overflow-y-auto pr-0.5">
                  {activeBudgetRows.map((c: any) => {
                    const catBudget = Number(c.budget || 0);
                    const catLeft = catBudget - Number(c.spent || 0);
                    const catOver = catLeft < 0;
                    return (
                      <div
                        key={c.name}
                        className="flex items-center justify-between gap-2 rounded-lg bg-[#141625]/70 px-3 py-1.5 text-xs"
                      >
                        <span className="text-[#F4F4F8] font-medium truncate">{c.name}</span>
                        <span className="mx-mono shrink-0">
                          <span className={cn('font-semibold', catOver ? 'text-[#F43F5E]' : 'text-[#10B981]')}>
                            {formatRM(catLeft)}
                          </span>
                          <span className="text-[#9CA3AF] mx-1">/</span>
                          <span className="text-[#F4F4F8]">{formatRM(catBudget)}</span>
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : null
            }
            emptyText="No active monthly budgets configured"
          />

          <LiveMetricCard
            title="Cashflow pulse"
            tabs={[
              {
                id: 'liquid',
                label: 'Liquid',
                value: Number(data.liquid_balance || 0),
                deltaPct: Number(data.percent_change || 0),
                series: netSeries,
                accent: '#00D2FF',
              },
              {
                id: 'income',
                label: 'Income',
                value: Number(data.income || 0),
                deltaPct: Number(data.income_change || 0),
                series: incomeSeries,
                accent: '#10B981',
              },
              {
                id: 'expense',
                label: 'Expense',
                value: Number(data.expense || 0),
                deltaPct: Number(data.expense_change || 0),
                series: expenseSeries,
                accent: '#A855F7',
              },
            ]}
          />
        </div>
      </div>

      {/* Bottom Row: Quiet Recent Transactions Table + Active Goals */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="mx-card p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-[18px] font-medium text-[#F4F4F8]">Recent transactions</h2>
            <button
              type="button"
              onClick={() => onNavigate('transaction')}
              className="text-xs font-medium text-[#00D2FF] hover:underline"
            >
              View all
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#23263A] text-left text-xs text-[#9CA3AF]">
                  <th className="pb-2.5 font-medium">Date</th>
                  <th className="pb-2.5 font-medium">Description</th>
                  <th className="pb-2.5 font-medium">Category</th>
                  <th className="pb-2.5 font-medium text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#23263A]/60">
                {(data.transactions || []).map((t: any, i: number) => (
                  <tr key={i} className="hover:bg-[#141625]/60 transition-colors">
                    <td className="py-3 text-xs text-[#9CA3AF] mx-mono whitespace-nowrap">{t.date}</td>
                    <td className="py-3 text-[#F4F4F8]">{t.description || '--'}</td>
                    <td className="py-3 text-xs text-[#9CA3AF]">{t.type === 'transfer' ? 'Transfer' : t.category || '--'}</td>
                    <td
                      className={cn(
                        'py-3 text-right font-medium mx-mono whitespace-nowrap',
                        t.type === 'income'
                          ? 'text-[#10B981]'
                          : t.type === 'expense'
                          ? 'text-[#F43F5E]'
                          : 'text-[#00D2FF]'
                      )}
                    >
                      {t.type === 'income' ? '+' : t.type === 'expense' ? '-' : ''}
                      {formatRM(Math.abs(Number(t.amount || 0)))}
                    </td>
                  </tr>
                ))}
                {(!data.transactions || data.transactions.length === 0) && (
                  <tr>
                    <td colSpan={4} className="py-8 text-center text-sm text-[#9CA3AF]">
                      No recent transactions
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="mx-card p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-[18px] font-medium text-[#F4F4F8]">Active goals</h2>
            <button
              type="button"
              onClick={() => onNavigate('goals')}
              className="text-xs font-medium text-[#00D2FF] hover:underline"
            >
              Manage
            </button>
          </div>
          <div className="space-y-4">
            {(data.goals || []).map((g: any, i: number) => (
              <div key={i} className="space-y-1.5">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-medium text-[#F4F4F8] truncate">{g.name}</span>
                  <span className="text-xs text-[#00D2FF] mx-mono">{g.progress_percent}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-[#141625] overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.min(100, Number(g.progress_percent || 0))}%`,
                      background: 'linear-gradient(in oklch 90deg, #00D2FF, #A855F7)',
                    }}
                  />
                </div>
                <div className="flex justify-between text-xs text-[#9CA3AF] mx-mono">
                  <span>{formatRM(g.current_amount)}</span>
                  <span>{formatRM(g.target_amount)}</span>
                </div>
              </div>
            ))}
            {(!data.goals || data.goals.length === 0) && (
              <p className="py-6 text-center text-sm text-[#9CA3AF]">No active in-progress goals</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
