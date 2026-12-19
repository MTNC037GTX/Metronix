import React, { useState } from 'react';
import {
  ArrowLeftRight,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  PiggyBank,
  PieChart,
  Scale,
  Settings,
  Target,
  X,
} from 'lucide-react';
import { MagicBento } from '@/components/motion/MagicBento';
import { cn } from '@/lib/utils';

export type PageId =
  | 'dashboard'
  | 'transaction'
  | 'account'
  | 'budget'
  | 'goals'
  | 'balance'
  | 'investment'
  | 'analytics'
  | 'report'
  | 'settings';

interface NavItem {
  id: PageId;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'transaction', label: 'Transactions', icon: ArrowLeftRight },
  { id: 'account', label: 'Accounts', icon: CreditCard },
  { id: 'budget', label: 'Budget', icon: PiggyBank },
  { id: 'goals', label: 'Goals', icon: Target },
  { id: 'balance', label: 'Balance Sheet', icon: Scale },
  { id: 'investment', label: 'Investments', icon: PieChart },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'report', label: 'Yearly Report', icon: FileText },
];

interface AppShellProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  userEmail?: string;
  onLogout: () => void;
  children: React.ReactNode;
}

export function AppShell({ activePage, onNavigate, onLogout, children }: AppShellProps) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleSelect = (id: PageId) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  return (
    <div className="mx-ambient min-h-screen flex flex-col lg:flex-row text-[#F4F4F8]">
      {/* Mobile Topbar (56px) */}
      <header className="lg:hidden sticky top-0 z-30 h-14 flex items-center justify-between px-4 bg-[#0B0C14]/95 backdrop-blur border-b border-[#23263A]">
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          aria-label="Open navigation"
          className="rounded-lg p-2 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#F4F4F8]"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="flex items-center gap-2">
          <img src="/static/images/logo.png" alt="Metronix" className="h-7 object-contain" />
        </div>
        <button
          type="button"
          onClick={() => handleSelect('settings')}
          aria-label="Settings"
          className="rounded-lg p-2 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#F4F4F8]"
        >
          <Settings className="w-4 h-4" />
        </button>
      </header>

      {/* Mobile Drawer Backdrop */}
      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40 bg-black/70 backdrop-blur-sm"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Floating Re-open Sidebar Arrow (when closed on desktop, matching old design) */}
      {!sidebarOpen && (
        <button
          type="button"
          onClick={() => setSidebarOpen(true)}
          aria-label="Open sidebar"
          title="Open sidebar"
          className="hidden lg:flex fixed top-4 left-3 z-30 h-9 w-9 items-center justify-center rounded-xl bg-[#0B0C14] border border-[#23263A] text-[#9CA3AF] hover:border-[#00D2FF]/60 hover:text-[#00D2FF] shadow-lg transition-colors"
        >
          <ChevronRight className="w-4 h-4" />
        </button>
      )}

      {/* Sidebar (fully toggleable open/closed on desktop like old design) */}
      <aside
        className={cn(
          'fixed lg:sticky top-0 left-0 z-50 lg:z-20 h-screen shrink-0 flex flex-col bg-[#0B0C14] border-r border-[#23263A] transition-[width,transform,opacity] duration-200 overflow-hidden',
          sidebarOpen ? 'lg:w-[240px] lg:opacity-100' : 'lg:w-0 lg:border-r-0 lg:opacity-0 lg:pointer-events-none',
          'w-[240px]',
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        )}
      >
        <div className="py-3 flex items-center justify-between px-4 border-b border-[#363E62] shrink-0">
          <img src="/static/images/logo.png" alt="Metronix" className="h-16 w-auto max-w-[185px] object-contain" />
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            className="lg:hidden rounded-lg p-1.5 text-[#9CA3AF] hover:text-[#F4F4F8]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Left-arrow toggle right above Dashboard inside the nav bar (old design) */}
        <div className="hidden lg:flex items-center justify-end px-3 pt-3 shrink-0">
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
            title="Close sidebar"
            className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-[#141625] hover:text-[#00D2FF] transition-colors"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-2 space-y-1" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelect(item.id)}
                className={cn(
                  'w-full h-10 flex items-center gap-2.5 rounded-[10px] px-3 text-[16px] transition-colors whitespace-nowrap',
                  active
                    ? 'bg-[#141625] text-[#00D2FF] border border-[#00D2FF]/30 font-medium'
                    : 'text-[#9CA3AF] hover:bg-white/[0.04] hover:text-[#F4F4F8] border border-transparent'
                )}
              >
                <Icon className="w-[18px] h-[18px] shrink-0" strokeWidth={1.6} />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Footer: Settings directly above Sign out (no email shown) */}
        <div className="border-t border-[#23263A] p-3 space-y-1 shrink-0">
          <button
            type="button"
            onClick={() => handleSelect('settings')}
            className={cn(
              'w-full h-10 flex items-center gap-2.5 rounded-[10px] px-3 text-[16px] transition-colors whitespace-nowrap',
              activePage === 'settings'
                ? 'bg-[#141625] text-[#00D2FF] border border-[#00D2FF]/30 font-medium'
                : 'text-[#9CA3AF] hover:bg-white/[0.04] hover:text-[#F4F4F8] border border-transparent'
            )}
          >
            <Settings className="w-[18px] h-[18px] shrink-0" strokeWidth={1.6} />
            <span>Settings</span>
          </button>

          <button
            type="button"
            onClick={onLogout}
            className="w-full h-10 flex items-center gap-2.5 rounded-[10px] px-3 text-[16px] text-[#9CA3AF] hover:bg-[#F43F5E]/10 hover:text-[#F43F5E] transition-colors whitespace-nowrap"
          >
            <LogOut className="w-[18px] h-[18px] shrink-0" strokeWidth={1.6} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main Fluid Content Canvas wrapped in global MagicBento for ALL UI cards */}
      <main className={cn('flex-1 min-w-0 px-4 py-6 lg:py-6', sidebarOpen ? 'lg:px-6' : 'lg:pl-16 lg:pr-6')}>
        <MagicBento plain className="mx-auto w-full max-w-[1440px]">
          {children}
        </MagicBento>
      </main>
    </div>
  );
}
