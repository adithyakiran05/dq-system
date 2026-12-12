'use client';
import { useState, useEffect } from 'react';
import { middlewareApi } from '@/lib/middleware-client';

export default function Home() {
  const [rules, setRules] = useState([]);
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filterType, setFilterType] = useState('All');
  const [customConfigText, setCustomConfigText] = useState('');
  const [selectedFile, setSelectedFile] = useState(null);
  const [savingConfig, setSavingConfig] = useState(false);
  const [configs, setConfigs] = useState([]);
  const [showAddConfig, setShowAddConfig] = useState(false);
  const [showManageConfigs, setShowManageConfigs] = useState(false);
  const [alertChannels, setAlertChannels] = useState([]);
  const [auditSchedules, setAuditSchedules] = useState([]);
  const [savedSources, setSavedSources] = useState([]);
  const [newChannel, setNewChannel] = useState({ channel_name: '', channel_type: 'slack', target: '', min_severity: 'HIGH' });
  const [newSchedule, setNewSchedule] = useState({ data_source_id: '', table_name: '', frequency: 'daily' });

  const fetchRules = async (isBackground = false) => {
    if (!isBackground) setLoading(true);
    try {
      const res = await middlewareApi.getProposedRules();
      setRules(res.data || []);
    } catch (e) {
      console.warn("Could not fetch rules:", e);
    } finally {
      if (!isBackground) setLoading(false);
    }
  };

  const fetchConfigs = async () => {
    try {
      const res = await middlewareApi.getConfigs();
      setConfigs(res.data || []);
    } catch (e) {
      console.warn("Could not fetch configs:", e);
    }
  };

  const fetchAlertsAndSchedules = async () => {
    try {
      const [chRes, schRes, srcRes] = await Promise.all([
        middlewareApi.listAlertChannels(),
        middlewareApi.listAuditSchedules(),
        middlewareApi.listDataSources(),
      ]);
      if (chRes?.data) setAlertChannels(chRes.data);
      if (schRes?.data) setAuditSchedules(schRes.data);
      if (srcRes?.data) {
        setSavedSources(srcRes.data);
        setNewSchedule(prev => prev.data_source_id ? prev : { ...prev, data_source_id: String(srcRes.data[0]?.id || '') });
      }
    } catch (e) {
      console.warn("Could not fetch alerts/schedules:", e);
    }
  };

  useEffect(() => {
    fetchRules();
    fetchConfigs();
    fetchAlertsAndSchedules();
    
    // Background polling: sync every 20s when visible
    const interval = setInterval(() => {
      if (!document.hidden) {
        fetchConfigs();
      }
    }, 20000);
    
    return () => clearInterval(interval);
  }, []);

  const handleSaveConfig = async () => {
    if (!customConfigText.trim() && !selectedFile) {
      alert("Please enter configuration text or select a PDF file.");
      return;
    }
    
    setSavingConfig(true);
    try {
      if (selectedFile) {
        await middlewareApi.uploadConfigFile(selectedFile);
        setSavingConfig(false);
        alert("Policy file parsed and saved to your workspace!");
        setSelectedFile(null);
        fetchConfigs();
      } else {
        // Plain text flow via Middleware
        await middlewareApi.saveConfig(customConfigText);
        setSavingConfig(false);
        setCustomConfigText('');
        fetchConfigs();
        alert("Custom configurations saved successfully!");
      }
    } catch (e) {
      console.warn("Save config error:", e);
      setSavingConfig(false);
      alert("Error saving configs: " + e.message);
    }
  };

  const handleDeleteConfig = async (id) => {
    if (!confirm("Are you sure you want to delete this configuration?")) return;
    try {
      setConfigs(prev => prev.filter(c => c.id !== id));
      await middlewareApi.deleteConfig(id);
      fetchConfigs();
    } catch (e) {
      console.warn("Failed to delete config:", e);
    }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      await middlewareApi.triggerAgent();
      setGenerating(false);
      alert("Generation started in AWS AgentCore via Middleware! Rules will appear here shortly.");
    } catch (e) {
      console.warn("Generate error:", e);
      setGenerating(false);
      alert("Failed to start generation: " + e.message);
    }
  };

  const handleApprove = async (id) => {
    setRules(prev => prev.filter(r => r.id !== id));
    try {
      await middlewareApi.approveRule(id);
    } catch (e) {
      console.warn("Approve error:", e);
      fetchRules(true);
    }
  };

  const handleReject = async (id) => {
    setRules(prev => prev.filter(r => r.id !== id));
    try {
      await middlewareApi.rejectRule(id);
    } catch (e) {
      console.warn("Reject error:", e);
      fetchRules(true);
    }
  };

  const handleApproveAll = async () => {
    const ids = filteredRules.map(r => r.id);
    if (!ids.length) return;
    setRules(prev => prev.filter(r => !ids.includes(r.id)));
    try {
      await middlewareApi.approveAllRules(ids);
    } catch (e) {
      console.warn("Approve all error:", e);
      fetchRules(true);
    }
  };

  const handleRejectAll = async () => {
    const ids = filteredRules.map(r => r.id);
    if (!ids.length) return;
    setRules(prev => prev.filter(r => !ids.includes(r.id)));
    try {
      await middlewareApi.rejectAllRules(ids);
    } catch (e) {
      console.warn("Reject all error:", e);
      fetchRules(true);
    }
  };

  // Derive unique DQ types for the filter dropdown
  const dqTypes = ['All', ...new Set(rules.map(r => r.dq_type).filter(Boolean))];

  // Filter rules based on dropdown
  const filteredRules = rules.filter(r => 
    filterType === 'All' ? true : r.dq_type === filterType
  );

  return (
    <div className="space-y-7">
      {/* Overlapping Header Card */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_12px_32px_rgba(15,23,42,0.06)] p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Policies, Alerts &amp; Schedules
          </h1>
          <p className="text-slate-500 text-xs mt-1">
            Upload domain policy documents, manage custom constraints, and configure automated audit alerts.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => setShowAddConfig(!showAddConfig)}
            className="bg-white hover:bg-slate-50 border border-slate-200 px-4 py-2 rounded-xl text-sm font-semibold transition-colors text-slate-700 cursor-pointer"
          >
            {showAddConfig ? "Hide Add Config" : "Add Custom Config"}
          </button>
          <button
            onClick={() => setShowManageConfigs(!showManageConfigs)}
            className="bg-white hover:bg-slate-50 border border-slate-200 px-4 py-2 rounded-xl text-sm font-semibold transition-colors text-slate-700 cursor-pointer"
          >
            {showManageConfigs ? "Hide Manage Configs" : "Manage Configs"}
          </button>
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="bg-[#1B2330] hover:bg-slate-800 text-white font-semibold px-5 py-2 rounded-xl text-sm transition-colors disabled:opacity-50 cursor-pointer"
          >
            {generating ? "Triggering..." : "Generate New Rules"}
          </button>
        </div>
      </div>

      {showAddConfig && (
        <div className="bg-white rounded-2xl border border-[#EAECF0] p-6 shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
          <h2 className="text-base font-semibold mb-1 text-slate-900">Custom Business Constraints (Optional)</h2>
          <p className="text-slate-500 text-xs mb-4">
            Provide specific requirements for rule generation as plain text or upload a PDF/TXT document.
          </p>
          <div className="flex flex-col gap-4 mb-4">
            <textarea
              value={customConfigText}
              onChange={(e) => setCustomConfigText(e.target.value)}
              disabled={!!selectedFile}
              className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl p-4 text-sm text-slate-900 h-32 focus:outline-none focus:border-emerald-500 disabled:opacity-50"
              placeholder="Type your custom requirements here..."
            />
            <div className="flex items-center gap-4">
              <span className="text-slate-500 text-sm font-medium">OR upload a PDF / TXT:</span>
              <input
                type="file"
                accept=".pdf,.txt"
                onChange={(e) => setSelectedFile(e.target.files[0])}
                disabled={customConfigText.length > 0}
                className="text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-xs file:font-semibold file:bg-emerald-50 file:text-emerald-700 hover:file:bg-emerald-100 disabled:opacity-50"
              />
            </div>
          </div>
          <button
            onClick={handleSaveConfig}
            disabled={savingConfig}
            className="bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-2 rounded-xl text-sm font-semibold transition-colors disabled:opacity-50 cursor-pointer"
          >
            {savingConfig ? "Saving..." : "Save Custom Configs"}
          </button>
        </div>
      )}

      {showManageConfigs && configs.length > 0 && (
        <div className="bg-white rounded-2xl border border-[#EAECF0] p-6 shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
          <h2 className="text-base font-semibold mb-4 text-slate-900">Active Configurations</h2>
          <div className="space-y-3">
            {configs.map(conf => (
              <div key={conf.id} className="bg-[#F9FAFB] border border-slate-200 rounded-xl p-4 flex justify-between items-center">
                <div className="flex-1 pr-4">
                  <p className="text-slate-800 text-sm font-mono truncate max-w-4xl">{conf.config_text.substring(0, 150)}{conf.config_text.length > 150 ? '...' : ''}</p>
                  <p className="text-slate-400 text-xs mt-1">Uploaded: {new Date(conf.created_at).toLocaleString()}</p>
                </div>
                <button
                  onClick={() => handleDeleteConfig(conf.id)}
                  className="bg-rose-50 text-rose-600 hover:bg-rose-600 hover:text-white border border-rose-200 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-[#EAECF0] overflow-hidden shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
        {/* Toolbar for bulk actions and filtering */}
        <div className="p-4 border-b border-slate-100 bg-[#F9FAFB] flex flex-wrap justify-between items-center gap-3">
          <div className="flex items-center gap-3">
            <label className="text-xs text-slate-500 font-semibold uppercase tracking-wider">Filter by DQ Type:</label>
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-emerald-500 text-slate-800"
            >
              {dqTypes.map(type => (
                <option key={type} value={type}>{type || 'Unknown'}</option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={handleApproveAll}
              disabled={filteredRules.length === 0}
              className="bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              Approve All ({filteredRules.length})
            </button>
            <button
              onClick={handleRejectAll}
              disabled={filteredRules.length === 0}
              className="bg-rose-600 hover:bg-rose-500 text-white px-4 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              Reject All ({filteredRules.length})
            </button>
          </div>
        </div>

        {loading ? (
          <div className="p-8 text-center text-slate-500 text-sm">Loading rules...</div>
        ) : filteredRules.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">No proposed rules found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#F9FAFB] border-b border-slate-200">
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Table</th>
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Column</th>
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">DQ Type</th>
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Rule</th>
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Config</th>
                  <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRules.map(rule => (
                  <tr key={rule.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="p-4 text-sm font-medium text-slate-900">{rule.table_name}</td>
                    <td className="p-4 text-sm text-slate-700">{rule.column_name}</td>
                    <td className="p-4">
                      <span className="px-2.5 py-0.5 bg-blue-50 text-blue-700 border border-blue-200 rounded-full text-xs font-semibold">
                        {rule.dq_type || 'Unknown'}
                      </span>
                    </td>
                    <td className="p-4">
                      <span className="px-2.5 py-0.5 bg-slate-100 text-slate-700 border border-slate-200 rounded-full text-xs font-semibold font-mono">
                        {rule.rule_type}
                      </span>
                    </td>
                    <td className="p-4 text-xs font-mono text-slate-600">
                      {JSON.stringify(rule.rule_config)}
                    </td>
                    <td className="p-4 flex gap-2">
                      <button
                        onClick={() => handleApprove(rule.id)}
                        className="bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => handleReject(rule.id)}
                        className="bg-rose-600 hover:bg-rose-500 text-white px-3 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                      >
                        Reject
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Self-Serve Alert Channels & Audit Schedules */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Alert Channels */}
        <div className="bg-white rounded-2xl border border-[#EAECF0] p-6 shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
          <h2 className="text-base font-semibold text-slate-900 mb-1">Violation Alert Channels</h2>
          <p className="text-xs text-slate-500 mb-4">Send real-time Slack or Webhook notifications when pushdown audits find violations.</p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-3">
            <input
              type="text"
              placeholder="Channel Name (e.g. #data-alerts)"
              value={newChannel.channel_name}
              onChange={(e) => setNewChannel(p => ({ ...p, channel_name: e.target.value }))}
              className="bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900"
            />
            <select
              value={newChannel.channel_type}
              onChange={(e) => setNewChannel(p => ({ ...p, channel_type: e.target.value }))}
              className="bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900"
            >
              <option value="slack">Slack Webhook</option>
              <option value="webhook">Custom JSON Webhook</option>
              <option value="email">Email</option>
            </select>
          </div>
          <div className="flex gap-2 mb-4">
            <input
              type="text"
              placeholder="https://hooks.slack.com/services/... or email"
              value={newChannel.target}
              onChange={(e) => setNewChannel(p => ({ ...p, target: e.target.value }))}
              className="flex-1 bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900"
            />
            <select
              value={newChannel.min_severity}
              onChange={(e) => setNewChannel(p => ({ ...p, min_severity: e.target.value }))}
              className="bg-[#F9FAFB] border border-slate-200 rounded-lg px-2 py-2 text-xs text-slate-900"
            >
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH">HIGH+</option>
              <option value="MEDIUM">MEDIUM+</option>
              <option value="LOW">ALL</option>
            </select>
            <button
              onClick={async () => {
                if (!newChannel.channel_name || !newChannel.target) return;
                await middlewareApi.saveAlertChannel(newChannel.channel_name, newChannel.channel_type, newChannel.target, newChannel.min_severity);
                setNewChannel({ channel_name: '', channel_type: 'slack', target: '', min_severity: 'HIGH' });
                fetchAlertsAndSchedules();
              }}
              className="bg-[#1B2330] hover:bg-slate-800 text-white font-semibold px-3.5 py-2 rounded-lg text-xs cursor-pointer"
            >
              Add
            </button>
          </div>

          <div className="space-y-2">
            {alertChannels.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No alert channels configured yet.</div>
            ) : alertChannels.map(ch => (
              <div key={ch.id} className="flex items-center justify-between bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-slate-900">{ch.channel_name}</span>
                  <span className="ml-2 px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 uppercase text-[10px]">{ch.channel_type}</span>
                  <span className="ml-2 text-slate-500">{ch.min_severity}+</span>
                </div>
                <button
                  onClick={async () => { await middlewareApi.deleteAlertChannel(ch.id); fetchAlertsAndSchedules(); }}
                  className="text-rose-600 hover:text-rose-700 text-xs font-medium cursor-pointer"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Audit Schedules */}
        <div className="bg-white rounded-2xl border border-[#EAECF0] p-6 shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
          <h2 className="text-base font-semibold text-slate-900 mb-1">Automated Audit Schedules</h2>
          <p className="text-xs text-slate-500 mb-4">Schedule recurring pushdown audits on your saved data sources.</p>

          <div className="flex flex-wrap gap-2 mb-4">
            <select
              value={newSchedule.data_source_id}
              onChange={(e) => setNewSchedule(p => ({ ...p, data_source_id: e.target.value }))}
              className="flex-1 bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900"
            >
              {savedSources.length === 0 ? (
                <option value="">No Saved Sources</option>
              ) : savedSources.map(s => (
                <option key={s.id} value={s.id}>{s.connection_name}</option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Table name (e.g. orders)"
              value={newSchedule.table_name}
              onChange={(e) => setNewSchedule(p => ({ ...p, table_name: e.target.value }))}
              className="w-36 bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900"
            />
            <select
              value={newSchedule.frequency}
              onChange={(e) => setNewSchedule(p => ({ ...p, frequency: e.target.value }))}
              className="bg-[#F9FAFB] border border-slate-200 rounded-lg px-2 py-2 text-xs text-slate-900"
            >
              <option value="hourly">Hourly</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
            <button
              onClick={async () => {
                if (!newSchedule.data_source_id || !newSchedule.table_name) return;
                await middlewareApi.saveAuditSchedule(Number(newSchedule.data_source_id), newSchedule.table_name, newSchedule.frequency);
                setNewSchedule(p => ({ ...p, table_name: '' }));
                fetchAlertsAndSchedules();
              }}
              className="bg-emerald-600 hover:bg-emerald-500 text-white px-3.5 py-2 rounded-lg text-xs font-semibold cursor-pointer"
            >
              Schedule
            </button>
          </div>

          <div className="space-y-2">
            {auditSchedules.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No automated schedules configured yet.</div>
            ) : auditSchedules.map(sch => (
              <div key={sch.id} className="flex items-center justify-between bg-[#F9FAFB] border border-slate-200 rounded-lg px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-slate-900">{sch.table_name}</span>
                  <span className="ml-2 text-slate-500">({sch.connection_name || `Source #${sch.data_source_id}`})</span>
                  <span className="ml-2 px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 uppercase text-[10px]">{sch.frequency}</span>
                </div>
                <button
                  onClick={async () => { await middlewareApi.deleteAuditSchedule(sch.id); fetchAlertsAndSchedules(); }}
                  className="text-rose-600 hover:text-rose-700 text-xs font-medium cursor-pointer"
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
