import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { GlassToaster, toast } from '@/components/liquid-glass/glass-toast';
import { AppShell, type PageId } from '@/components/layout/AppShell';
import { SkeletonCard } from '@/components/motion/SkeletonCard';
import { apiLogout, fetchMe, type FlashMsg } from '@/lib/api';

const DashboardPage = lazy(() => import('@/pages/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const TransactionsPage = lazy(() => import('@/pages/TransactionsPage').then((m) => ({ default: m.TransactionsPage })));
const AccountsPage = lazy(() => import('@/pages/AccountsPage').then((m) => ({ default: m.AccountsPage })));
const BudgetPage = lazy(() => import('@/pages/BudgetPage').then((m) => ({ default: m.BudgetPage })));
const GoalsPage = lazy(() => import('@/pages/GoalsPage').then((m) => ({ default: m.GoalsPage })));
const BalancePage = lazy(() => import('@/pages/BalancePage').then((m) => ({ default: m.BalancePage })));
const InvestmentsPage = lazy(() => import('@/pages/InvestmentsPage').then((m) => ({ default: m.InvestmentsPage })));
const AnalyticsPage = lazy(() => import('@/pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })));
const ReportPage = lazy(() => import('@/pages/ReportPage').then((m) => ({ default: m.ReportPage })));
const SettingsPage = lazy(() => import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));

const VALID_PAGES: PageId[] = [
  'dashboard',
  'transaction',
  'account',
  'budget',
  'goals',
  'balance',
  'investment',
  'analytics',
  'report',
  'settings',
];

function pageFromHash(): PageId {
  const raw = window.location.hash.replace(/^#\/?/, '') as PageId;
  return VALID_PAGES.includes(raw) ? raw : 'dashboard';
}

export function App() {
  const [authState, setAuthState] = useState<'loading' | 'anon' | 'authed'>('loading');
  const [userEmail, setUserEmail] = useState<string>('');
  const [activePage, setActivePage] = useState<PageId>(pageFromHash);

  const handleFlashes = useCallback((flashes?: FlashMsg[]) => {
    if (!flashes || !flashes.length) return;
    flashes.forEach((f) => {
      if (f.category === 'error') {
        toast.error(f.message);
      } else {
        toast.success(f.message);
      }
    });
  }, []);

  const checkSession = useCallback(async () => {
    try {
      const me = await fetchMe();
      if (me.authenticated) {
        setUserEmail(me.email || '');
        setAuthState('authed');
        handleFlashes(me.flashes);
      } else {
        setAuthState('anon');
      }
    } catch {
      setAuthState('anon');
    }
  }, [handleFlashes]);

  useEffect(() => {
    checkSession();
    const onHash = () => setActivePage(pageFromHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, [checkSession]);

  const navigate = useCallback((page: PageId) => {
    setActivePage(page);
    window.location.hash = `#/${page}`;
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior });
  }, []);

  useEffect(() => {
    if (authState === 'anon') {
      window.location.replace('/login?next=/');
    }
  }, [authState]);

  const handleLogout = async () => {
    await apiLogout();
    window.location.replace('/login?next=/');
  };

  if (authState === 'loading') {
    return (
      <div className="mx-ambient min-h-screen flex items-center justify-center p-6">
        <SkeletonCard className="w-full max-w-md" rows={3} />
        <GlassToaster side="bottom" align="end" />
      </div>
    );
  }

  if (authState === 'anon') {
    return <div className="min-h-screen bg-[#030112]" />;
  }

  return (
    <>
      <AppShell
        activePage={activePage}
        onNavigate={navigate}
        userEmail={userEmail}
        onLogout={handleLogout}
      >
        <Suspense fallback={<SkeletonCard tall rows={4} />}>
          {activePage === 'dashboard' && <DashboardPage onNavigate={navigate} onFlashes={handleFlashes} />}
          {activePage === 'transaction' && <TransactionsPage onFlashes={handleFlashes} />}
          {activePage === 'account' && <AccountsPage onNavigate={navigate} onFlashes={handleFlashes} />}
          {activePage === 'budget' && <BudgetPage onFlashes={handleFlashes} />}
          {activePage === 'goals' && <GoalsPage onFlashes={handleFlashes} />}
          {activePage === 'balance' && <BalancePage onFlashes={handleFlashes} />}
          {activePage === 'investment' && <InvestmentsPage onFlashes={handleFlashes} />}
          {activePage === 'analytics' && <AnalyticsPage onFlashes={handleFlashes} />}
          {activePage === 'report' && <ReportPage onFlashes={handleFlashes} />}
          {activePage === 'settings' && <SettingsPage onFlashes={handleFlashes} />}
        </Suspense>
      </AppShell>
      <GlassToaster side="bottom" align="end" />
    </>
  );
}

export default App;
