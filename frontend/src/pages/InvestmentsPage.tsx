import React, { useCallback, useEffect, useState } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { FlyingSortList } from '@/components/motion/FlyingSortList';
import { ResplittingDonut } from '@/components/charts/ResplittingDonut';
import { ConfirmModal, Modal } from '@/components/ui/Modal';
import { fetchView, postFlaskForm, type FlashMsg } from '@/lib/api';
import { cn, formatRM, formatRMCompact } from '@/lib/utils';

interface InvestmentsPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function InvestmentsPage({ onFlashes }: InvestmentsPageProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [deleteTarget, setDeleteTarget] = useState<any>(null);
  const [hoveredHoldingIdx, setHoveredHoldingIdx] = useState<number | null>(null);
  const [form, setForm] = useState({
    name: '',
    investment_type: 'stock',
    quantity: '1',
    cost_basis: '',
    current_value: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchView('investment');
      setData(res);
      onFlashes(res.flashes);
    } catch {
      // handled by toast/redirect in api.ts
    } finally {
      setLoading(false);
    }
  }, [onFlashes]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await postFlaskForm('/investment/add', form);
      setAddOpen(false);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await postFlaskForm(`/investment/edit/${editing.id}`, form);
      setEditing(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await postFlaskForm(`/investment/delete/${id}`, {});
      setDeleteTarget(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={2} />
        <SkeletonCard tall rows={4} />
      </div>
    );
  }

  const s = data?.summary || {};
  const holdings = data?.holdings || [];
  const openHoldings = holdings.filter((h: any) => !h.is_realized);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Investments</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Portfolio holdings, allocation, and realized vs unrealized gains</p>
        </div>
        <GlassButton
          material="tinted"
          size="md"
          className="bg-[#00D2FF] text-[#07090F] font-semibold"
          icon={<Plus className="w-4 h-4" />}
          onClick={() => {
            setForm({ name: '', investment_type: 'stock', quantity: '1', cost_basis: '', current_value: '' });
            setAddOpen(true);
          }}
        >
          Add holding
        </GlassButton>
      </div>

      <OdometerStats
        items={[
          { label: 'Portfolio value', value: formatRM(s.total_value), sublabel: `${s.open_count || 0} open holdings`, tone: 'cyan' },
          {
            label: 'Unrealized gain',
            value: formatRM(s.unrealized_gain, true),
            sublabel: `${Number(s.unrealized_pct || 0) >= 0 ? '+' : ''}${s.unrealized_pct || 0}% on cost`,
            tone: Number(s.unrealized_gain || 0) >= 0 ? 'positive' : 'negative',
          },
          {
            label: 'Realized gain',
            value: formatRM(s.realized_gain, true),
            sublabel: `${s.closed_count || 0} closed positions`,
            tone: Number(s.realized_gain || 0) >= 0 ? 'positive' : 'negative',
          },
          { label: 'Open cost basis', value: formatRM(s.total_cost), sublabel: 'Synced with Portfolio account', tone: 'default' },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <ResplittingDonut
          title="Allocation by asset class"
          subtitle="Click any class to re-split portfolio"
          data={data?.allocation_data || []}
          emptyText="Add open holdings to view allocation"
        />

        <div className="lg:col-span-2 mx-card mx-bento-card p-5 flex flex-col gap-4">
          {(() => {
            const hovered = hoveredHoldingIdx !== null ? openHoldings[hoveredHoldingIdx] : null;
            const maxVal = Math.max(
              ...openHoldings.flatMap((h: any) => [Number(h.current_value || 0), Number(h.cost_basis || 0)]),
              1
            );
            return (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-[18px] font-medium text-[#F4F4F8]">Portfolio holdings valuation vs cost basis</h3>
                    <p className="text-xs text-[#9CA3AF] mt-0.5 mx-mono">
                      {hovered
                        ? `${hovered.name} · Value ${formatRM(hovered.current_value)} vs Cost ${formatRM(hovered.cost_basis)} (${formatRM(hovered.gain_loss, true)})`
                        : 'Hover any holding to compare current value against cost basis'}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-[#9CA3AF]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-sm bg-[#00D2FF]" /> Current Value
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-sm bg-[#A855F7]" /> Cost Basis
                    </span>
                  </div>
                </div>

                {openHoldings.length === 0 ? (
                  <div className="h-[240px] flex items-center justify-center text-sm text-[#9CA3AF]">
                    Add open holdings to compare valuation vs cost basis
                  </div>
                ) : (
                  <div
                    className="relative h-[240px] pt-3 pr-14"
                    onPointerLeave={() => setHoveredHoldingIdx(null)}
                  >
                    {[0, 50, 100].map((pct) => (
                      <div
                        key={pct}
                        className="absolute left-0 right-0 border-t border-dashed border-[#23263A]/80 pointer-events-none"
                        style={{ bottom: `calc(28px + ${pct}% * 0.84)` }}
                      >
                        <span className="absolute right-0 -top-2.5 text-[12px] text-[#9CA3AF] mx-mono">
                          {formatRMCompact((maxVal * pct) / 100)}
                        </span>
                      </div>
                    ))}

                    <div className="absolute inset-0 right-14 flex items-end gap-3 pb-[28px]">
                      {openHoldings.map((h: any, i: number) => {
                        const val = Math.max(0, Number(h.current_value || 0));
                        const cost = Math.max(0, Number(h.cost_basis || 0));
                        const valPct = Math.max(val > 0 ? 2 : 0, (val / maxVal) * 84);
                        const costPct = Math.max(cost > 0 ? 2 : 0, (cost / maxVal) * 84);
                        const isHovered = hoveredHoldingIdx === i;
                        return (
                          <div
                            key={h.id ?? `${h.name}-${i}`}
                            onPointerEnter={() => setHoveredHoldingIdx(i)}
                            className={cn(
                              'relative flex-1 min-w-0 h-full flex items-end justify-center gap-1.5 transition-opacity motion-reduce:transition-none',
                              hoveredHoldingIdx !== null && !isHovered && 'opacity-45'
                            )}
                            aria-label={`${h.name}: Value ${formatRM(val)}, Cost ${formatRM(cost)}`}
                          >
                            <span
                              className="w-full max-w-[24px] rounded-t-md transition-[height] duration-500 motion-reduce:transition-none"
                              style={{
                                height: `${valPct}%`,
                                background: isHovered
                                  ? '#00D2FF'
                                  : 'linear-gradient(in oklch 180deg, #00D2FF, #0284C7)',
                              }}
                              title={`Current Value: ${formatRM(val)}`}
                            />
                            <span
                              className="w-full max-w-[24px] rounded-t-md bg-[#A855F7]/80 transition-[height] duration-500 motion-reduce:transition-none"
                              style={{
                                height: `${costPct}%`,
                                backgroundColor: isHovered ? '#A855F7' : undefined,
                              }}
                              title={`Cost Basis: ${formatRM(cost)}`}
                            />
                            <span
                              className={cn(
                                'absolute -bottom-6 text-[11px] truncate max-w-full mx-mono transition-colors',
                                isHovered ? 'text-[#F4F4F8] font-medium' : 'text-[#9CA3AF]'
                              )}
                            >
                              {h.name}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </>
            );
          })()}
        </div>
      </div>

      <div className="mx-card p-5 space-y-4">
        <h2 className="text-[18px] font-medium text-[#F4F4F8]">Holdings ledger</h2>
        <FlyingSortList
          items={holdings}
          rowHeight={64}
          defaultSortKey="value"
          sortOptions={[
            { key: 'value', label: 'Value', compare: (a: any, b: any) => Number(a.current_value) - Number(b.current_value) },
            { key: 'gain', label: 'Gain / Loss', compare: (a: any, b: any) => Number(a.gain_loss) - Number(b.gain_loss) },
            { key: 'cost', label: 'Cost Basis', compare: (a: any, b: any) => Number(a.cost_basis) - Number(b.cost_basis) },
            { key: 'name', label: 'Name', compare: (a: any, b: any) => String(b.name).localeCompare(String(a.name)) },
          ]}
          emptyMessage="No investment holdings yet"
          renderRow={(h: any) => (
            <div className="w-full grid grid-cols-12 items-center gap-3">
              <div className="col-span-4 min-w-0">
                <div className="font-medium text-sm text-[#F4F4F8] truncate">{h.name}</div>
                <div className="text-xs text-[#9CA3AF]">
                  {h.type_label} · Qty {h.quantity} · {h.is_realized ? 'Closed' : 'Open'}
                </div>
              </div>
              <div className="col-span-2 text-right text-xs text-[#9CA3AF] mx-mono">
                <div>Cost</div>
                <div className="text-[#F4F4F8]">{formatRM(h.cost_basis)}</div>
              </div>
              <div className="col-span-2 text-right text-xs text-[#9CA3AF] mx-mono">
                <div>Value</div>
                <div className="text-[#F4F4F8] font-medium">{formatRM(h.current_value)}</div>
              </div>
              <div className="col-span-2 text-right text-xs mx-mono">
                <div className={cn('font-medium', h.gain_loss >= 0 ? 'text-[#10B981]' : 'text-[#F43F5E]')}>
                  {formatRM(h.gain_loss, true)}
                </div>
                <div className="text-[#9CA3AF]">{h.gain_pct >= 0 ? '+' : ''}{h.gain_pct}%</div>
              </div>
              <div className="col-span-2 flex justify-end gap-1">
                <button
                  type="button"
                  aria-label={`Edit ${h.name}`}
                  onClick={() => {
                    setEditing(h);
                    setForm({
                      name: h.name,
                      investment_type: h.investment_type,
                      quantity: String(h.quantity),
                      cost_basis: String(h.cost_basis),
                      current_value: String(h.current_value),
                    });
                  }}
                  className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#00D2FF]"
                >
                  <Pencil className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  aria-label={`Delete ${h.name}`}
                  onClick={() => setDeleteTarget(h)}
                  className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#F43F5E]/15 hover:text-[#F43F5E]"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        />
      </div>

      <Modal
        open={addOpen || Boolean(editing)}
        onClose={() => {
          setAddOpen(false);
          setEditing(null);
        }}
        title={editing ? 'Edit holding' : 'Add investment holding'}
      >
        <form onSubmit={editing ? handleEdit : handleAdd} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Holding name</label>
            <input
              type="text"
              required
              value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              placeholder="e.g. S&P 500 ETF"
              className="mx-input"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Asset class</label>
              <select
                value={form.investment_type}
                onChange={(e) => setForm((f) => ({ ...f, investment_type: e.target.value }))}
                className="mx-input"
              >
                {(data?.investment_types || []).map(([val, lbl]: [string, string]) => (
                  <option key={val} value={val}>
                    {lbl}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Quantity (0 = Closed)</label>
              <input
                type="number"
                step="0.0001"
                min="0"
                required
                value={form.quantity}
                onChange={(e) => setForm((f) => ({ ...f, quantity: e.target.value }))}
                className="mx-input mx-mono"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Cost basis (RM)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                required
                value={form.cost_basis}
                onChange={(e) => setForm((f) => ({ ...f, cost_basis: e.target.value }))}
                className="mx-input mx-mono"
              />
            </div>
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Current value (RM)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                required
                value={form.current_value}
                onChange={(e) => setForm((f) => ({ ...f, current_value: e.target.value }))}
                className="mx-input mx-mono"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button
              type="button"
              onClick={() => {
                setAddOpen(false);
                setEditing(null);
              }}
              className="mx-btn-secondary px-4 py-2 text-sm"
            >
              Cancel
            </button>
            <button type="submit" className="mx-btn-primary px-4 py-2 text-sm">
              {editing ? 'Save holding' : 'Add holding'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete investment holding"
        message={`Are you sure you want to delete "${deleteTarget?.name || ''}"? Your Portfolio balance will be re-synced automatically.`}
        onConfirm={() => deleteTarget && handleDelete(deleteTarget.id)}
      />
    </div>
  );
}
