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
        if (selectedFile.type !== 'application/pdf' && selectedFile.type !== 'text/plain') {
          throw new Error("Only PDF and TXT files are supported");
        }
        
        // 1. Get Presigned URL directly from Middleware
        const presignRes = await middlewareApi.getPresignedUrl(selectedFile.name, selectedFile.type);
        const { url } = presignRes.data;
        
        // 2. Upload directly to S3
        const uploadRes = await fetch(url, {
          method: 'PUT',
          headers: {
            'Content-Type': selectedFile.type
          },
          body: selectedFile
        });
        
        if (!uploadRes.ok) throw new Error("Failed to upload to S3");
        setSavingConfig(false);
        alert("File uploaded successfully! Processing will happen in the background.");
        setSelectedFile(null);
        setTimeout(fetchConfigs, 3000); // Wait for processing
        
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
    <div className="min-h-screen bg-[#090b0e] text-white p-8">
      <div className="max-w-7xl mx-auto">
        <div className="flex justify-between items-center mb-8">
          <h1 className="text-3xl font-bold bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent">
            DQ Rules Review
          </h1>
          <div className="flex gap-4">
            <button 
              onClick={() => setShowAddConfig(!showAddConfig)}
              className="bg-slate-700 hover:bg-slate-600 px-4 py-2 rounded-lg text-sm font-semibold transition-colors text-slate-200"
            >
              {showAddConfig ? "Hide Add Config" : "Add Custom Config"}
            </button>
            <button 
              onClick={() => setShowManageConfigs(!showManageConfigs)}
              className="bg-slate-700 hover:bg-slate-600 px-4 py-2 rounded-lg text-sm font-semibold transition-colors text-slate-200"
            >
              {showManageConfigs ? "Hide Manage Configs" : "Manage Configs"}
            </button>
            <button 
              onClick={handleGenerate}
              disabled={generating}
              className="bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold px-6 py-2 rounded-lg font-semibold transition-colors disabled:opacity-50"
            >
              {generating ? "Triggering..." : "Generate New Rules"}
            </button>
          </div>
        </div>

        {showAddConfig && (
          <div className="bg-[#11141b] rounded-xl border border-white/[0.08] p-6 mb-8 shadow-xl">
          <h2 className="text-xl font-semibold mb-2 text-slate-200">Custom Business Constraints (Optional)</h2>
          <p className="text-slate-400 text-sm mb-4">
            Provide specific requirements for rule generation as plain text or upload a PDF document.
          </p>
          <div className="flex flex-col gap-4 mb-4">
            <textarea
              value={customConfigText}
              onChange={(e) => setCustomConfigText(e.target.value)}
              disabled={!!selectedFile}
              className="w-full bg-[#090b0e] border border-slate-600 rounded-lg p-4 text-sm text-slate-200 h-32 focus:outline-none focus:border-indigo-500 disabled:opacity-50"
              placeholder="Type your custom requirements here..."
            />
            <div className="flex items-center gap-4">
              <span className="text-slate-400 text-sm font-medium">OR upload a PDF:</span>
              <input 
                type="file" 
                accept=".pdf,.txt"
                onChange={(e) => setSelectedFile(e.target.files[0])}
                disabled={customConfigText.length > 0}
                className="text-sm text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100 disabled:opacity-50"
              />
            </div>
          </div>
          <button
            onClick={handleSaveConfig}
            disabled={savingConfig}
            className="bg-purple-600 hover:bg-purple-700 px-4 py-2 rounded-lg text-sm font-semibold transition-colors disabled:opacity-50"
          >
            {savingConfig ? "Saving..." : "Save Custom Configs"}
          </button>
        </div>
        )}

        {showManageConfigs && configs.length > 0 && (
          <div className="bg-[#11141b] rounded-xl border border-white/[0.08] p-6 mb-8 shadow-xl">
            <h2 className="text-xl font-semibold mb-4 text-slate-200">Active Configurations</h2>
            <div className="space-y-3">
              {configs.map(conf => (
                <div key={conf.id} className="bg-[#090b0e]/60 border border-white/[0.08] rounded-lg p-4 flex justify-between items-center">
                  <div className="flex-1 pr-4">
                    <p className="text-slate-300 text-sm font-mono truncate max-w-4xl">{conf.config_text.substring(0, 150)}{conf.config_text.length > 150 ? '...' : ''}</p>
                    <p className="text-slate-500 text-xs mt-1">Uploaded: {new Date(conf.created_at).toLocaleString()}</p>
                  </div>
                  <button 
                    onClick={() => handleDeleteConfig(conf.id)}
                    className="bg-red-500/10 text-red-400 hover:bg-red-500 hover:text-white border border-red-500/20 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors"
                  >
                    Delete
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="bg-[#11141b] rounded-xl border border-white/[0.08] overflow-hidden shadow-xl">
          {/* Toolbar for bulk actions and filtering */}
          <div className="p-4 border-b border-white/[0.08] bg-[#090b0e]/40 flex justify-between items-center">
            <div className="flex items-center gap-4">
              <label className="text-sm text-slate-400 font-medium">Filter by DQ Type:</label>
              <select 
                value={filterType}
                onChange={(e) => setFilterType(e.target.value)}
                className="bg-[#11141b] border border-slate-600 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:border-indigo-500 text-slate-200"
              >
                {dqTypes.map(type => (
                  <option key={type} value={type}>{type || 'Unknown'}</option>
                ))}
              </select>
            </div>
            
            <div className="flex items-center gap-3">
              <button 
                onClick={handleApproveAll}
                disabled={filteredRules.length === 0}
                className="bg-emerald-600 hover:bg-emerald-700 px-4 py-1.5 rounded-md text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Approve All ({filteredRules.length})
              </button>
              <button 
                onClick={handleRejectAll}
                disabled={filteredRules.length === 0}
                className="bg-red-500 hover:bg-red-600 px-4 py-1.5 rounded-md text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Reject All ({filteredRules.length})
              </button>
            </div>
          </div>

          {loading ? (
            <div className="p-8 text-center text-slate-400">Loading rules...</div>
          ) : filteredRules.length === 0 ? (
            <div className="p-8 text-center text-slate-400">No proposed rules found.</div>
          ) : (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#090b0e]/60 border-b border-white/[0.08]">
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">Table</th>
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">Column</th>
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">DQ Type</th>
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">Rule</th>
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">Config</th>
                  <th className="p-4 text-slate-400 font-semibold text-sm uppercase">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredRules.map(rule => (
                  <tr key={rule.id} className="border-b border-white/[0.06] hover:bg-slate-700/20 transition-colors">
                    <td className="p-4 text-sm font-medium">{rule.table_name}</td>
                    <td className="p-4 text-sm">{rule.column_name}</td>
                    <td className="p-4">
                      <span className="px-3 py-1 bg-sky-500/10 text-sky-400 border border-sky-500/20 rounded-full text-xs font-semibold">
                        {rule.dq_type || 'Unknown'}
                      </span>
                    </td>
                    <td className="p-4">
                      <span className="px-3 py-1 bg-indigo-500/20 text-indigo-300 rounded-full text-xs font-semibold">
                        {rule.rule_type}
                      </span>
                    </td>
                    <td className="p-4 text-xs font-mono text-slate-300">
                      {JSON.stringify(rule.rule_config)}
                    </td>
                    <td className="p-4 flex gap-2">
                      <button 
                        onClick={() => handleApprove(rule.id)}
                        className="bg-emerald-600 hover:bg-emerald-700 px-3 py-1 rounded text-xs font-medium transition-colors"
                      >
                        Approve
                      </button>
                      <button 
                        onClick={() => handleReject(rule.id)}
                        className="bg-red-500 hover:bg-red-600 px-3 py-1 rounded text-xs font-medium transition-colors"
                      >
                        Reject
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Self-Serve Alert Channels & Audit Schedules */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mt-10">
          {/* Alert Channels */}
          <div className="bg-[#11141b] rounded-xl border border-white/[0.08] p-6 shadow-xl">
            <h2 className="text-lg font-bold text-white mb-1">Violation Alert Channels</h2>
            <p className="text-xs text-slate-400 mb-4">Send real-time Slack or Webhook notifications when pushdown audits find violations.</p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-3">
              <input
                type="text"
                placeholder="Channel Name (e.g. #data-alerts)"
                value={newChannel.channel_name}
                onChange={(e) => setNewChannel(p => ({ ...p, channel_name: e.target.value }))}
                className="bg-[#090b0e] border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white"
              />
              <select
                value={newChannel.channel_type}
                onChange={(e) => setNewChannel(p => ({ ...p, channel_type: e.target.value }))}
                className="bg-[#090b0e] border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white"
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
                className="flex-1 bg-[#090b0e] border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white"
              />
              <select
                value={newChannel.min_severity}
                onChange={(e) => setNewChannel(p => ({ ...p, min_severity: e.target.value }))}
                className="bg-[#090b0e] border border-white/[0.08] rounded-lg px-2 py-2 text-xs text-white"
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
                className="bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer"
              >
                Add
              </button>
            </div>

            <div className="space-y-2">
              {alertChannels.length === 0 ? (
                <div className="text-xs text-slate-500 italic">No alert channels configured yet.</div>
              ) : alertChannels.map(ch => (
                <div key={ch.id} className="flex items-center justify-between bg-[#090b0e]/70 border border-white/[0.06] rounded-lg px-3 py-2 text-xs">
                  <div>
                    <span className="font-semibold text-white">{ch.channel_name}</span>
                    <span className="ml-2 px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 uppercase text-[10px]">{ch.channel_type}</span>
                    <span className="ml-2 text-slate-400">{ch.min_severity}+</span>
                  </div>
                  <button
                    onClick={async () => { await middlewareApi.deleteAlertChannel(ch.id); fetchAlertsAndSchedules(); }}
                    className="text-red-400 hover:text-red-300 text-xs cursor-pointer"
                  >
                    Delete
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Audit Schedules */}
          <div className="bg-[#11141b] rounded-xl border border-white/[0.08] p-6 shadow-xl">
            <h2 className="text-lg font-bold text-white mb-1">Automated Audit Schedules</h2>
            <p className="text-xs text-slate-400 mb-4">Schedule recurring pushdown audits on your saved data sources.</p>

            <div className="flex flex-wrap gap-2 mb-4">
              <select
                value={newSchedule.data_source_id}
                onChange={(e) => setNewSchedule(p => ({ ...p, data_source_id: e.target.value }))}
                className="flex-1 bg-[#090b0e] border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white"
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
                className="w-36 bg-[#090b0e] border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white"
              />
              <select
                value={newSchedule.frequency}
                onChange={(e) => setNewSchedule(p => ({ ...p, frequency: e.target.value }))}
                className="bg-[#090b0e] border border-white/[0.08] rounded-lg px-2 py-2 text-xs text-white"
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
                className="bg-emerald-600 hover:bg-emerald-500 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer"
              >
                Schedule
              </button>
            </div>

            <div className="space-y-2">
              {auditSchedules.length === 0 ? (
                <div className="text-xs text-slate-500 italic">No automated schedules configured yet.</div>
              ) : auditSchedules.map(sch => (
                <div key={sch.id} className="flex items-center justify-between bg-[#090b0e]/70 border border-white/[0.06] rounded-lg px-3 py-2 text-xs">
                  <div>
                    <span className="font-semibold text-white">{sch.table_name}</span>
                    <span className="ml-2 text-slate-400">({sch.connection_name || `Source #${sch.data_source_id}`})</span>
                    <span className="ml-2 px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 uppercase text-[10px]">{sch.frequency}</span>
                  </div>
                  <button
                    onClick={async () => { await middlewareApi.deleteAuditSchedule(sch.id); fetchAlertsAndSchedules(); }}
                    className="text-red-400 hover:text-red-300 text-xs cursor-pointer"
                  >
                    Delete
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
