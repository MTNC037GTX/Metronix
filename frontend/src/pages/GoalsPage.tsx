import React, { useCallback, useEffect, useState } from 'react';
import { Calendar, Lightbulb, Pencil, Plus, Trash2 } from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { BorderGlow } from '@/components/motion/BorderGlow';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { ConfirmModal, Modal } from '@/components/ui/Modal';
import { fetchView, postFlaskForm, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';

const GOAL_TYPES = [
  { value: 'savings', label: 'Savings Goal' },
  { value: 'debt', label: 'Debt Reduction' },
  { value: 'net_worth', label: 'Net Worth' },
  { value: 'investment', label: 'Investment Goal' },
  { value: 'income', label: 'Income Target' },
];

interface GoalsPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function GoalsPage({ onFlashes }: GoalsPageProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [deleteTarget, setDeleteTarget] = useState<any>(null);
  const [form, setForm] = useState({
    name: '',
    goal_type: 'savings',
    linked_account_id: '',
    target_amount: '',
    current_amount: '0',
    target_date: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchView('goals');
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

  const needsAccount = ['savings', 'debt', 'investment'].includes(form.goal_type);

  const openAdd = () => {
    setForm({ name: '', goal_type: 'savings', linked_account_id: '', target_amount: '', current_amount: '0', target_date: '' });
    setAddOpen(true);
  };

  const applyRecommendation = (rec: any) => {
    setForm({
      name: rec.name,
      goal_type: rec.goal_type,
      linked_account_id: rec.linked_account_id ? String(rec.linked_account_id) : '',
      target_amount: String(rec.target_amount),
      current_amount: '0',
      target_date: rec.target_date,
    });
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await postFlaskForm('/goals/add', form);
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
      await postFlaskForm(`/goals/edit/${editing.id}`, form);
      setEditing(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await postFlaskForm(`/goals/delete/${id}`, {});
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
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <SkeletonCard rows={3} />
          <SkeletonCard rows={3} />
        </div>
      </div>
    );
  }

  const goals = data?.goals || [];
  const activeGoals = goals.filter((g: any) => g.status !== 'completed');
  const completedGoals = goals.filter((g: any) => g.status === 'completed');

  const renderCard = (g: any, isActive: boolean) => (
    <BorderGlow key={g.id} rotating={isActive} className="p-5 flex flex-col justify-between gap-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-medium text-[#F4F4F8]">{g.name}</h3>
            <span
              className={cn(
                'rounded-full px-2 py-0.5 text-[13px] font-medium',
                g.status === 'completed'
                  ? 'bg-[#00D2FF]/15 text-[#00D2FF]'
                  : g.status === 'on_track'
                  ? 'bg-[#10B981]/15 text-[#10B981]'
                  : 'bg-[#F43F5E]/15 text-[#F43F5E]'
              )}
            >
              {g.status_label}
            </span>
          </div>
          <p className="text-xs text-[#9CA3AF] mt-0.5">
            {g.goal_type_label}
            {g.linked_name ? ` · ${g.linked_name}` : ''}
          </p>
        </div>

        <div className="inline-flex items-center gap-1">
          <button
            type="button"
            aria-label={`Edit ${g.name}`}
            onClick={() => {
              setEditing(g);
              setForm({
                name: g.name,
                goal_type: g.goal_type,
                linked_account_id: g.linked_account_id ? String(g.linked_account_id) : '',
                target_amount: String(g.target_amount),
                current_amount: String(g.current_amount),
                target_date: g.target_date_iso || '',
              });
            }}
            className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#00D2FF]"
          >
            <Pencil className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label={`Delete ${g.name}`}
            onClick={() => setDeleteTarget(g)}
            className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#F43F5E]/15 hover:text-[#F43F5E]"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex justify-between text-sm mx-mono">
          <span className="text-[#9CA3AF]">{formatRM(g.current_amount)}</span>
          <span className="font-medium text-[#F4F4F8]">{formatRM(g.target_amount)}</span>
        </div>
        <div className="h-2.5 w-full rounded-full bg-[#141625] overflow-hidden">
          <div
            className="h-full rounded-full"
            style={{
              width: `${Math.min(100, Number(g.progress_percent || 0))}%`,
              background:
                g.status === 'at_risk'
                  ? '#F43F5E'
                  : 'linear-gradient(in oklch 90deg, #00D2FF, #A855F7)',
            }}
          />
        </div>
        <div className="flex items-center justify-between text-xs">
          <span className="inline-flex items-center gap-1 text-[#9CA3AF]">
            <Calendar className="w-3.5 h-3.5" />
            {g.target_label}
          </span>
          <span className="font-medium text-[#00D2FF] mx-mono">
            {g.progress_percent}% · {g.delta_label}
          </span>
        </div>
      </div>
    </BorderGlow>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Financial Goals</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Active milestones, pace status, and financial-status recommendations</p>
        </div>
        <GlassButton
          material="tinted"
          size="md"
          className="bg-[#00D2FF] text-[#07090F] font-semibold"
          icon={<Plus className="w-4 h-4" />}
          onClick={openAdd}
        >
          Add goal
        </GlassButton>
      </div>

      <OdometerStats
        items={[
          { label: 'Total goals', value: String(data?.total_goals ?? 0), tone: 'default' },
          { label: 'On track', value: String(data?.on_track_count ?? 0), tone: 'positive' },
          { label: 'At risk', value: String(data?.at_risk_count ?? 0), tone: 'negative' },
          { label: 'Completed', value: String(data?.completed_count ?? 0), tone: 'cyan' },
        ]}
      />

      <section className="space-y-3">
        <h2 className="text-base font-medium text-[#F4F4F8]">Active goals</h2>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {activeGoals.map((g: any) => renderCard(g, true))}
          {activeGoals.length === 0 && (
            <div className="mx-card col-span-full py-10 text-center text-sm text-[#9CA3AF]">
              No active in-progress goals. Click Add goal to explore tailored recommendations.
            </div>
          )}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-medium text-[#F4F4F8]">Completed goals</h2>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {completedGoals.map((g: any) => renderCard(g, false))}
          {completedGoals.length === 0 && (
            <div className="mx-card col-span-full py-8 text-center text-sm text-[#9CA3AF]">
              No completed goals yet
            </div>
          )}
        </div>
      </section>

      {/* Add / Edit Goal Modal */}
      <Modal
        open={addOpen || Boolean(editing)}
        onClose={() => {
          setAddOpen(false);
          setEditing(null);
        }}
        title={editing ? 'Edit goal' : 'Add new goal'}
      >
        <form onSubmit={editing ? handleEdit : handleAdd} className="space-y-4">
          {!editing && (data?.goal_recommendations || []).length > 0 && (
            <div className="pb-4 border-b border-[#23263A] space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium text-[#00D2FF]">
                  <Lightbulb className="w-3.5 h-3.5" />
                  Recommended based on your finances
                </span>
                <span className="text-[#9CA3AF]">Click to auto-fill</span>
              </div>
              <div className="space-y-2">
                {(data?.goal_recommendations || []).map((rec: any, i: number) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => applyRecommendation(rec)}
                    className="w-full text-left rounded-xl border border-[#23263A] bg-[#141625]/70 hover:border-[#00D2FF]/60 p-3 transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[#F4F4F8]">{rec.name}</span>
                      <span className="rounded-full bg-[#00D2FF]/15 px-2 py-0.5 text-[13px] font-medium text-[#00D2FF]">
                        {rec.badge}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 text-xs text-[#9CA3AF] mt-1">
                      <span>{rec.reason}</span>
                      <span className="text-[#F4F4F8] mx-mono shrink-0">{formatRM(rec.target_amount)}</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Goal name</label>
            <input
              type="text"
              required
              value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              className="mx-input"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Goal type</label>
              <select
                value={form.goal_type}
                onChange={(e) => setForm((f) => ({ ...f, goal_type: e.target.value }))}
                className="mx-input"
              >
                {GOAL_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Target amount (RM)</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={form.target_amount}
                onChange={(e) => setForm((f) => ({ ...f, target_amount: e.target.value }))}
                className="mx-input mx-mono"
              />
            </div>
          </div>

          {needsAccount && (
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Linked account</label>
              <select
                required
                value={form.linked_account_id}
                onChange={(e) => setForm((f) => ({ ...f, linked_account_id: e.target.value }))}
                className="mx-input"
              >
                <option value="">Select account</option>
                {(data?.accounts || []).map((a: any) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({formatRM(a.balance)})
                  </option>
                ))}
              </select>
            </div>
          )}

          {editing && !needsAccount && form.goal_type !== 'net_worth' && (
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Current amount (RM)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={form.current_amount}
                onChange={(e) => setForm((f) => ({ ...f, current_amount: e.target.value }))}
                className="mx-input mx-mono"
              />
            </div>
          )}

          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Target date</label>
            <input
              type="date"
              required
              value={form.target_date}
              onChange={(e) => setForm((f) => ({ ...f, target_date: e.target.value }))}
              className="mx-input mx-mono"
            />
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
              {editing ? 'Save goal' : 'Create goal'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete goal"
        message={`Are you sure you want to delete the goal "${deleteTarget?.name || ''}"? This cannot be undone.`}
        onConfirm={() => deleteTarget && handleDelete(deleteTarget.id)}
      />
    </div>
  );
}
