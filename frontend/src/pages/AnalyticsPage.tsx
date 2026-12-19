import React, { useEffect, useState } from 'react';
import { AlertTriangle, Flame } from 'lucide-react';
import { GlassTabs } from '@/components/liquid-glass/glass-tabs';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { MorphingBarChart } from '@/components/charts/MorphingBarChart';
import { ActivityRibbon } from '@/components/charts/ActivityRibbon';
import { LineChart9 } from '@/components/charts/LineChart9';
import { ResplittingDonut } from '@/components/charts/ResplittingDonut';
import { ActivityHeatmap } from '@/components/charts/ActivityHeatmap';
import { fetchView, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';

function MiniSparkline({ values, color }: { values: number[]; color: string }) {
  const safe = values.length > 0 ? values : [0, 0];
  const pts = safe.length === 1 ? [safe[0], safe[0]] : safe;
  const max = Math.max(...pts, 1);
  const min = Math.min(...pts, 0);
  const span = max - min || 1;
  const W = 240;
  const H = 64;
  const padX = 6;
  const padY = 8;
  const coords = pts.map((v, i) => {
    const x = padX + (i / (pts.length - 1)) * (W - padX * 2);
    const y = H - padY - ((v - min) / span) * (H - padY * 2);
    return { x, y };
  });
  const lineD = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
  const areaD = `${lineD} L${coords[coords.length - 1].x.toFixed(1)},${(H - padY).toFixed(1)} L${coords[0].x.toFixed(1)},${(H - padY).toFixed(1)} Z`;
  const last = coords[coords.length - 1];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[68px] overflow-visible" aria-hidden="true">
      <path d={areaD} fill={color} fillOpacity={0.12} />
      <path d={lineD} fill="none" stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={last.x} cy={last.y} r={3.2} fill={color} />
    </svg>
  );
}

interface AnalyticsPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function AnalyticsPage({ onFlashes }: AnalyticsPageProps) {
  const now = new Date();
  const [period, setPeriod] = useState<'year' | 'quarter' | 'month' | 'custom'>('year');
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [quarter, setQuarter] = useState(Math.floor(now.getMonth() / 3) + 1);
  const [startDate, setStartDate] = useState(`${now.getFullYear()}-01-01`);
  const [endDate, setEndDate] = useState(now.toISOString().slice(0, 10));
  const [goalTab, setGoalTab] = useState<'in_progress' | 'completed'>('in_progress');
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchView('analytics', {
      period,
      year,
      month,
      quarter,
      start_date: period === 'custom' ? startDate : undefined,
      end_date: period === 'custom' ? endDate : undefined,
    })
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
  }, [period, year, month, quarter, startDate, endDate]);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={2} />
        <SkeletonCard tall rows={3} />
        <SkeletonCard tall rows={3} />
      </div>
    );
  }

  if (!data) return null;

  const mLabels: string[] = data.m_labels || data.month_labels || [];
  const incSeries: number[] = data.income_series || [];
  const expSeries: number[] = data.expense_series || [];
  const netSeries: number[] = data.net_series || [];
  const netCashFlow = Number(data.net_cash_flow ?? data.net_cashflow ?? 0);

  const cashflowModes = [
    { id: 'net', label: 'Net', data: mLabels.map((l, i) => ({ label: l, value: Math.max(0, Number(netSeries[i] || 0)) })) },
    { id: 'inc', label: 'Income', data: mLabels.map((l, i) => ({ label: l, value: Number(incSeries[i] || 0) })) },
    { id: 'exp', label: 'Expense', data: mLabels.map((l, i) => ({ label: l, value: Number(expSeries[i] || 0) })) },
  ];

  const incomeRibbon = mLabels.map((l, i) => ({ label: l, primary: Number(incSeries[i] || 0) }));
  const incSourceDonut = (data.income_source_names || []).map((name: string, i: number) => ({
    name,
    value: Number((data.income_source_vals || [])[i] || 0),
  }));
  const expCatDonut = (data.expense_cat_names || []).map((name: string, i: number) => ({
    name,
    value: Number((data.expense_cat_vals || [])[i] || 0),
  }));

  const goalAnalytics = (data.goal_analytics || []).filter((g: any) => {
    const isCompleted = g.status === 'Completed' || Boolean(g.completed) || Number(g.progress_pct || 0) >= 100;
    return goalTab === 'completed' ? isCompleted : !isCompleted;
  });

  return (
    <div className="space-y-7">
      {/* Header & Global Time Filter */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Analytics</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Cashflow, income, expense anomalies, budget heatmap, net worth, goals, and runway</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <GlassTabs
            aria-label="Analytics period"
            size="md"
            value={period}
            onValueChange={(v) => setPeriod(v as any)}
            options={[
              { value: 'year', label: 'Year' },
              { value: 'quarter', label: 'Quarter' },
              { value: 'month', label: 'Month' },
              { value: 'custom', label: 'Custom' },
            ]}
          />
          {period !== 'custom' && (
            <select value={year} onChange={(e) => setYear(Number(e.target.value))} className="mx-input w-28 mx-mono">
              {(data.years || [year]).map((y: number) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          )}
          {period === 'quarter' && (
            <select value={quarter} onChange={(e) => setQuarter(Number(e.target.value))} className="mx-input w-24 mx-mono">
              {[1, 2, 3, 4].map((q) => (
                <option key={q} value={q}>Q{q}</option>
              ))}
            </select>
          )}
          {period === 'month' && (
            <select value={month} onChange={(e) => setMonth(Number(e.target.value))} className="mx-input w-28 mx-mono">
              {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                <option key={m} value={m}>M{String(m).padStart(2, '0')}</option>
              ))}
            </select>
          )}
          {period === 'custom' && (
            <div className="flex items-center gap-1.5">
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="mx-input w-36 mx-mono" />
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="mx-input w-36 mx-mono" />
            </div>
          )}
        </div>
      </div>

      {/* 1. Financial Overview & Cashflow */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-[#F4F4F8]">1. Financial overview &amp; cashflow</h2>
        <OdometerStats
          items={[
            { label: 'Total income', value: formatRM(data.total_income), sublabel: `${data.income_growth >= 0 ? '+' : ''}${data.income_growth}% vs prev`, tone: 'positive' },
            { label: 'Total expense', value: formatRM(data.total_expense), sublabel: `${data.expense_growth >= 0 ? '+' : ''}${data.expense_growth}% vs prev`, tone: 'negative' },
            { label: 'Net cashflow', value: formatRM(netCashFlow, true), sublabel: `Avg ${formatRM(data.avg_daily_spending)}/day`, tone: netCashFlow >= 0 ? 'cyan' : 'negative' },
            { label: 'Savings rate benchmark', value: `${data.savings_rate ?? 0}%`, sublabel: `Target ${data.savings_benchmark ?? 20}% · ${Number(data.savings_rate || 0) >= 20 ? 'Healthy' : 'Below target'}`, tone: 'uv' },
          ]}
        />
        <div className="grid gap-4 grid-cols-1 lg:grid-cols-3">
          <MorphingBarChart
            className="lg:col-span-2"
            title="Cashflow trend (with Avg reference line)"
            modes={cashflowModes}
          />
          <ActivityHeatmap
            title="Daily spend intensity (84 days)"
            days={data.daily_heatmap || []}
          />
        </div>
      </section>

      {/* 2. Income Analytics (exact same 2:1 ratio as Expense Analytics) */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-[#F4F4F8]">2. Income analytics</h2>
          <div className="flex flex-wrap gap-2 text-xs mx-mono">
            <span className="rounded-full bg-[#141625] border border-[#23263A] px-3 py-1 text-[#9CA3AF]">
              Volatility: {data.volatility_label} (CV {data.inc_cv})
            </span>
            <span className="rounded-full bg-[#00D2FF]/15 px-3 py-1 text-[#00D2FF]">
              Top source: {data.best_income_source} ({data.top_source_share}%)
            </span>
            {data.income_dependency_risk && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[#F43F5E]/15 px-3 py-1 text-[#F43F5E]">
                <AlertTriangle className="w-3.5 h-3.5" /> Dependency risk (&gt;70%)
              </span>
            )}
          </div>
        </div>
        <div className="grid gap-4 grid-cols-1 lg:grid-cols-3">
          <ActivityRibbon
            className="lg:col-span-2"
            title="Income trend"
            subtitle="Scrub across months to inspect income inflow"
            primaryLabel="Income"
            primaryColor="#10B981"
            data={incomeRibbon}
          />
          <ResplittingDonut
            title="Income by source"
            subtitle="Click source to re-split"
            data={incSourceDonut}
          />
        </div>
      </section>

      {/* 3. Expense Analytics */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-[#F4F4F8]">3. Expense analytics</h2>
          <div className="flex flex-wrap gap-2 text-xs mx-mono">
            <span className="rounded-full bg-[#141625] border border-[#23263A] px-3 py-1 text-[#F4F4F8]">
              Fixed {data.fixed_ratio}% / Variable {data.variable_ratio}%
            </span>
            {(data.anomalies || []).length > 0 && (
              <span className="rounded-full bg-[#F59E0B]/20 px-3 py-1 text-[#F59E0B]">
                {data.anomalies.length} anomaly month(s)
              </span>
            )}
          </div>
        </div>
        <div className="grid gap-4 grid-cols-1 lg:grid-cols-3">
          <LineChart9
            className="lg:col-span-2"
            title="Expense trend & anomaly detection"
            labels={mLabels}
            series={[{ key: 'exp', label: 'Expense', color: '#F43F5E', values: expSeries }]}
          />
          <div className="mx-card mx-bento-card p-5 space-y-4">
            <h3 className="text-[18px] font-medium text-[#F4F4F8]">Top 5 expense categories</h3>
            <div className="space-y-3.5">
              {(data.top5_expenses || []).map((item: any, idx: number) => (
                <div key={item.name} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-[#F4F4F8] font-medium">{idx + 1}. {item.name}</span>
                    <span className="text-[#9CA3AF] mx-mono">{formatRM(item.amount)} ({item.share}%)</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-[#141625] overflow-hidden">
                    <div className="h-full rounded-full bg-[#F43F5E]" style={{ width: `${item.share}%` }} />
                  </div>
                </div>
              ))}
              {(!data.top5_expenses || data.top5_expenses.length === 0) && (
                <p className="text-sm text-[#9CA3AF]">No expenses recorded in this period.</p>
              )}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <ResplittingDonut
            title="Expense by category"
            subtitle="Toggle categories to inspect remaining spend"
            data={expCatDonut}
          />
          <ResplittingDonut
            title="Fixed vs variable mix"
            data={[
              { name: 'Fixed', value: Number(data.fixed_expense || 0), color: '#A855F7' },
              { name: 'Variable', value: Number(data.variable_expense || 0), color: '#F43F5E' },
            ]}
          />
        </div>
      </section>

      {/* 4. Category-Level Analytics */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <span className="w-1.5 h-5 rounded-full bg-[#00D2FF]" />
          <h2 className="text-lg font-semibold text-[#F4F4F8]">4. Category-level analytics</h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {(data.category_analytics || []).map((cat: any) => {
            const slope = Number(cat.slope || 0);
            const util = Number(cat.utilization || 0);
            const bandColor =
              cat.color_band === 'green'
                ? '#10B981'
                : cat.color_band === 'yellow'
                ? '#F59E0B'
                : '#F43F5E';
            return (
              <div key={cat.name} className="mx-card p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#F4F4F8] truncate">{cat.name}</span>
                  <span
                    className={cn(
                      'text-xs px-2.5 py-0.5 rounded-full mx-mono shrink-0',
                      slope > 0
                        ? 'bg-[#F43F5E]/15 text-[#F43F5E]'
                        : slope < 0
                        ? 'bg-[#10B981]/15 text-[#10B981]'
                        : 'bg-white/10 text-[#9CA3AF]'
                    )}
                  >
                    {slope >= 0 ? '+' : ''}
                    {slope.toFixed(1)}/mo
                  </span>
                </div>
                <div className="flex flex-wrap justify-between gap-1 text-xs text-[#9CA3AF] mx-mono">
                  <span>Actual: {formatRM(cat.actual)}</span>
                  <span>
                    Budget: {formatRM(cat.budget)} ({util}%)
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-[#141625] overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{ width: `${Math.min(100, util)}%`, backgroundColor: bandColor }}
                  />
                </div>
                <MiniSparkline values={(cat.series || []).map(Number)} color={bandColor} />
              </div>
            );
          })}
          {(!data.category_analytics || data.category_analytics.length === 0) && (
            <div className="mx-card p-5 md:col-span-2 lg:col-span-3">
              <p className="text-sm text-[#9CA3AF]">No expense categories configured.</p>
            </div>
          )}
        </div>
      </section>

      {/* 5. Budget Performance Analytics */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-5 rounded-full bg-[#F59E0B]" />
            <h2 className="text-lg font-semibold text-[#F4F4F8]">5. Budget performance analytics</h2>
          </div>
          {(data.chronic_overspend || []).length > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#F43F5E]/15 px-3 py-1 text-xs text-[#F43F5E]">
              <Flame className="w-3.5 h-3.5" />
              <span>Chronic overspend (3+ months): {data.chronic_overspend.join(', ')}</span>
            </span>
          )}
        </div>

        {/* 3 Budget KPI Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="mx-card p-5">
            <p className="text-sm text-[#9CA3AF]">Period actual / budget</p>
            <p className="text-xl font-semibold text-[#F4F4F8] mt-1.5 mx-mono">
              {formatRM(data.total_budgeted_actual)} / {formatRM(data.total_period_budget)}
            </p>
          </div>
          <div className="mx-card p-5">
            <p className="text-sm text-[#9CA3AF]">Overspend</p>
            <p className="text-xl font-semibold text-[#F43F5E] mt-1.5 mx-mono">
              {formatRM(data.overspend_amount)}
            </p>
          </div>
          <div className="mx-card p-5">
            <p className="text-sm text-[#9CA3AF]">Underspend</p>
            <p className="text-xl font-semibold text-[#10B981] mt-1.5 mx-mono">
              {formatRM(data.underspend_amount)}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Budget vs Actual by Category */}
          <div className="mx-card p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[18px] font-medium text-[#F4F4F8]">Budget vs. actual by category</h3>
              <div className="flex flex-wrap items-center gap-3 text-xs text-[#9CA3AF]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-[#00D2FF]" /> Budget
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-[#10B981]" />
                    <span className="h-2.5 w-2.5 rounded-sm bg-[#F43F5E]" />
                  </span>
                  Actual (Under / Over)
                </span>
              </div>
            </div>
            <div className="space-y-3.5 max-h-[340px] overflow-y-auto pr-1">
              {(() => {
                const cats = (data.category_analytics || []).filter((c: any) => c.budget_active !== false);
                const maxVal = Math.max(
                  ...cats.flatMap((c: any) => [Number(c.budget || 0), Number(c.actual || 0)]),
                  1
                );
                if (cats.length === 0) {
                  return <p className="text-sm text-[#9CA3AF]">No active budgets for this period.</p>;
                }
                return cats.map((c: any) => {
                  const bVal = Number(c.budget || 0);
                  const aVal = Number(c.actual || 0);
                  const bPct = Math.max(bVal > 0 ? 2 : 0, (bVal / maxVal) * 100);
                  const aPct = Math.max(aVal > 0 ? 2 : 0, (aVal / maxVal) * 100);
                  const over = bVal > 0 && aVal > bVal;
                  return (
                    <div key={c.name} className="space-y-1.5">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-[#F4F4F8] truncate">{c.name}</span>
                        <span className="text-[#9CA3AF] mx-mono shrink-0">
                          {formatRM(aVal)} / {formatRM(bVal)}
                        </span>
                      </div>
                      <div className="space-y-1">
                        <div className="h-2 w-full rounded-full bg-[#141625] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#00D2FF]/80"
                            style={{ width: `${bPct}%` }}
                          />
                        </div>
                        <div className="h-2 w-full rounded-full bg-[#141625] overflow-hidden">
                          <div
                            className={cn('h-full rounded-full', over ? 'bg-[#F43F5E]' : 'bg-[#10B981]')}
                            style={{ width: `${aPct}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  );
                });
              })()}
            </div>
          </div>

          {/* 6-Month Utilization Heatmap */}
          <div className="mx-card p-5">
            <h3 className="text-[18px] font-medium text-[#F4F4F8] mb-3">6-month utilization heatmap</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[#23263A] text-[#9CA3AF]">
                  <th className="py-2 text-left font-medium">Category</th>
                  {(data.hm_month_labels || []).map((lbl: string) => (
                    <th key={lbl} className="py-2 text-center font-medium mx-mono">
                      {lbl}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#23263A]/60">
                {(data.budget_heatmap || []).map((row: any) => (
                  <tr key={row.name}>
                    <td className="py-2 pr-3 font-medium text-[#F4F4F8] whitespace-nowrap">
                      {row.name}
                      {row.chronic && (
                        <span
                          className="ml-1 text-[#F43F5E] font-bold"
                          title="Chronic overspend (3+ months)"
                        >
                          !
                        </span>
                      )}
                    </td>
                    {(row.cells || []).map((c: any, idx: number) => (
                      <td key={idx} className="py-1.5 px-1 text-center mx-mono">
                        <span
                          className={cn(
                            'inline-block w-full rounded py-1 font-medium',
                            c.band === 'green'
                              ? 'bg-[#10B981]/20 text-[#10B981]'
                              : c.band === 'yellow'
                              ? 'bg-[#F59E0B]/20 text-[#F59E0B]'
                              : 'bg-[#F43F5E]/20 text-[#F43F5E]'
                          )}
                        >
                          {Math.round(c.pct)}%
                        </span>
                      </td>
                    ))}
                  </tr>
                ))}
                {(!data.budget_heatmap || data.budget_heatmap.length === 0) && (
                  <tr>
                    <td colSpan={(data.hm_month_labels || []).length + 1} className="py-6 text-center text-[#9CA3AF]">
                      No monthly budget utilization records yet.
                    </td>
                  </tr>
                )}
              </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Asset & Net Worth Analytics */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-5 rounded-full bg-[#10B981]" />
            <h2 className="text-lg font-semibold text-[#F4F4F8]">6. Asset &amp; net worth analytics</h2>
          </div>
          <div className="flex flex-wrap gap-2 text-xs mx-mono">
            <span className="rounded-full bg-[#141625] border border-[#23263A] px-3 py-1 text-[#F4F4F8]">
              Net Worth: {formatRM(data.current_net_worth)}
            </span>
            <span
              className={cn(
                'rounded-full px-3 py-1',
                Number(data.nw_change || 0) >= 0
                  ? 'bg-[#10B981]/15 text-[#10B981]'
                  : 'bg-[#F43F5E]/15 text-[#F43F5E]'
              )}
            >
              Change: {formatRM(data.nw_change, true)} ({Number(data.nw_growth_rate || 0) >= 0 ? '+' : ''}
              {Number(data.nw_growth_rate || 0).toFixed(1)}%)
            </span>
          </div>
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <LineChart9
            className="lg:col-span-2"
            title="Net worth trajectory"
            labels={data.nw_labels || []}
            series={[{ key: 'nw', label: 'Net Worth', color: '#00D2FF', values: data.nw_values || [] }]}
          />
          <ResplittingDonut
            title="Asset class breakdown"
            data={data.asset_class_breakdown || []}
          />
        </div>
      </section>

      {/* 7 & 8. Goal Analytics (In Progress / Completed) + Risk & Cash Runway */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="mx-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[18px] font-semibold text-[#F4F4F8]">7. Financial goal analytics</h2>
            <GlassTabs
              aria-label="Filter goals"
              size="sm"
              value={goalTab}
              onValueChange={(v) => setGoalTab(v as 'in_progress' | 'completed')}
              options={[
                { value: 'in_progress', label: 'In Progress' },
                { value: 'completed', label: 'Completed' },
              ]}
            />
          </div>
          <div className="space-y-3 max-h-[220px] overflow-y-auto pr-1.5">
            {goalAnalytics.map((g: any) => (
              <div key={g.name} className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-medium text-[#F4F4F8] truncate">{g.name}</span>
                    {g.status && (
                      <span
                        className={cn(
                          'rounded-full px-2 py-0.5 text-[11px] font-medium shrink-0',
                          g.status === 'Completed'
                            ? 'bg-[#00D2FF]/15 text-[#00D2FF]'
                            : g.status === 'On Track'
                            ? 'bg-[#10B981]/15 text-[#10B981]'
                            : 'bg-[#F43F5E]/15 text-[#F43F5E]'
                        )}
                      >
                        {g.status}
                      </span>
                    )}
                  </div>
                  <span className="text-[#00D2FF] mx-mono shrink-0">
                    {formatRM(g.current)} / {formatRM(g.target)} ({g.progress_pct}%)
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-[#141625] overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.min(100, Number(g.progress_pct || 0))}%`,
                      background: 'linear-gradient(in oklch 90deg, #00D2FF, #A855F7)',
                    }}
                  />
                </div>
                <div className="text-[12px] text-[#9CA3AF] mx-mono">
                  Remaining {formatRM(g.remaining)} · Req. {formatRM(g.req_monthly)}/mo · Forecast: {g.forecast_label || '--'}
                </div>
              </div>
            ))}
            {goalAnalytics.length === 0 && (
              <p className="text-sm text-[#9CA3AF]">No goals in this view.</p>
            )}
          </div>
        </div>

        <div className="mx-card p-5 space-y-4">
          <h2 className="text-[18px] font-semibold text-[#F4F4F8]">8. Risk &amp; stability</h2>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-[#141625] border border-[#363E62] p-4">
              <div className="text-xs text-[#9CA3AF]">Cash runway</div>
              <div className="text-2xl font-semibold text-[#00D2FF] mx-mono mt-1">
                {data.cash_runway_months != null ? `${data.cash_runway_months} months` : '--'}
              </div>
            </div>
            <div className="rounded-xl bg-[#141625] border border-[#363E62] p-4">
              <div className="text-xs text-[#9CA3AF]">Avg daily spending</div>
              <div className="text-2xl font-semibold text-[#F4F4F8] mx-mono mt-1">
                {formatRM(data.avg_daily_spending)}
              </div>
            </div>
            <div className="rounded-xl bg-[#141625] border border-[#363E62] p-4">
              <div className="text-xs text-[#9CA3AF]">Fixed expense ratio</div>
              <div className="text-lg font-semibold text-[#A855F7] mx-mono mt-1">
                {data.fixed_ratio ?? 0}% fixed / {data.variable_ratio ?? 0}% var
              </div>
            </div>
            <div className="rounded-xl bg-[#141625] border border-[#363E62] p-4">
              <div className="text-xs text-[#9CA3AF]">Spending anomalies</div>
              <div className="text-lg font-semibold text-[#F59E0B] mx-mono mt-1">
                {(data.anomalies || []).length} month(s)
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
