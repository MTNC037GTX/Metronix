import React, { useCallback, useEffect, useState } from 'react';
import { Pencil } from 'lucide-react';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { FlyingSortList } from '@/components/motion/FlyingSortList';
import { Modal } from '@/components/ui/Modal';
import { fetchView, postFlaskForm, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';

interface BudgetPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function BudgetPage({ onFlashes }: BudgetPageProps) {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<any>(null);
  const [amountInput, setAmountInput] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchView('budget', { year, month });
      setData(res);
      onFlashes(res.flashes);
    } catch {
      // handled by toast/redirect in api.ts
    } finally {
      setLoading(false);
    }
  }, [year, month, onFlashes]);

  useEffect(() => {
    load();
  }, [load]);

  const handleToggleActive = async (categoryId: number) => {
    try {
      await postFlaskForm(`/budget/toggle_active/${categoryId}`, { year, month });
      await load();
    } catch {
      // handled by toast in api.ts
    }
  };

  const handleToggleFixed = async (categoryId: number) => {
    try {
      await postFlaskForm(`/budget/toggle_fixed/${categoryId}`, { year, month });
      await load();
    } catch {
      // handled by toast in api.ts
    }
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await postFlaskForm('/budget/edit', {
        category_id: editing.category_id,
        amount: amountInput,
        year,
        month,
      });
      setEditing(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={2} />
        <SkeletonCard tall rows={5} />
      </div>
    );
  }

  const items = (data?.category_budgets || []).map((c: any) => ({
    ...c,
    id: c.category_id,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Budgets</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Monthly category caps, fixed/variable tags, and active toggles</p>
        </div>
        <div className="flex items-center gap-3">
          {data?.is_past_month && (
            <span className="rounded-full bg-[#141625] border border-[#23263A] px-3 py-1 text-xs text-[#9CA3AF]">
              Historical (read-only)
            </span>
          )}
          <input
            type="month"
            aria-label="Budget month"
            value={`${year}-${String(month).padStart(2, '0')}`}
            onChange={(e) => {
              const [y, m] = e.target.value.split('-').map(Number);
              if (y && m) {
                setYear(y);
                setMonth(m);
              }
            }}
            className="mx-input w-44 mx-mono cursor-pointer"
          />
        </div>
      </div>

      <OdometerStats
        items={[
          {
            label: 'Total budgeted (active)',
            value: formatRM(data?.total_budgeted),
            sublabel: `${Number(data?.budget_change_percent || 0) >= 0 ? '+' : ''}${data?.budget_change_percent || 0}% vs last month`,
            tone: 'cyan',
          },
          {
            label: 'Total spent',
            value: formatRM(data?.total_spent),
            sublabel: `${Number(data?.spent_change_percent || 0) >= 0 ? '+' : ''}${data?.spent_change_percent || 0}% vs last month`,
            tone: 'default',
          },
          {
            label: 'Remaining budget',
            value: formatRM(data?.remaining_budget),
            sublabel: `${data?.budget_used_percent || 0}% of active budget used`,
            tone: Number(data?.remaining_budget || 0) >= 0 ? 'positive' : 'negative',
          },
        ]}
      />

      <div className="mx-card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-[18px] font-medium text-[#F4F4F8]">Category budget list</h2>
          <span className="text-xs text-[#9CA3AF]">Turn off a category to exclude it from Dashboard & totals</span>
        </div>

        <FlyingSortList
          items={items}
          rowHeight={64}
          defaultSortKey="spent"
          sortOptions={[
            { key: 'spent', label: 'Spent', compare: (a: any, b: any) => Number(a.spent) - Number(b.spent) },
            { key: 'budgeted', label: 'Budgeted', compare: (a: any, b: any) => Number(a.budgeted) - Number(b.budgeted) },
            { key: 'used', label: '% Used', compare: (a: any, b: any) => Number(a.used_percent) - Number(b.used_percent) },
            { key: 'name', label: 'Name', compare: (a: any, b: any) => String(b.category_name).localeCompare(String(a.category_name)) },
          ]}
          renderRow={(cat: any) => (
            <div className={cn('w-full grid grid-cols-12 items-center gap-3', !cat.is_active && 'opacity-50')}>
              <div className="col-span-4 min-w-0 flex items-center gap-2">
                <span className="font-medium text-sm text-[#F4F4F8] truncate">{cat.category_name}</span>
                {data?.has_is_fixed && (
                  <button
                    type="button"
                    onClick={() => handleToggleFixed(cat.category_id)}
                    className={cn(
                      'rounded-full px-2 py-0.5 text-[13px] transition-colors shrink-0',
                      cat.is_fixed
                        ? 'bg-[#A855F7]/20 text-[#A855F7]'
                        : 'bg-[#141625] text-[#9CA3AF] hover:text-[#F4F4F8]'
                    )}
                  >
                    {cat.is_fixed ? 'Fixed' : 'Variable'}
                  </button>
                )}
              </div>

              <div className="col-span-2 text-right text-sm text-[#F4F4F8] mx-mono">
                {formatRM(cat.budgeted)}
              </div>

              <div className={cn('col-span-2 text-right text-sm mx-mono', cat.spent > cat.budgeted ? 'text-[#F43F5E]' : 'text-[#F4F4F8]')}>
                {formatRM(cat.spent)}
              </div>

              <div className="col-span-2 flex flex-col items-end">
                <span className={cn('text-xs font-medium mx-mono', cat.remaining < 0 ? 'text-[#F43F5E]' : 'text-[#10B981]')}>
                  {formatRM(cat.remaining)}
                </span>
                <div className="w-20 h-1.5 rounded-full bg-[#141625] mt-1 overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.min(100, Number(cat.used_percent || 0))}%`,
                      background: cat.remaining < 0 ? '#F43F5E' : '#00D2FF',
                    }}
                  />
                </div>
              </div>

              <div className="col-span-2 flex items-center justify-end gap-2.5">
                {!data?.is_past_month && data?.has_is_active && (
                  <button
                    type="button"
                    role="switch"
                    aria-checked={Boolean(cat.is_active)}
                    aria-label={`Toggle ${cat.category_name} budget`}
                    onClick={() => handleToggleActive(cat.category_id)}
                    className={cn(
                      'relative inline-flex h-5 w-9 items-center rounded-full transition-colors',
                      cat.is_active ? 'bg-[#10B981]' : 'bg-[#23263A]'
                    )}
                  >
                    <span
                      className={cn(
                        'inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform',
                        cat.is_active ? 'translate-x-4.5' : 'translate-x-1'
                      )}
                    />
                  </button>
                )}
                {!data?.is_past_month && (
                  <button
                    type="button"
                    aria-label={`Edit ${cat.category_name} budget`}
                    onClick={() => {
                      setEditing(cat);
                      setAmountInput(String(cat.budgeted ?? 0));
                    }}
                    className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#00D2FF]"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          )}
        />
      </div>

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={`Edit budget · ${editing?.category_name || ''}`}>
        <form onSubmit={handleEditSubmit} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Monthly cap (RM)</label>
            <input
              type="number"
              step="0.01"
              min="0"
              required
              value={amountInput}
              onChange={(e) => setAmountInput(e.target.value)}
              className="mx-input mx-mono"
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button type="button" onClick={() => setEditing(null)} className="mx-btn-secondary px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" className="mx-btn-primary px-4 py-2 text-sm">
              Save budget
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
