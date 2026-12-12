'use client';
import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { middlewareApi } from '@/lib/middleware-client';

const CHART_COLORS = ['#10b981', '#06b6d4', '#f59e0b', '#f43f5e', '#a855f7', '#3b82f6'];

function SvgDonutChart({ segments, centerLabel, centerValue }) {
  const total = segments.reduce((sum, s) => sum + (Number(s.value) || 0), 0);
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  let cumulative = 0;

  return (
    <div className="flex items-center gap-6">
      <div className="relative w-32 h-32 shrink-0">
        <svg viewBox="0 0 110 110" className="w-full h-full -rotate-90">
          <circle cx="55" cy="55" r={radius} fill="transparent" stroke="rgba(15,23,42,0.08)" strokeWidth="14" />
          {total > 0 && segments.map((seg, idx) => {
            const val = Number(seg.value) || 0;
            if (val <= 0) return null;
            const dash = (val / total) * circumference;
            const offset = -cumulative;
            cumulative += dash;
            return (
              <circle
                key={idx}
                cx="55"
                cy="55"
                r={radius}
                fill="transparent"
                stroke={seg.color || CHART_COLORS[idx % CHART_COLORS.length]}
                strokeWidth="14"
                strokeDasharray={`${dash} ${circumference}`}
                strokeDashoffset={offset}
              />
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-lg font-bold tabular-nums text-slate-900">{centerValue}</span>
          <span className="text-[10px] uppercase tracking-wider text-slate-500">{centerLabel}</span>
        </div>
      </div>
      <div className="flex-1 space-y-2 min-w-0">
        {segments.length === 0 || total === 0 ? (
          <div className="text-xs text-slate-400 italic">No audit data recorded yet.</div>
        ) : segments.map((seg, idx) => (
          <div key={idx} className="flex items-center justify-between text-xs gap-2">
            <span className="flex items-center gap-2 text-slate-700 truncate">
              <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: seg.color || CHART_COLORS[idx % CHART_COLORS.length] }} />
              <span className="truncate">{seg.label}</span>
            </span>
            <span className="font-mono text-slate-500 tabular-nums shrink-0">
              {seg.value} ({((Number(seg.value) / total) * 100).toFixed(1)}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function AnomaliesPage() {
  const [violations, setViolations] = useState([]);
  const [history, setHistory] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [auditing, setAuditing] = useState(false);
  const [selectedTable, setSelectedTable] = useState('all');
  const [tableFilter, setTableFilter] = useState([]);
  const [savedSources, setSavedSources] = useState([]);
  const [selectedSourceId, setSelectedSourceId] = useState('');
  const [auditResult, setAuditResult] = useState(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [vRes, hRes, sumRes, tablesRes, sourcesRes] = await Promise.all([
        middlewareApi.fetchViolations(selectedTable === 'all' ? null : selectedTable),
        middlewareApi.fetchAuditHistory(25),
        middlewareApi.fetchAuditSummary().catch(() => ({ data: null })),
        middlewareApi.getTables(),
        middlewareApi.listDataSources()
      ]);

      if (vRes?.data) setViolations(vRes.data);
      if (hRes?.data) setHistory(hRes.data);
      if (sumRes?.data) setSummary(sumRes.data);
      if (tablesRes?.data) {
        setTableFilter(tablesRes.data.map(t => t.table_name));
      }
      if (sourcesRes?.data) {
        setSavedSources(sourcesRes.data);
        setSelectedSourceId(prev => prev || (sourcesRes.data[0]?.id ? String(sourcesRes.data[0].id) : ''));
      }
    } catch (e) {
      console.error("Failed to load audit and violation data:", e);
    } finally {
      setLoading(false);
    }
  }, [selectedTable]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleRunAudit = async () => {
    if (!selectedSourceId) {
      alert("Please save a Data Source first in the Database Navigator.");
      return;
    }
    setAuditing(true);
    setAuditResult(null);
    try {
      const targetTable = selectedTable === 'all' ? (tableFilter[0] || 'orders') : selectedTable;
      const res = await middlewareApi.runTableAudit(
        null,
        null,
        targetTable,
        null,
        Number(selectedSourceId)
      );

      if (res?.data) {
        setAuditResult(res.data);
        fetchData();
      }
    } catch (e) {
      alert("Pushdown audit execution failed: " + e.message);
    } finally {
      setAuditing(false);
    }
  };

  return (
    <div className="space-y-7">
      {/* Overlapping Header & KPI Card */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_12px_32px_rgba(15,23,42,0.06)] overflow-hidden">
        <div className="px-6 py-5 border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
              <Link href="/" className="hover:text-slate-700 transition-colors">Overview</Link>
              <span>/</span>
              <span className="text-slate-700 font-medium">Anomalies &amp; Audits</span>
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Audits &amp; Anomalies
            </h1>
            <p className="text-slate-500 text-xs mt-1">
              Pushdown audit telemetry and violation detection executed directly on target warehouses.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              value={selectedSourceId}
              onChange={(e) => setSelectedSourceId(e.target.value)}
              className="bg-[#F9FAFB] border border-slate-200 text-slate-800 text-sm rounded-xl px-3.5 py-2 focus:outline-none focus:border-emerald-500"
            >
              {savedSources.length === 0 ? (
                <option value="">No Saved Data Sources</option>
              ) : (
                savedSources.map(s => (
                  <option key={s.id} value={s.id}>{s.connection_name} ({s.source_type})</option>
                ))
              )}
            </select>

            <select
              value={selectedTable}
              onChange={(e) => setSelectedTable(e.target.value)}
              className="bg-[#F9FAFB] border border-slate-200 text-slate-800 text-sm rounded-xl px-3.5 py-2 focus:outline-none focus:border-emerald-500"
            >
              <option value="all">All Tables</option>
              {tableFilter.map(t => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>

            <button
              onClick={handleRunAudit}
              disabled={auditing}
              className="flex items-center gap-2 bg-[#1B2330] hover:bg-slate-800 text-white font-semibold text-sm px-5 py-2 rounded-xl shadow-sm disabled:opacity-50 transition-all cursor-pointer"
            >
              <svg className={`w-4 h-4 text-emerald-400 ${auditing ? 'animate-spin' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              {auditing ? 'Executing Pushdown Audit...' : 'Run Pushdown Audit'}
            </button>
          </div>
        </div>

        {/* Stat Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
          <div className="p-6">
            <div className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Total Logged Violations</div>
            <div className="text-3xl font-bold tabular-nums text-rose-600">{violations.length}</div>
          </div>
          <div className="p-6">
            <div className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Total Pushdown Audits</div>
            <div className="text-3xl font-bold tabular-nums text-blue-600">{history.length}</div>
          </div>
          <div className="p-6">
            <div className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Avg Execution Latency</div>
            <div className="text-3xl font-bold tabular-nums text-emerald-600">
              {history.length > 0
                ? `${Math.round(history.reduce((acc, h) => acc + (parseFloat(h.execution_duration_ms) || 0), 0) / history.length)}ms`
                : '0ms'}
            </div>
          </div>
          <div className="p-6">
            <div className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-2">Overall Outlier Rate</div>
            <div className="text-3xl font-bold text-amber-600 tabular-nums">
              {summary ? `${summary.overall_outlier_rate}%` : '0%'}
            </div>
          </div>
        </div>
      </div>

      {/* Audit Results Banner */}
      {auditResult && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-6 text-emerald-900 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2 font-bold text-base text-emerald-800">
              <svg className="w-5 h-5 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 13l4 4L19 7" /></svg>
              Audit Run #{auditResult.audit_run_id} Completed
            </div>
            <span className="text-xs bg-emerald-100 text-emerald-800 border border-emerald-200 px-3 py-1 rounded-full font-mono">
              {auditResult.execution_duration_ms}ms execution
            </span>
          </div>
          <div className="grid grid-cols-3 gap-4 text-sm mt-3 pt-3 border-t border-emerald-200">
            <div>
              <span className="text-emerald-700">Target Table:</span> <strong className="text-slate-900">{auditResult.table_name}</strong>
            </div>
            <div>
              <span className="text-emerald-700">Rules Evaluated:</span> <strong className="text-blue-700">{auditResult.total_rules_evaluated}</strong>
            </div>
            <div>
              <span className="text-emerald-700">Violations Found:</span> <strong className="text-rose-600">{auditResult.total_violations_found}</strong>
            </div>
          </div>
        </div>
      )}

      {/* Pie / Donut Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-5">Clean vs. Outlier Records</h2>
          <SvgDonutChart
            centerValue={summary ? `${summary.clean_rate}%` : '100%'}
            centerLabel="Clean"
            segments={[
              { label: 'Clean Records', value: Math.max(0, (summary?.total_rows_checked || 0) - (summary?.total_violations_found || 0)), color: '#10b981' },
              { label: 'Outlier / Violations', value: summary?.total_violations_found || 0, color: '#f43f5e' },
            ]}
          />
        </div>
        <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-6">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-5">Violations by DQ Dimension</h2>
          <SvgDonutChart
            centerValue={violations.length}
            centerLabel="Alerts"
            segments={(summary?.by_dimension || []).map((d, i) => ({
              label: d.label,
              value: Number(d.count || 0),
              color: CHART_COLORS[i % CHART_COLORS.length],
            }))}
          />
        </div>
      </div>

      {/* Main Grid: Violations & History */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Violations Feed (2 Cols) */}
        <div className="lg:col-span-2 bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-6">
          <h2 className="text-base font-semibold text-slate-900 mb-4 flex items-center justify-between">
            <span>Detected Violations &amp; Anomaly Samples</span>
            <span className="text-xs font-mono text-slate-500 bg-slate-100 px-2.5 py-1 rounded-md">{violations.length} record(s)</span>
          </h2>

          {loading ? (
            <div className="p-8 text-center text-slate-500 text-sm">Loading violations...</div>
          ) : violations.length === 0 ? (
            <div className="p-12 text-center text-slate-500 text-sm border border-dashed border-slate-200 rounded-xl bg-[#F9FAFB]">
              No violations detected for this tenant. Run a pushdown audit above to verify data health!
            </div>
          ) : (
            <div className="space-y-3 max-h-[550px] overflow-y-auto pr-2">
              {violations.map((v, i) => {
                let details = {};
                try {
                  details = typeof v.violation_details === 'string' ? JSON.parse(v.violation_details) : (v.violation_details || {});
                } catch (e) {
                  details = {};
                }

                return (
                  <div key={v.id || i} className="bg-[#F9FAFB] border border-slate-200 rounded-xl p-4 hover:border-slate-300 transition-all">
                    <div className="flex items-center justify-between gap-3 mb-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900 text-sm">{v.table_name}.{v.column_name}</span>
                        <span className="text-xs bg-blue-50 text-blue-700 border border-blue-200 px-2 py-0.5 rounded font-mono">
                          {v.rule_type}
                        </span>
                      </div>
                      <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200">
                        {details.severity || 'CRITICAL'}
                      </span>
                    </div>

                    {v.offending_value && (
                      <div className="text-xs text-slate-700 font-mono bg-white px-3 py-1.5 rounded-lg border border-slate-200 mb-2 truncate">
                        <span className="text-slate-400">Sample Offending Value:</span> {v.offending_value}
                      </div>
                    )}

                    <div className="flex items-center justify-between text-xs text-slate-500 mt-2">
                      <span>Dimension: <strong className="text-slate-700">{v.dq_type || 'Validity'}</strong></span>
                      <span>{new Date(v.detected_at).toLocaleString()}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Audit History (1 Col) */}
        <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-6">
          <h2 className="text-base font-semibold text-slate-900 mb-4 flex items-center justify-between">
            <span>Pushdown Audit Runs</span>
            <span className="text-xs font-mono text-slate-500 bg-slate-100 px-2.5 py-1 rounded-md">{history.length} run(s)</span>
          </h2>

          {loading ? (
            <div className="p-8 text-center text-slate-500 text-sm">Loading history...</div>
          ) : history.length === 0 ? (
            <div className="p-12 text-center text-slate-500 text-sm border border-dashed border-slate-200 rounded-xl bg-[#F9FAFB]">
              No audit runs recorded yet.
            </div>
          ) : (
            <div className="space-y-3 max-h-[550px] overflow-y-auto pr-1">
              {history.map((h) => (
                <div key={h.id} className="bg-[#F9FAFB] border border-slate-200 rounded-xl p-3.5 text-xs">
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-slate-900">Run #{h.id}: {h.table_name}</span>
                    <span className="text-emerald-700 font-mono text-[11px] bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">{h.execution_duration_ms}ms</span>
                  </div>
                  <div className="flex items-center justify-between text-slate-500 mt-2">
                    <span>Evaluated: <strong className="text-blue-700">{h.total_rules_evaluated}</strong></span>
                    <span>Violations: <strong className={h.total_violations_found > 0 ? 'text-rose-600' : 'text-emerald-600'}>{h.total_violations_found}</strong></span>
                    <span>Outlier: <strong className="text-amber-600 font-mono">{h.outlier_rate ?? 0}%</strong></span>
                  </div>
                  <div className="text-[10px] text-slate-400 mt-2 text-right">
                    {new Date(h.started_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
