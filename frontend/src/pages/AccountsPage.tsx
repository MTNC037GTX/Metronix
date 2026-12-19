import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Archive,
  ArrowRight,
  Building2,
  Coins,
  CreditCard,
  FileSpreadsheet,
  HandCoins,
  Pencil,
  PiggyBank,
  Plus,
  Smartphone,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { GlassButton } from '@/components/liquid-glass/glass-button';
import { BorderGlow } from '@/components/motion/BorderGlow';
import { OdometerStats } from '@/components/motion/OdometerStats';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { ConfirmModal, Modal } from '@/components/ui/Modal';
import { fetchView, postFlaskForm, type FlashMsg } from '@/lib/api';
import { cn, formatRM } from '@/lib/utils';
import type { PageId } from '@/components/layout/AppShell';

const ACCOUNT_TYPES = [
  'cash',
  'savings',
  'ewallet',
  'real estate',
  'property',
  'other assets',
  'credit',
  'short-term loan',
  'long-term loan',
];

const TYPE_ORDER = [
  'Cash',
  'Savings',
  'E-wallet',
  'Investment',
  'Real Estate',
  'Property',
  'Other Assets',
  'Credit',
  'Short-Term Loan',
  'Long-Term Loan',
];

const TYPE_META: Record<
  string,
  { Icon: React.ComponentType<{ className?: string }>; bg: string; color: string }
> = {
  cash: { Icon: Wallet, bg: 'bg-[#10B981]/20', color: 'text-[#10B981]' },
  savings: { Icon: PiggyBank, bg: 'bg-teal-500/20', color: 'text-teal-400' },
  ewallet: { Icon: Smartphone, bg: 'bg-[#A855F7]/20', color: 'text-[#A855F7]' },
  'e-wallet': { Icon: Smartphone, bg: 'bg-[#A855F7]/20', color: 'text-[#A855F7]' },
  investment: { Icon: TrendingUp, bg: 'bg-[#F59E0B]/20', color: 'text-[#F59E0B]' },
  'real estate': { Icon: Building2, bg: 'bg-indigo-500/20', color: 'text-indigo-400' },
  property: { Icon: Coins, bg: 'bg-[#00D2FF]/20', color: 'text-[#00D2FF]' },
  'other assets': { Icon: Archive, bg: 'bg-slate-500/20', color: 'text-slate-300' },
  credit: { Icon: CreditCard, bg: 'bg-[#F43F5E]/20', color: 'text-[#F43F5E]' },
  'short-term loan': { Icon: HandCoins, bg: 'bg-red-500/20', color: 'text-red-400' },
  'long-term loan': { Icon: FileSpreadsheet, bg: 'bg-rose-600/20', color: 'text-rose-400' },
};

function getTypeMeta(rawType?: string) {
  const key = (rawType || '').trim().toLowerCase();
  return TYPE_META[key] || { Icon: Wallet, bg: 'bg-[#00D2FF]/15', color: 'text-[#00D2FF]' };
}

interface AccountsPageProps {
  onNavigate: (page: PageId) => void;
  onFlashes: (flashes?: FlashMsg[]) => void;
}

export function AccountsPage({ onNavigate, onFlashes }: AccountsPageProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<any>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<any>(null);
  const [deleteTarget, setDeleteTarget] = useState<any>(null);

  const [addForm, setAddForm] = useState({ name: '', type: 'savings', opening_balance: '0' });
  const [editForm, setEditForm] = useState({ name: '', type: 'savings', is_active: 'true' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchView('account');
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
      await postFlaskForm('/account/add', addForm);
      setAddOpen(false);
      setAddForm({ name: '', type: 'savings', opening_balance: '0' });
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    try {
      await postFlaskForm(`/account/edit/${editTarget.id}`, editForm);
      setEditTarget(null);
      setSelected(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const handleDelete = async (acct: any) => {
    try {
      await postFlaskForm(`/account/delete/${acct.id}`, {});
      setDeleteTarget(null);
      setSelected(null);
      await load();
    } catch {
      // keep modal open on error
    }
  };

  const orderedGroups = useMemo(() => {
    const groups: any[] = data?.accounts_grouped || [];
    const orderIdx = (label: string) => {
      const idx = TYPE_ORDER.findIndex((t) => t.toLowerCase() === (label || '').toLowerCase());
      return idx === -1 ? TYPE_ORDER.length : idx;
    };
    return [...groups]
      .filter((g) => Array.isArray(g.accounts) && g.accounts.length > 0)
      .sort((a, b) => orderIdx(a.type) - orderIdx(b.type));
  }, [data]);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={2} />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <SkeletonCard rows={2} />
          <SkeletonCard rows={2} />
          <SkeletonCard rows={2} />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#F4F4F8]">Accounts</h1>
          <p className="text-sm text-[#9CA3AF] mt-0.5">Active wallets, bank accounts, synced investment portfolio, and liabilities</p>
        </div>
        <GlassButton
          material="tinted"
          size="md"
          className="bg-[#00D2FF] text-[#07090F] font-semibold"
          icon={<Plus className="w-4 h-4" />}
          onClick={() => setAddOpen(true)}
        >
          Add account
        </GlassButton>
      </div>

      <OdometerStats
        items={[
          { label: 'Total active accounts', value: String(data?.total_accounts ?? 0), tone: 'cyan' },
          {
            label: 'Total liquid assets',
            value: formatRM(data?.total_active_balance),
            sublabel: `${Number(data?.percent_change || 0) >= 0 ? '+' : ''}${data?.percent_change || 0}% vs last month`,
            tone: 'positive',
          },
        ]}
      />

      {orderedGroups.map((group: any) => {
        const groupMeta = getTypeMeta(group.type);
        const GroupIcon = groupMeta.Icon;
        return (
          <section key={group.type} className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div
                  className={cn(
                    'h-9 w-9 rounded-lg flex items-center justify-center shrink-0',
                    groupMeta.bg
                  )}
                >
                  <GroupIcon className={cn('w-5 h-5', groupMeta.color)} />
                </div>
                <h2 className="text-lg font-semibold text-[#F4F4F8]">{group.type}</h2>
              </div>
              {group.type.toLowerCase() === 'investment' && (
                <button
                  type="button"
                  onClick={() => onNavigate('investment')}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#00D2FF] hover:underline"
                >
                  <span>Manage holdings</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {group.accounts.map((acct: any) => {
                const isInvestment = (acct.type || '').toLowerCase() === 'investment';
                const cardMeta = getTypeMeta(acct.type || group.type);
                const CardIcon = cardMeta.Icon;
                return (
                  <BorderGlow
                    key={acct.id}
                    onClick={() => (isInvestment ? onNavigate('investment') : setSelected(acct))}
                    className="p-5 cursor-pointer flex flex-col justify-between gap-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={cn(
                            'h-11 w-11 rounded-xl flex items-center justify-center shrink-0',
                            cardMeta.bg
                          )}
                        >
                          <CardIcon className={cn('w-5 h-5', cardMeta.color)} />
                        </div>
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold text-[#F4F4F8] truncate">{acct.name}</h3>
                        </div>
                      </div>
                      <span
                        className={cn(
                          'rounded-full px-2.5 py-0.5 text-[13px] font-medium shrink-0',
                          acct.is_active
                            ? 'bg-[#10B981]/15 text-[#10B981]'
                            : 'bg-white/10 text-[#9CA3AF]'
                        )}
                      >
                        {acct.is_active ? 'Active' : 'Archived'}
                      </span>
                    </div>

                    <div>
                      <p className="text-xs text-[#9CA3AF]">
                        {isInvestment ? 'Total portfolio value' : 'Current balance'}
                      </p>
                      <p className="text-2xl font-semibold text-[#F4F4F8] mx-mono mt-0.5">
                        {formatRM(acct.balance)}
                      </p>
                    </div>
                  </BorderGlow>
                );
              })}
            </div>
          </section>
        );
      })}

      {orderedGroups.length === 0 && (
        <div className="mx-card p-8 text-center text-sm text-[#9CA3AF]">
          No accounts yet. Click Add account to get started.
        </div>
      )}

      {/* Account Detail Modal */}
      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.name || ''}
        subtitle={selected?.type || ''}
        maxWidthClass="max-w-2xl"
      >
        {selected && (
          <div className="space-y-5">
            <div>
              <p className="text-xs text-[#9CA3AF]">Current balance</p>
              <p className="text-3xl font-semibold text-[#F4F4F8] mx-mono mt-1">{formatRM(selected.balance)}</p>
            </div>

            <div>
              <h3 className="text-sm font-medium text-[#F4F4F8] mb-3">Recent transactions</h3>
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {(selected.transactions || []).map((t: any) => (
                  <div
                    key={t.id}
                    className="flex items-center justify-between rounded-xl border border-[#23263A] bg-[#141625]/60 px-3.5 py-2.5 text-sm"
                  >
                    <div>
                      <p className="text-[#F4F4F8] font-medium">{t.description || '--'}</p>
                      <p className="text-xs text-[#9CA3AF] mx-mono">{t.date}</p>
                    </div>
                    <span
                      className={cn(
                        'font-semibold mx-mono',
                        t.direction === 'in' || t.type === 'income' ? 'text-[#10B981]' : 'text-[#F43F5E]'
                      )}
                    >
                      {t.direction === 'in' || t.type === 'income' ? '+' : '-'}
                      {formatRM(Math.abs(Number(t.amount || 0)))}
                    </span>
                  </div>
                ))}
                {(!selected.transactions || selected.transactions.length === 0) && (
                  <p className="text-sm text-[#9CA3AF]">No recent transactions for this account.</p>
                )}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
              <button
                type="button"
                onClick={() => {
                  setEditTarget(selected);
                  setEditForm({
                    name: selected.name,
                    type: (selected.type || 'savings').toLowerCase(),
                    is_active: selected.is_active ? 'true' : 'false',
                  });
                }}
                className="mx-btn-secondary px-3.5 py-2 text-xs inline-flex items-center gap-1.5"
              >
                <Pencil className="w-3.5 h-3.5" />
                <span>Edit</span>
              </button>
              <button
                type="button"
                onClick={() => setDeleteTarget(selected)}
                className="rounded-[10px] border border-[#F43F5E]/40 bg-[#F43F5E]/15 px-3.5 py-2 text-xs font-medium text-[#F43F5E] hover:bg-[#F43F5E]/25 inline-flex items-center gap-1.5"
              >
                <Archive className="w-3.5 h-3.5" />
                <span>Archive / Delete</span>
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* Add Account Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Add new account">
        <form onSubmit={handleAdd} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Account name</label>
            <input
              type="text"
              required
              value={addForm.name}
              onChange={(e) => setAddForm((f) => ({ ...f, name: e.target.value }))}
              className="mx-input"
              placeholder="e.g. Maybank Main"
            />
          </div>
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Type</label>
            <select
              value={addForm.type}
              onChange={(e) => setAddForm((f) => ({ ...f, type: e.target.value }))}
              className="mx-input"
            >
              {ACCOUNT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <p className="text-[13px] text-[#9CA3AF] mt-1">
              Investment holdings are managed on the Investments page and auto-sync into Portfolio.
            </p>
          </div>
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Opening balance (RM)</label>
            <input
              type="number"
              step="0.01"
              required
              value={addForm.opening_balance}
              onChange={(e) => setAddForm((f) => ({ ...f, opening_balance: e.target.value }))}
              className="mx-input mx-mono"
            />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button type="button" onClick={() => setAddOpen(false)} className="mx-btn-secondary px-4 py-2 text-sm">
              Cancel
            </button>
            <button type="submit" className="mx-btn-primary px-4 py-2 text-sm">
              Create account
            </button>
          </div>
        </form>
      </Modal>

      {/* Edit Account Modal */}
      <Modal open={Boolean(editTarget)} onClose={() => setEditTarget(null)} title="Edit account">
        <form onSubmit={handleEdit} className="space-y-4">
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Account name</label>
            <input
              type="text"
              required
              value={editForm.name}
              onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
              className="mx-input"
            />
          </div>
          <div>
            <label className="block text-xs text-[#9CA3AF] mb-1">Type</label>
            <select
              value={editForm.type}
              onChange={(e) => setEditForm((f) => ({ ...f, type: e.target.value }))}
              className="mx-input"
            >
              {ACCOUNT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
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
          <div className="flex justify-end gap-2 pt-3 border-t border-[#23263A]">
            <button type="button" onClick={() => setEditTarget(null)} className="mx-btn-secondary px-4 py-2 text-sm">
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
        title="Archive or delete account"
        message={`Are you sure you want to archive/delete "${deleteTarget?.name || ''}"? Accounts with linked history will be archived instead of permanently deleted.`}
        confirmLabel="Archive / Delete"
        onConfirm={() => deleteTarget && handleDelete(deleteTarget)}
      />
    </div>
  );
}
