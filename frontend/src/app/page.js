'use client';
import { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { middlewareApi } from '@/lib/middleware-client';

export default function Dashboard() {
  const router = useRouter();
  const [metrics, setMetrics] = useState({
    activeRules: 0,
    totalAnomalies: 0,
    tablesMonitored: 0,
    healthScore: 100
  });
  const [tables, setTables] = useState([]);
  const [running, setRunning] = useState(false);
  const [dbWarning, setDbWarning] = useState(null);
  const [session, setSession] = useState({ tenantId: '', orgName: '', email: '' });

  const fetchData = useCallback(async () => {
    if (typeof window !== 'undefined') {
      const token = localStorage.getItem('auth_token');
      if (!token) {
        router.replace('/login');
        return;
      }
      setSession({
        tenantId: localStorage.getItem('tenant_id') || '',
        orgName: localStorage.getItem('org_name') || 'Organization Workspace',
        email: localStorage.getItem('user_email') || ''
      });
    }
    try {
      const dataMetrics = await middlewareApi.getMetrics();
      if (dataMetrics.status === 'db_offline') {
        setDbWarning(dataMetrics.message || "AWS RDS PostgreSQL is unreachable.");
      } else {
        setDbWarning(null);
      }
      if (dataMetrics.data) setMetrics(dataMetrics.data);

      const dataTables = await middlewareApi.getTables();
      if (dataTables.data) setTables(dataTables.data);
    } catch (error) {
      console.warn("Could not fetch dashboard data from middleware:", error);
      setDbWarning("Middleware connection notice: " + error.message);
    }
  }, [router]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleRunChecks = async () => {
    setRunning(true);
    try {
      const res = await middlewareApi.triggerChecker();
      alert(res?.message || "Pushdown DQ audits completed!");
      await fetchData();
    } catch (e) {
      alert("Failed to run checks: " + e.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-7">
      {dbWarning && (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex items-start gap-3 text-amber-900 shadow-sm">
          <svg className="w-5 h-5 shrink-0 mt-0.5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>
          <div>
            <div className="font-semibold text-xs uppercase tracking-wider text-amber-800">Connectivity Notice</div>
            <div className="text-xs text-amber-700 mt-0.5">{dbWarning}</div>
          </div>
        </div>
      )}

      {/* Overlapping Primary KPI Card (Vanguard DQ style) */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_12px_32px_rgba(15,23,42,0.06)] overflow-hidden">
        <div className="px-6 py-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-semibold tracking-tight text-slate-900">Data Health Overview</h1>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                {session.orgName}
              </span>
            </div>
            <p className="text-slate-500 text-xs mt-1">Real-time pushdown telemetry across your connected warehouses.</p>
          </div>
          <button
            onClick={handleRunChecks}
            disabled={running}
            className="bg-[#1B2330] hover:bg-slate-800 text-white px-5 py-2.5 rounded-xl text-sm font-semibold transition-all shadow-sm disabled:opacity-50 cursor-pointer shrink-0 flex items-center gap-2"
          >
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            {running ? "Running Audits..." : "Run DQ Audits"}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
          <div className="p-6">
            <h3 className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Global Health Score</h3>
            <div className={`text-4xl font-bold tabular-nums ${metrics.healthScore > 95 ? 'text-emerald-600' : metrics.healthScore > 80 ? 'text-amber-600' : 'text-rose-600'}`}>
              {metrics.healthScore}%
            </div>
            <p className="text-xs text-slate-400 mt-1.5">Weighted across monitored tables</p>
          </div>
          <div className="p-6">
            <h3 className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Total Anomalies</h3>
            <div className="text-4xl font-bold tabular-nums text-rose-600">{metrics.totalAnomalies}</div>
            <p className="text-xs text-slate-400 mt-1.5">Active rule violations detected</p>
          </div>
          <div className="p-6">
            <h3 className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Active Rules</h3>
            <div className="text-4xl font-bold tabular-nums text-blue-600">{metrics.activeRules}</div>
            <p className="text-xs text-slate-400 mt-1.5">Approved pushdown checks</p>
          </div>
          <div className="p-6">
            <h3 className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Tables Monitored</h3>
            <div className="text-4xl font-bold tabular-nums text-slate-900">{metrics.tablesMonitored}</div>
            <p className="text-xs text-slate-400 mt-1.5">Profiled warehouse assets</p>
          </div>
        </div>
      </div>

      {/* Table Health Breakdown */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Table Health Breakdown</h2>
          <span className="text-xs font-mono text-slate-500 bg-slate-100 px-2.5 py-1 rounded-md">{tables.length} table(s)</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F9FAFB] text-slate-500 text-[11px] uppercase tracking-wider">
                <th className="p-4 font-semibold border-b border-slate-200">Data Source</th>
                <th className="p-4 font-semibold border-b border-slate-200">Table Name</th>
                <th className="p-4 font-semibold border-b border-slate-200 text-right">Total Rows</th>
                <th className="p-4 font-semibold border-b border-slate-200 text-right">Active Rules</th>
                <th className="p-4 font-semibold border-b border-slate-200 text-right">Anomalies</th>
                <th className="p-4 font-semibold border-b border-slate-200 text-right">Health Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {tables.length === 0 ? (
                <tr>
                  <td colSpan="6" className="p-10 text-center text-slate-500">
                    No tables monitored yet. Connect a warehouse in <Link href="/database" className="text-emerald-600 font-medium hover:underline">Data Sources</Link> and click &quot;Profile All Tables&quot;.
                  </td>
                </tr>
              ) : tables.map((t, i) => (
                <tr key={i} className="hover:bg-slate-50/80 transition-colors">
                  <td className="p-4 text-xs font-mono text-blue-700">{t.connection_name || 'Saved Source'}</td>
                  <td className="p-4 font-medium text-slate-900">{t.table_name}</td>
                  <td className="p-4 text-right tabular-nums text-slate-600">{t.total_rows?.toLocaleString() || 0}</td>
                  <td className="p-4 text-right tabular-nums text-blue-600 font-semibold">{t.active_rules}</td>
                  <td className="p-4 text-right tabular-nums text-rose-600 font-semibold">{t.total_anomalies}</td>
                  <td className="p-4 text-right">
                    <span className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold ${
                      t.health_score > 95 ? 'bg-emerald-50 text-emerald-700 border border-emerald-200' :
                      t.health_score > 80 ? 'bg-amber-50 text-amber-700 border border-amber-200' :
                      'bg-rose-50 text-rose-700 border border-rose-200'
                    }`}>
                      {t.health_score}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Quick Links */}
      <div>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3.5">Quick Actions</h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-5">
          <Link href="/anomalies" className="group bg-white border border-[#EAECF0] rounded-2xl p-5 hover:border-rose-300 shadow-[0_4px_16px_rgba(15,23,42,0.03)] transition-all">
            <div className="w-10 h-10 rounded-xl bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-600 mb-4">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>
            </div>
            <h3 className="text-sm font-semibold text-slate-900 mb-1">Audits &amp; Anomalies</h3>
            <p className="text-xs text-slate-500">Run pushdown audits and inspect violation samples.</p>
          </Link>

          <Link href="/database" className="group bg-white border border-[#EAECF0] rounded-2xl p-5 hover:border-emerald-300 shadow-[0_4px_16px_rgba(15,23,42,0.03)] transition-all">
            <div className="w-10 h-10 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 mb-4">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4" /></svg>
            </div>
            <h3 className="text-sm font-semibold text-slate-900 mb-1">Data Sources</h3>
            <p className="text-xs text-slate-500">Connect warehouses, view schemas &amp; column profiles.</p>
          </Link>

          <Link href="/rules" className="group bg-white border border-[#EAECF0] rounded-2xl p-5 hover:border-blue-300 shadow-[0_4px_16px_rgba(15,23,42,0.03)] transition-all">
            <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 mb-4">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
            </div>
            <h3 className="text-sm font-semibold text-slate-900 mb-1">Rule Studio</h3>
            <p className="text-xs text-slate-500">Synthesize, edit, and approve AI data quality rules.</p>
          </Link>

          <Link href="/configs" className="group bg-white border border-[#EAECF0] rounded-2xl p-5 hover:border-amber-300 shadow-[0_4px_16px_rgba(15,23,42,0.03)] transition-all">
            <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-600 mb-4">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /></svg>
            </div>
            <h3 className="text-sm font-semibold text-slate-900 mb-1">Policies &amp; Alerts</h3>
            <p className="text-xs text-slate-500">Manage domain rules, Slack webhooks, and schedules.</p>
          </Link>
        </div>
      </div>
    </div>
  );
}
