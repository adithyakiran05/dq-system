'use client';
import { useEffect, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import Link from 'next/link';
import { middlewareApi } from '@/lib/middleware-client';

const WORKSPACE_TABS = [
  { href: '/', label: 'Overview', subtitle: 'This is your data quality report so far' },
  { href: '/rules', label: 'Rule Studio', subtitle: 'Review, edit, and approve pushdown validation rules' },
  { href: '/anomalies', label: 'Anomalies', subtitle: 'Inspect violation samples, outlier charts, and audit runs' },
  { href: '/database', label: 'Data Sources', subtitle: 'Explore warehouse schemas, column profiles, and live assertions' },
  { href: '/configs', label: 'Policies', subtitle: 'Configure business constraints, alert channels, and schedules' },
];

export default function AppShell({ children }) {
  const pathname = usePathname();
  const router = useRouter();
  const isAuthPage = pathname === '/login';
  const [authorized, setAuthorized] = useState(isAuthPage);
  const [session, setSession] = useState({ orgName: 'Workspace', tenantId: '', email: '' });

  useEffect(() => {
    if (isAuthPage) {
      setAuthorized(true);
      return;
    }
    const token = typeof window !== 'undefined' ? localStorage.getItem('auth_token') : null;
    if (!token) {
      setAuthorized(false);
      router.replace('/login');
    } else {
      setAuthorized(true);
      setSession({
        orgName: localStorage.getItem('org_name') || 'Organization Workspace',
        tenantId: localStorage.getItem('tenant_id') || '',
        email: localStorage.getItem('user_email') || '',
      });
    }
  }, [isAuthPage, pathname, router]);

  if (isAuthPage) {
    return <main className="flex-1 overflow-auto bg-[#F5F6F8]">{children}</main>;
  }

  if (!authorized) {
    return (
      <main className="flex-1 flex items-center justify-center bg-[#F5F6F8] text-slate-500 text-sm">
        <div className="flex items-center gap-3">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
          <span>Redirecting to workspace sign-in...</span>
        </div>
      </main>
    );
  }

  const activeTab = WORKSPACE_TABS.find((t) => t.href === pathname) || WORKSPACE_TABS[0];

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F6F8]">
      {/* Vanguard DQ Deep Navy Top Header */}
      <header className="bg-[#1B2330] text-white pb-20">
        <div className="max-w-[1320px] mx-auto px-6 sm:px-8">
          {/* Top Utility Bar */}
          <div className="flex items-center justify-between gap-6 h-16 border-b border-white/[0.06]">
            <div className="flex items-center gap-8 min-w-0">
              <Link href="/" className="flex items-center gap-2.5 whitespace-nowrap shrink-0">
                <span className="w-7 h-7 rounded-lg bg-emerald-500/15 flex items-center justify-center">
                  <svg className="w-4 h-4 text-[#22C55E]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 3v18M4.5 7.5l15 9M19.5 7.5l-15 9" />
                  </svg>
                </span>
                <span className="text-[17px] font-bold tracking-tight text-white">
                  Vanguard DQ
                </span>
              </Link>

              <nav className="hidden md:flex items-center gap-6 text-[13px] font-medium text-slate-300">
                <Link href="/anomalies" className="hover:text-white transition-colors whitespace-nowrap">
                  Audit Runs
                </Link>
                <Link href="/database" className="hover:text-white transition-colors whitespace-nowrap">
                  Pushdown Profiler
                </Link>
                <Link href="/configs" className="hover:text-white transition-colors whitespace-nowrap">
                  Alert Webhooks
                </Link>
              </nav>
            </div>

            <div className="flex items-center gap-3 shrink-0">
              <span className="hidden sm:inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white/[0.06] border border-white/[0.08] text-xs text-slate-200">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                <span className="font-medium">{session.orgName}</span>
                {session.tenantId && <span className="font-mono text-slate-400 text-[11px]">({session.tenantId})</span>}
              </span>

              <button
                type="button"
                onClick={() => {
                  middlewareApi.logout();
                  router.replace('/login');
                }}
                className="px-3 py-1.5 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] border border-white/[0.08] text-xs font-medium text-slate-200 transition-colors"
              >
                Sign Out
              </button>
            </div>
          </div>

          {/* Workspace Title + Horizontal Section Tabs */}
          <div className="pt-6 pb-2 flex flex-col lg:flex-row lg:items-end justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">
                {activeTab.label}
              </h1>
              <p className="text-slate-400 text-sm mt-1">
                {activeTab.subtitle}
              </p>
            </div>

            <nav className="flex items-center gap-1.5 overflow-x-auto pb-1">
              {WORKSPACE_TABS.map((tab) => {
                const isActive = pathname === tab.href;
                return (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={`px-3.5 py-2 rounded-xl text-[13px] font-medium whitespace-nowrap transition-all ${
                      isActive
                        ? 'bg-white/15 text-white shadow-sm'
                        : 'text-slate-300 hover:text-white hover:bg-white/[0.07]'
                    }`}
                  >
                    {tab.label}
                  </Link>
                );
              })}
            </nav>
          </div>
        </div>
      </header>

      {/* Overlapping Main Content Area */}
      <main className="flex-1 max-w-[1320px] w-full mx-auto px-6 sm:px-8 -mt-12 pb-14">
        {children}
      </main>
    </div>
  );
}
