import React, { useEffect, useState } from 'react';
import { BorderGlow } from '@/components/motion/BorderGlow';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { LineChart9 } from '@/components/charts/LineChart9';
import { MorphingBarChart } from '@/components/charts/MorphingBarChart';
import { ResplittingDonut } from '@/components/charts/ResplittingDonut';
import { fetchView, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

interface BalancePageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function BalancePage({ onFlashes }: BalancePageProps) {
  const [year, setYear] = useState<number>(new Date().getFullYear());
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchView('balance', { year })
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
        <SkeletonCard tall rows={4} />
        <SkeletonCard tall rows={2} />
      </div>
    );
  }

  if (!data) return null;

  const now = new Date();
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth() + 1;
  const selectedYear = Number(data.selected_year || year);
  const maskFuture = (arr: number[]) =>
    arr.map((val, i) => {
      const m = i + 1;
      if (selectedYear > currentYear) return null;
      if (selectedYear === currentYear && m > currentMonth) return null;
      return Number(val || 0);
    });

  const hist = data.balance_history || [];
  const assetVals = maskFuture(hist.map((h: any) => h.total_assets));
  const liabVals = maskFuture(hist.map((h: any) => h.total_liabilities));
  const nwVals = maskFuture(hist.map((h: any) => h.net_worth));

  const assetBars = (data.asset_pie_data || []).map((d: any) => ({
    label: d.name,
    value: Number(d.value || 0),
  }));
  const liabBars = (data.liability_pie_data || []).map((d: any) => ({
    label: d.name,
    value: Number(d.value || 0),
  }));

  const assetCatBars = (data.assets || []).map((c: any) => ({
    label: c.category,
    value: Number(c.subtotal || 0),
  }));

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Personal Balance</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Assets, liabilities, and net worth overview</p>
        </div>
        <select
          aria-label="Select balance year"
          value={selectedYear}
          onChange={(e) => setYear(Number(e.target.value))}
          className="mx-input w-32 mx-mono"
        >
          {(data.years || [selectedYear]).map((y: number) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      {/* Odometer KPI Strip */}
      <OdometerStats
        items={[
          { label: 'Total assets', value: formatRM(data.total_assets), tone: 'positive' },
          { label: 'Total liabilities', value: formatRM(data.total_liabilities), tone: 'negative' },
          {
            label: 'Net worth',
            value: formatRM(data.net_worth),
            tone: Number(data.net_worth || 0) >= 0 ? 'cyan' : 'negative',
          },
        ]}
      />

      {/* Exact Preserved 50/50 Side-by-Side Balance Sheet */}
      <section className="mx-card p-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          {/* Left 50%: Assets Table */}
          <div className="flex flex-col justify-between">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[#23263A]">
                    <th className="text-left py-3 px-3 text-base font-semibold text-[#10B981]">Assets</th>
                    <th className="text-right py-3 px-3 text-base font-semibold text-[#F4F4F8]">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.assets || []).map((cat: any, idx: number) => (
                    <React.Fragment key={cat.category}>
                      <tr className={cn(idx > 0 && 'border-t border-white/15')}>
                        <td className="py-3.5 px-3 font-medium text-[#F4F4F8]">{cat.category}</td>
                        <td className="py-3.5 px-3 text-right font-semibold text-[#F4F4F8] mx-mono">
                          {formatRM(cat.subtotal)}
                        </td>
                      </tr>
                      {(cat.accounts || []).map((acc: any, j: number) => (
                        <tr key={`${cat.category}-${j}`} className="hover:bg-[#141625]/60">
                          <td className="py-2.5 pl-7 pr-3 text-[#9CA3AF]">{acc.name}</td>
                          <td className="py-2.5 px-3 text-right text-[#F4F4F8] mx-mono">{formatRM(acc.amount)}</td>
                        </tr>
                      ))}
                    </React.Fragment>
                  ))}
                  {(!data.assets || data.assets.length === 0) && (
                    <tr>
                      <td colSpan={2} className="py-6 text-center text-[#9CA3AF]">No active assets</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="mt-4 pt-3 border-t border-[#23263A] flex items-center justify-between px-3">
              <span className="text-base font-semibold text-[#F4F4F8]">Total Assets</span>
              <span className="text-base font-semibold text-[#F4F4F8] mx-mono">{formatRM(data.total_assets)}</span>
            </div>
          </div>

          {/* Right 50%: Liabilities Table */}
          <div className="flex flex-col justify-between">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[#23263A]">
                    <th className="text-left py-3 px-3 text-base font-semibold text-[#F43F5E]">Liabilities</th>
                    <th className="text-right py-3 px-3 text-base font-semibold text-[#F4F4F8]">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.liabilities || []).map((cat: any, idx: number) => (
                    <React.Fragment key={cat.category}>
                      <tr className={cn(idx > 0 && 'border-t border-white/15')}>
                        <td className="py-3.5 px-3 font-medium text-[#F4F4F8]">{cat.category}</td>
                        <td className="py-3.5 px-3 text-right font-semibold text-[#F4F4F8] mx-mono">
                          {formatRM(cat.subtotal)}
                        </td>
                      </tr>
                      {(cat.accounts || []).map((acc: any, j: number) => (
                        <tr key={`${cat.category}-${j}`} className="hover:bg-[#141625]/60">
                          <td className="py-2.5 pl-7 pr-3 text-[#9CA3AF]">{acc.name}</td>
                          <td className="py-2.5 px-3 text-right text-[#F4F4F8] mx-mono">{formatRM(acc.amount)}</td>
                        </tr>
                      ))}
                    </React.Fragment>
                  ))}
                  {(!data.liabilities || data.liabilities.length === 0) && (
                    <tr>
                      <td colSpan={2} className="py-6 text-center text-[#9CA3AF]">No active liabilities</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="mt-4 pt-3 border-t border-[#23263A] flex items-center justify-between px-3">
              <span className="text-base font-semibold text-[#F4F4F8]">Total Liabilities</span>
              <span className="text-base font-semibold text-[#F4F4F8] mx-mono">{formatRM(data.total_liabilities)}</span>
            </div>
          </div>
        </div>

        {/* Full-width Net Worth Footer (.mx-glow-card strip) */}
        <BorderGlow rotating className="px-6 py-4 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-medium text-[#9CA3AF]">Net Worth</span>
          <span
            className={cn(
              'text-2xl font-semibold mx-mono',
              Number(data.net_worth || 0) >= 0 ? 'text-[#10B981]' : 'text-[#F43F5E]'
            )}
          >
            {formatRM(data.net_worth)}
          </span>
        </BorderGlow>
      </section>

      {/* Chart 1: 12-Month Assets, Liabilities & Net Worth LineChart9 */}
      <LineChart9
        title={`Assets, Liabilities & Net Worth (${selectedYear})`}
        subtitle="Historical monthly snapshots combined with current live balances"
        labels={MONTHS}
        series={[
          { key: 'nw', label: 'Net Worth', color: '#00D2FF', values: nwVals },
          { key: 'assets', label: 'Assets', color: '#10B981', values: assetVals },
          { key: 'liabilities', label: 'Liabilities', color: '#F43F5E', values: liabVals, dashed: true },
        ]}
      />

      {/* Charts 2 & 3: Asset & Liability Breakdown Morphing Bar Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <MorphingBarChart
          title="Asset breakdown"
          accentColor="#10B981"
          modes={[
            { id: 'items', label: 'Holdings', data: assetBars },
            { id: 'cats', label: 'Classes', data: assetCatBars },
          ]}
          emptyText="No assets recorded"
        />
        <MorphingBarChart
          title="Liability breakdown"
          accentColor="#F43F5E"
          modes={[{ id: 'liab', label: 'Debts', data: liabBars }]}
          emptyText="No liabilities recorded"
        />
      </div>

      {/* Charts 4 & 5: Asset & Liability Allocation Re-Splitting Donuts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ResplittingDonut
          title="Asset allocation"
          subtitle="Click any holding to toggle and re-split total"
          data={data.asset_pie_data || []}
          emptyText="No assets recorded"
        />
        <ResplittingDonut
          title="Liability allocation"
          subtitle="Click any liability to toggle and re-split total"
          data={data.liability_pie_data || []}
          emptyText="No liabilities recorded"
        />
      </div>
    </div>
  );
}
