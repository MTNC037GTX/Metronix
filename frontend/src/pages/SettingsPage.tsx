import React, { useCallback, useEffect, useState } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { ConfirmModal, Modal } from '@/components/ui/Modal';
import { fetchView, postFlaskForm, type FlashMsg } from '@/lib/api';
import { cn } from '@/lib/utils';

interface SettingsPageProps {
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function SettingsPage({ onFlashes }: SettingsPageProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [deleteTarget, setDeleteTarget] = useState<any>(null);

  const [addForm, setAddForm] = useState({ name: '', type: 'expense', is_fixed: false });
  const [editForm, setEditForm] = useState({ name: '', is_active: 'true', is_fixed: 'false' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchView('settings');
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
      await postFlaskForm('/settings/categories/add', addForm);
      setAddOpen(false);
      setAddForm({ name: '', type: 'expense', is_fixed: false });
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await postFlaskForm(`/settings/categories/edit/${editing.id}`, editForm);
      setEditing(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await postFlaskForm(`/settings/categories/delete/${id}`, {});
      setDeleteTarget(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  if (loading && !data) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SkeletonCard rows={5} />
        <SkeletonCard rows={5} />
      </div>
    );
  }

  const renderGroup = (title: string, items: any[], tone: 'positive' | 'negative') => (
    <div className="mx-card p-5 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-[18px] font-medium text-[#F4F4F8]">{title}</h2>
        <span className={cn('text-xs mx-mono', tone === 'positive' ? 'text-[#10B981]' : 'text-[#F43F5E]')}>
          {items.length} categories
        </span>
      </div>
      <div className="divide-y divide-[#23263A]/60">
        {items.map((c: any) => (
          <div key={c.id} className={cn('py-2.5 flex items-center justify-between gap-2', !c.is_active && 'opacity-50')}>
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-sm text-[#F4F4F8] truncate">{c.name}</span>
              {c.type === 'expense' && c.is_fixed && (
                <span className="rounded-full bg-[#A855F7]/20 px-2 py-0.5 text-[13px] text-[#A855F7]">Fixed</span>
              )}
              {!c.is_active && (
                <span className="rounded-full bg-white/10 px-2 py-0.5 text-[13px] text-[#9CA3AF]">Archived</span>
              )}
            </div>
            <div className="inline-flex items-center gap-1 shrink-0">
              <button
                type="button"
                aria-label={`Edit ${c.name}`}
                onClick={() => {
                  setEditing(c);
                  setEditForm({
                    name: c.name,
                    is_active: c.is_active ? 'true' : 'false',
                    is_fixed: c.is_fixed ? 'true' : 'false',
                  });
                }}
                className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#00D2FF]"
              >
                <Pencil className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                aria-label={`Archive or delete ${c.name}`}
                onClick={() => setDeleteTarget(c)}
                className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#F43F5E]/15 hover:text-[#F43F5E]"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
        {items.length === 0 && <p className="py-6 text-center text-sm text-[#9CA3AF]">No categories yet</p>}
      </div>
    </div>
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Settings</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Manage income and expense categories</p>
        </div>
        <GlassButton
          material="tinted"
          size="md"
          className="bg-[#00D2FF] text-[#07090F] font-semibold"
          icon={<Plus className="w-4 h-4" />}
          onClick={() => setAddOpen(true)}
        >
          Add category
        </GlassButton>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {renderGroup('Income categories', data?.income_categories || [], 'positive')}
        {renderGroup('Expense categories', data?.expense_categories || [], 'negative')}
      </div>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add category">
        <form onSubmit={handleAdd} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Category name</label>
            <input
              type="text"
              required
              value={addForm.name}
              onChange={(e) => setAddForm((f) => ({ ...f, name: e.target.value }))}
              placeholder="e.g. Groceries"
              className="mx-input"
            />
          </div>
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Type</label>
            <select
              value={addForm.type}
              onChange={(e) => setAddForm((f) => ({ ...f, type: e.target.value }))}
              className="mx-input"
            >
              <option value="expense">Expense</option>
              <option value="income">Income</option>
            </select>
          </div>
          {addForm.type === 'expense' && data?.has_is_fixed && (
            <label className="flex items-center gap-2 text-sm text-[#F4F4F8]">
              <input
                type="checkbox"
                checked={addForm.is_fixed}
                onChange={(e) => setAddForm((f) => ({ ...f, is_fixed: e.target.checked }))}
                className="accent-[#00D2FF]"
              />
              <span>Fixed monthly expense</span>
            </label>
          )}
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button type="button" onClick={() => setAddOpen(false)} className="mx-btn-secondary px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" className="mx-btn-primary px-4 py-2 text-sm">
              Create category
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title="Edit category">
        <form onSubmit={handleEdit} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Name</label>
            <input
              type="text"
              required
              value={editForm.name}
              onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
              className="mx-input"
            />
          </div>
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Status</label>
            <select
              value={editForm.is_active}
              onChange={(e) => setEditForm((f) => ({ ...f, is_active: e.target.value }))}
              className="mx-input"
            >
              <option value="true">Active</option>
              <option value="false">Archived</option>
            </select>
          </div>
          {editing?.type === 'expense' && data?.has_is_fixed && (
            <div>
              <label className="block text-xs text-[#9CA3AF] mb-1">Expense classification</label>
              <select
                value={editForm.is_fixed}
                onChange={(e) => setEditForm((f) => ({ ...f, is_fixed: e.target.value }))}
                className="mx-input"
              >
                <option value="false">Variable</option>
                <option value="true">Fixed</option>
              </select>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button type="button" onClick={() => setEditing(null)} className="mx-btn-secondary px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" className="mx-btn-primary px-4 py-2 text-sm">
              Save changes
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Archive or delete category"
        message={`Are you sure you want to archive/delete "${deleteTarget?.name || ''}"? Categories with linked transactions or budgets will be archived.`}
        confirmLabel="Archive / Delete"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget.id)}
      />
    </div>
  );
}
