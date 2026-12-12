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
  const [showConfigs, setShowConfigs] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterTable, setFilterTable] = useState('All');
  const [currentPage, setCurrentPage] = useState(1);
  const [rulesPerPage, setRulesPerPage] = useState(15);
  const [profiling, setProfiling] = useState(false);
  const [activeTab, setActiveTab] = useState('review');
  const [history, setHistory] = useState([]);
  const [activeRules, setActiveRules] = useState([]);
  const [editingActiveId, setEditingActiveId] = useState(null);
  const [editActiveConfigText, setEditActiveConfigText] = useState('');
  const [editActiveSeverity, setEditActiveSeverity] = useState('MEDIUM');
  
  // Rule Parameterization & Selection State
  const [editingRuleId, setEditingRuleId] = useState(null);
  const [editConfigText, setEditConfigText] = useState('');
  const [selectedRuleIds, setSelectedRuleIds] = useState([]);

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

  const fetchHistory = async () => {
    try {
      const res = await middlewareApi.getRulesHistory();
      setHistory(res.data || []);
    } catch (e) {
      console.warn("Could not fetch history:", e);
    }
  };

  const fetchActiveRules = async () => {
    try {
      const res = await middlewareApi.getActiveRules();
      setActiveRules(res.data || []);
    } catch (e) {
      console.warn("Could not fetch active rules:", e);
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

  useEffect(() => {
    fetchRules();
    fetchConfigs();
    fetchHistory();
    fetchActiveRules();
    
    // Background polling: sync proposed rules every 15s without saturating the connection
    const interval = setInterval(() => {
      if (!document.hidden) {
        fetchRules(true);
      }
    }, 15000);
    
    return () => clearInterval(interval);
  }, []);

  // Fetch history or active rules when user switches tabs
  useEffect(() => {
    if (activeTab === 'history') {
      fetchHistory();
    } else if (activeTab === 'active') {
      fetchActiveRules();
    }
  }, [activeTab]);

  // Fetch configs when user opens the custom configs panel
  useEffect(() => {
    if (showConfigs) {
      fetchConfigs();
    }
  }, [showConfigs]);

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
      // Optimistically remove from list
      setConfigs(prev => prev.filter(c => c.id !== id));
      await middlewareApi.deleteConfig(id);
      fetchConfigs();
    } catch (e) {
      console.warn("Failed to delete config:", e);
      fetchConfigs();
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

  const handleProfile = async () => {
    setProfiling(true);
    try {
      await middlewareApi.triggerProfiler();
      setProfiling(false);
      alert("Profiler Lambda started via Middleware! It will take about 60 seconds to scan the database.");
    } catch (e) {
      console.warn("Profiler error:", e);
      setProfiling(false);
      alert("Failed to start profiler: " + e.message);
    }
  };

  const handleApprove = async (id) => {
    // Instant optimistic update in the UI (0ms perceived latency)
    setRules(prev => prev.filter(r => r.id !== id));
    try {
      await middlewareApi.approveRule(id);
    } catch (e) {
      console.warn("Approve error:", e);
      fetchRules(true); // Re-sync on failure
    }
  };

  const handleReject = async (id) => {
    // Instant optimistic update in the UI (0ms perceived latency)
    setRules(prev => prev.filter(r => r.id !== id));
    try {
      await middlewareApi.rejectRule(id);
    } catch (e) {
      console.warn("Reject error:", e);
      fetchRules(true); // Re-sync on failure
    }
  };

  const handleApproveAll = async () => {
    const ids = filteredRules.map(r => r.id);
    if (!ids.length) return;
    // Instant optimistic update in the UI (0ms perceived latency)
    setRules(prev => prev.filter(r => !ids.includes(r.id)));
    try {
      await middlewareApi.approveAllRules(ids);
    } catch (e) {
      console.warn("Approve all error:", e);
      fetchRules(true); // Re-sync on failure
    }
  };

  const handleRejectAll = async () => {
    const ids = filteredRules.map(r => r.id);
    if (!ids.length) return;
    // Instant optimistic update in the UI (0ms perceived latency)
    setRules(prev => prev.filter(r => !ids.includes(r.id)));
    try {
      await middlewareApi.rejectAllRules(ids);
    } catch (e) {
      console.warn("Reject all error:", e);
      fetchRules(true); // Re-sync on failure
    }
  };

  const handleSaveEdit = async (ruleId) => {
    try {
      const parsedConfig = JSON.parse(editConfigText);
      await middlewareApi.updateRule(ruleId, parsedConfig);
      setEditingRuleId(null);
      fetchRules(); // Refresh the rules list
    } catch (e) {
      alert("Invalid JSON configuration or failed to save. Error: " + e.message);
    }
  };

  // Derive unique values for dropdowns
  const dqTypes = ['All', ...new Set(rules.map(r => r.dq_type).filter(Boolean))];
  const tableNames = ['All', ...new Set(rules.map(r => r.table_name).filter(Boolean))];

  // Reset page when filters change
  useEffect(() => {
    setCurrentPage(1);
  }, [filterType, filterTable, searchQuery, rulesPerPage]);

  // Filter rules
  const filteredRules = rules.filter(r => {
    const matchType = filterType === 'All' ? true : r.dq_type === filterType;
    const matchTable = filterTable === 'All' ? true : r.table_name === filterTable;
    const matchSearch = searchQuery === '' ? true : 
      (r.table_name?.toLowerCase().includes(searchQuery.toLowerCase()) || 
       r.column_name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
       r.rule_type?.toLowerCase().includes(searchQuery.toLowerCase()));
    return matchType && matchTable && matchSearch;
  });

  // Pagination
  const totalPages = Math.ceil(filteredRules.length / rulesPerPage);
  const currentRules = filteredRules.slice((currentPage - 1) * rulesPerPage, currentPage * rulesPerPage);

  return (
    <div className="space-y-6">
      {/* Overlapping Header & Tabs Card */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_12px_32px_rgba(15,23,42,0.06)] overflow-hidden">
        <div className="px-6 py-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-slate-100">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">
              Rule Studio
            </h1>
            <p className="text-slate-500 text-xs mt-1">
              Synthesize, inspect, edit, and approve AI-generated and custom business data quality rules.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              onClick={() => setShowConfigs(!showConfigs)}
              className="bg-white hover:bg-slate-50 border border-slate-200 px-4 py-2 rounded-xl text-sm font-semibold transition-colors text-slate-700 cursor-pointer"
            >
              {showConfigs ? "Hide Custom Configs" : "Manage Custom Configs"}
            </button>
            <button
              onClick={handleProfile}
              disabled={profiling}
              className="bg-blue-600 hover:bg-blue-500 text-white px-5 py-2 rounded-xl text-sm font-semibold transition-colors disabled:opacity-50 cursor-pointer"
            >
              {profiling ? "Profiling..." : "Run Profiler"}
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

        <div className="flex space-x-6 px-6 bg-[#F9FAFB] border-b border-slate-100">
          <button
            onClick={() => setActiveTab('review')}
            className={`py-3 text-sm font-semibold transition-colors border-b-2 cursor-pointer ${
              activeTab === 'review'
                ? 'text-slate-900 border-emerald-500'
                : 'text-slate-500 border-transparent hover:text-slate-800'
            }`}
          >
            Rules Review
          </button>
          <button
            onClick={() => setActiveTab('active')}
            className={`py-3 text-sm font-semibold transition-colors border-b-2 cursor-pointer ${
              activeTab === 'active'
                ? 'text-slate-900 border-emerald-500'
                : 'text-slate-500 border-transparent hover:text-slate-800'
            }`}
          >
            Active Rules ({activeRules.length})
          </button>
          <button
            onClick={() => setActiveTab('history')}
            className={`py-3 text-sm font-semibold transition-colors border-b-2 cursor-pointer ${
              activeTab === 'history'
                ? 'text-slate-900 border-emerald-500'
                : 'text-slate-500 border-transparent hover:text-slate-800'
            }`}
          >
            Generation History
          </button>
        </div>
      </div>

      {activeTab === 'review' ? (
        <>
          {showConfigs && (
            <div className="bg-white rounded-2xl border border-[#EAECF0] p-6 shadow-[0_4px_16px_rgba(15,23,42,0.04)] grid grid-cols-1 lg:grid-cols-2 gap-8">
              <div>
                <h2 className="text-base font-semibold mb-1 text-slate-900">Add New Configuration</h2>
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
                  {savingConfig ? "Saving..." : "Save Custom Config"}
                </button>
              </div>

              <div>
                <h2 className="text-base font-semibold mb-4 text-slate-900">Active Configurations</h2>
                {configs.length === 0 ? (
                  <div className="text-slate-500 text-sm italic p-4 bg-[#F9FAFB] rounded-xl border border-slate-200">No custom configurations active.</div>
                ) : (
                  <div className="space-y-3 max-h-64 overflow-y-auto pr-2">
                    {configs.map(conf => (
                      <div key={conf.id} className="bg-[#F9FAFB] border border-slate-200 rounded-xl p-4 flex justify-between items-center">
                        <div className="flex-1 pr-4">
                          <p className="text-slate-800 text-sm font-mono truncate max-w-sm">{conf.config_text.substring(0, 150)}{conf.config_text.length > 150 ? '...' : ''}</p>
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
                )}
              </div>
            </div>
          )}

          <div className="bg-white rounded-2xl border border-[#EAECF0] overflow-hidden shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
            {/* Toolbar for bulk actions and filtering */}
            <div className="p-4 border-b border-slate-100 bg-[#F9FAFB] flex flex-col md:flex-row justify-between items-center gap-4">
              <div className="flex flex-wrap items-center gap-3 w-full md:w-auto flex-1">
                <input
                  type="text"
                  placeholder="Search rules..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-emerald-500 text-slate-900 w-full max-w-xs"
                />
                <div className="flex items-center gap-2">
                  <label className="text-xs text-slate-500 font-semibold uppercase">Table:</label>
                  <select
                    value={filterTable}
                    onChange={(e) => setFilterTable(e.target.value)}
                    className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-emerald-500 text-slate-800 max-w-[150px]"
                  >
                    {tableNames.map(type => (
                      <option key={type} value={type}>{type}</option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-xs text-slate-500 font-semibold uppercase">Type:</label>
                  <select
                    value={filterType}
                    onChange={(e) => setFilterType(e.target.value)}
                    className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-emerald-500 text-slate-800 max-w-[150px]"
                  >
                    {dqTypes.map(type => (
                      <option key={type} value={type}>{type || 'Unknown'}</option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2 ml-auto">
                  <label className="text-xs text-slate-500 font-semibold uppercase">Rows:</label>
                  <select
                    value={rulesPerPage}
                    onChange={(e) => setRulesPerPage(Number(e.target.value))}
                    className="bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:border-emerald-500 text-slate-800"
                  >
                    <option value={10}>10</option>
                    <option value={15}>15</option>
                    <option value={20}>20</option>
                    <option value={50}>50</option>
                    <option value={100}>100</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center gap-2 flex-wrap">
                {selectedRuleIds.length > 0 && (
                  <>
                    <button
                      onClick={async () => {
                        const ids = [...selectedRuleIds];
                        setRules(prev => prev.filter(r => !ids.includes(r.id)));
                        setSelectedRuleIds([]);
                        await middlewareApi.approveAllRules(ids);
                        fetchRules(true);
                        fetchHistory();
                      }}
                      className="bg-emerald-600 hover:bg-emerald-500 text-white px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer"
                    >
                      Approve Selected ({selectedRuleIds.length})
                    </button>
                    <button
                      onClick={async () => {
                        const ids = [...selectedRuleIds];
                        setRules(prev => prev.filter(r => !ids.includes(r.id)));
                        setSelectedRuleIds([]);
                        await middlewareApi.rejectAllRules(ids);
                        fetchRules(true);
                        fetchHistory();
                      }}
                      className="bg-rose-600 hover:bg-rose-500 text-white px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer"
                    >
                      Reject Selected ({selectedRuleIds.length})
                    </button>
                  </>
                )}
                <button
                  onClick={handleApproveAll}
                  disabled={filteredRules.length === 0}
                  className="bg-emerald-600 hover:bg-emerald-500 text-white px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap cursor-pointer"
                >
                  Approve All ({filteredRules.length})
                </button>
                <button
                  onClick={handleRejectAll}
                  disabled={filteredRules.length === 0}
                  className="bg-rose-600 hover:bg-rose-500 text-white px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap cursor-pointer"
                >
                  Reject All ({filteredRules.length})
                </button>
              </div>
            </div>

            {loading ? (
              <div className="p-8 text-center text-slate-500 text-sm">Loading rules...</div>
            ) : filteredRules.length === 0 ? (
              <div className="p-10 text-center text-slate-500 text-sm">No proposed rules found.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-[#F9FAFB] border-b border-slate-200">
                      <th className="p-4 w-10">
                        <input
                          type="checkbox"
                          checked={currentRules.length > 0 && currentRules.every(r => selectedRuleIds.includes(r.id))}
                          onChange={(e) => {
                            const pageIds = currentRules.map(r => r.id);
                            if (e.target.checked) {
                              setSelectedRuleIds(prev => Array.from(new Set([...prev, ...pageIds])));
                            } else {
                              setSelectedRuleIds(prev => prev.filter(id => !pageIds.includes(id)));
                            }
                          }}
                          className="rounded border-slate-300 accent-emerald-600 cursor-pointer"
                        />
                      </th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Table</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Column</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">DQ Type</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Rule</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Config</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Source</th>
                      <th className="p-4 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {currentRules.map(rule => (
                      <tr key={rule.id} className={`hover:bg-slate-50/80 transition-colors ${selectedRuleIds.includes(rule.id) ? 'bg-emerald-50/60' : ''}`}>
                        <td className="p-4">
                          <input
                            type="checkbox"
                            checked={selectedRuleIds.includes(rule.id)}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedRuleIds(prev => [...prev, rule.id]);
                              } else {
                                setSelectedRuleIds(prev => prev.filter(id => id !== rule.id));
                              }
                            }}
                            className="rounded border-slate-300 accent-emerald-600 cursor-pointer"
                          />
                        </td>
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
                        <td className="p-4">
                          {editingRuleId === rule.id ? (
                            <textarea
                              className="w-full bg-[#F9FAFB] border border-slate-300 rounded-lg p-2 text-xs font-mono text-slate-900 resize-y min-h-[60px]"
                              value={editConfigText}
                              onChange={(e) => setEditConfigText(e.target.value)}
                            />
                          ) : (
                            <span className="text-xs font-mono text-slate-600 max-w-xs block truncate" title={JSON.stringify(rule.rule_config)}>
                              {JSON.stringify(rule.rule_config)}
                            </span>
                          )}
                        </td>
                        <td className="p-4">
                          <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                            rule.generated_by === 'agent 1' ? 'bg-purple-50 text-purple-700 border-purple-200' :
                            rule.generated_by === 'agent 2 rule based' ? 'bg-amber-50 text-amber-700 border-amber-200' :
                            rule.generated_by === 'agent 2 llm' ? 'bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200' :
                            'bg-slate-100 text-slate-600 border-slate-200'
                          }`}>
                            {rule.generated_by || 'Unknown'}
                          </span>
                        </td>
                        <td className="p-4 flex gap-2 flex-wrap">
                          {editingRuleId === rule.id ? (
                            <>
                              <button
                                onClick={() => handleSaveEdit(rule.id)}
                                className="bg-blue-600 hover:bg-blue-500 text-white px-3 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                              >
                                Save
                              </button>
                              <button
                                onClick={() => setEditingRuleId(null)}
                                className="bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 px-3 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <>
                              <button
                                onClick={() => {
                                  setEditingRuleId(rule.id);
                                  setEditConfigText(JSON.stringify(rule.rule_config, null, 2));
                                }}
                                className="bg-white border border-slate-200 hover:bg-slate-50 px-3 py-1 rounded-lg text-xs font-semibold transition-colors text-slate-700 cursor-pointer"
                              >
                                Edit
                              </button>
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
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Pagination Controls */}
            {filteredRules.length > 0 && !loading && (
              <div className="p-4 border-t border-slate-100 bg-[#F9FAFB] flex justify-between items-center">
                <span className="text-xs text-slate-500">
                  Showing {Math.min((currentPage - 1) * rulesPerPage + 1, filteredRules.length)} to {Math.min(currentPage * rulesPerPage, filteredRules.length)} of {filteredRules.length} rules
                </span>
                <div className="flex gap-2">
                  <button
                    onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                    disabled={currentPage === 1}
                    className="bg-white hover:bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 text-slate-700 cursor-pointer"
                  >
                    Previous
                  </button>
                  <div className="flex items-center px-3 text-xs font-semibold text-slate-600">
                    Page {currentPage} of {totalPages || 1}
                  </div>
                  <button
                    onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                    disabled={currentPage === totalPages || totalPages === 0}
                    className="bg-white hover:bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50 text-slate-700 cursor-pointer"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      ) : activeTab === 'active' ? (
        <div className="bg-white rounded-2xl border border-[#EAECF0] overflow-hidden shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
          {activeRules.length === 0 ? (
            <div className="p-12 text-center text-slate-500 text-sm">
              <p>No active rules yet. Approve proposed rules to activate them.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F9FAFB] text-slate-500 text-[11px] uppercase tracking-wider">
                    <th className="p-4 font-semibold border-b border-slate-200">Source / Table</th>
                    <th className="p-4 font-semibold border-b border-slate-200">Column</th>
                    <th className="p-4 font-semibold border-b border-slate-200">DQ Type</th>
                    <th className="p-4 font-semibold border-b border-slate-200">Rule</th>
                    <th className="p-4 font-semibold border-b border-slate-200">Severity</th>
                    <th className="p-4 font-semibold border-b border-slate-200">Config</th>
                    <th className="p-4 font-semibold border-b border-slate-200">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {activeRules.map(rule => (
                    <tr key={rule.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="p-4">
                        <div className="font-medium text-slate-900">{rule.table_name}</div>
                        <div className="text-[11px] font-mono text-blue-700">{rule.connection_name || 'Saved Source'}</div>
                      </td>
                      <td className="p-4 text-slate-700">{rule.column_name}</td>
                      <td className="p-4">
                        <span className="px-2.5 py-0.5 bg-blue-50 text-blue-700 border border-blue-200 rounded-full text-xs font-semibold">
                          {rule.dq_type || 'Validity'}
                        </span>
                      </td>
                      <td className="p-4">
                        <span className="px-2.5 py-0.5 bg-emerald-50 text-emerald-700 border border-emerald-200 rounded-full text-xs font-mono">
                          {rule.rule_type}
                        </span>
                      </td>
                      <td className="p-4">
                        {editingActiveId === rule.id ? (
                          <select
                            value={editActiveSeverity}
                            onChange={(e) => setEditActiveSeverity(e.target.value)}
                            className="bg-[#F9FAFB] border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-900"
                          >
                            <option value="CRITICAL">CRITICAL</option>
                            <option value="HIGH">HIGH</option>
                            <option value="MEDIUM">MEDIUM</option>
                            <option value="LOW">LOW</option>
                          </select>
                        ) : (
                          <span className={`px-2 py-0.5 rounded-full text-xs font-semibold border ${
                            rule.severity === 'CRITICAL' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                            rule.severity === 'HIGH' ? 'bg-amber-50 text-amber-700 border-amber-200' :
                            'bg-slate-100 text-slate-600 border-slate-200'
                          }`}>
                            {rule.severity || 'MEDIUM'}
                          </span>
                        )}
                      </td>
                      <td className="p-4">
                        {editingActiveId === rule.id ? (
                          <textarea
                            className="w-full bg-[#F9FAFB] border border-slate-300 rounded-lg p-2 text-xs font-mono text-slate-900 min-h-[60px]"
                            value={editActiveConfigText}
                            onChange={(e) => setEditActiveConfigText(e.target.value)}
                          />
                        ) : (
                          <span className="text-xs font-mono text-slate-600 max-w-xs block truncate" title={JSON.stringify(rule.rule_config)}>
                            {JSON.stringify(rule.rule_config)}
                          </span>
                        )}
                      </td>
                      <td className="p-4 flex gap-2">
                        {editingActiveId === rule.id ? (
                          <>
                            <button
                              onClick={async () => {
                                try {
                                  const parsed = JSON.parse(editActiveConfigText);
                                  await middlewareApi.updateActiveRule(rule.id, parsed, editActiveSeverity);
                                  setEditingActiveId(null);
                                  fetchActiveRules();
                                } catch (e) {
                                  alert('Invalid JSON or update failed: ' + e.message);
                                }
                              }}
                              className="bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer"
                            >
                              Save
                            </button>
                            <button
                              onClick={() => setEditingActiveId(null)}
                              className="bg-white border border-slate-200 hover:bg-slate-50 px-3 py-1 rounded-lg text-xs font-semibold text-slate-700 cursor-pointer"
                            >
                              Cancel
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              onClick={() => {
                                setEditingActiveId(rule.id);
                                setEditActiveConfigText(JSON.stringify(rule.rule_config, null, 2));
                                setEditActiveSeverity(rule.severity || 'MEDIUM');
                              }}
                              className="bg-white border border-slate-200 hover:bg-slate-50 px-3 py-1 rounded-lg text-xs font-semibold text-slate-700 cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              onClick={async () => {
                                if (!confirm('Delete this active rule?')) return;
                                await middlewareApi.deleteActiveRule(rule.id);
                                setActiveRules(prev => prev.filter(r => r.id !== rule.id));
                              }}
                              className="bg-rose-50 hover:bg-rose-600 text-rose-600 hover:text-white border border-rose-200 px-3 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer"
                            >
                              Delete
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          {history.length > 0 && (() => {
            const totals = history.reduce((acc, r) => ({
              gen: acc.gen + Number(r.total_generated || 0),
              app: acc.app + Number(r.approved_count || 0),
              rej: acc.rej + Number(r.rejected_count || 0),
            }), { gen: 0, app: 0, rej: 0 });
            const appPct = totals.gen > 0 ? ((totals.app / totals.gen) * 100).toFixed(1) : '0.0';
            const rejPct = totals.gen > 0 ? ((totals.rej / totals.gen) * 100).toFixed(1) : '0.0';
            return (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">Generation Batches</div>
                  <div className="text-2xl font-bold tabular-nums text-blue-600">{history.length} <span className="text-xs font-normal text-slate-400">({totals.gen} rules)</span></div>
                </div>
                <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">Overall Approval Rate</div>
                  <div className="text-2xl font-bold tabular-nums text-emerald-600">{appPct}% <span className="text-xs font-normal text-slate-400">({totals.app} approved)</span></div>
                </div>
                <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">Overall Rejection Rate</div>
                  <div className="text-2xl font-bold tabular-nums text-rose-600">{rejPct}% <span className="text-xs font-normal text-slate-400">({totals.rej} rejected)</span></div>
                </div>
              </div>
            );
          })()}

          <div className="bg-white rounded-2xl border border-[#EAECF0] overflow-hidden shadow-[0_4px_16px_rgba(15,23,42,0.04)]">
            {history.length === 0 ? (
              <div className="p-12 text-center text-slate-500 text-sm">
                <p>No generation history available yet.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-[#F9FAFB] text-slate-500 text-[11px] uppercase tracking-wider">
                      <th className="p-4 font-semibold border-b border-slate-200">Generation Time</th>
                      <th className="p-4 font-semibold border-b border-slate-200">Engine / Tables</th>
                      <th className="p-4 font-semibold border-b border-slate-200 text-right">Generated</th>
                      <th className="p-4 font-semibold border-b border-slate-200">Approval Rate</th>
                      <th className="p-4 font-semibold border-b border-slate-200">Rejection Rate</th>
                      <th className="p-4 font-semibold border-b border-slate-200 text-right">Pending</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-sm">
                    {history.map((run, i) => {
                      const total = Number(run.total_generated || 0);
                      const appRate = run.approval_rate ?? (total > 0 ? Math.round((Number(run.approved_count || 0) / total) * 1000) / 10 : 0);
                      const rejRate = run.rejection_rate ?? (total > 0 ? Math.round((Number(run.rejected_count || 0) / total) * 1000) / 10 : 0);
                      return (
                        <tr key={i} className="hover:bg-slate-50/80 transition-colors">
                          <td className="p-4 font-medium text-slate-900">{new Date(run.generation_time).toLocaleString()}</td>
                          <td className="p-4">
                            <div className="flex flex-col gap-1">
                              <span className="px-2 py-0.5 w-fit rounded-full text-[11px] font-mono bg-blue-50 text-blue-700 border border-blue-200">
                                {run.generated_by || 'bedrock-hybrid'}
                              </span>
                              {run.tables && <span className="text-xs text-slate-500 truncate max-w-[220px]">{run.tables}</span>}
                            </div>
                          </td>
                          <td className="p-4 text-right font-semibold tabular-nums text-blue-600">{total}</td>
                          <td className="p-4">
                            <div className="flex items-center gap-2">
                              <div className="w-20 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                                <div className="h-full bg-emerald-500" style={{ width: `${Math.min(100, appRate)}%` }} />
                              </div>
                              <span className="text-xs font-mono text-emerald-700 tabular-nums">{appRate}% ({run.approved_count})</span>
                            </div>
                          </td>
                          <td className="p-4">
                            <div className="flex items-center gap-2">
                              <div className="w-20 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                                <div className="h-full bg-rose-500" style={{ width: `${Math.min(100, rejRate)}%` }} />
                              </div>
                              <span className="text-xs font-mono text-rose-700 tabular-nums">{rejRate}% ({run.rejected_count})</span>
                            </div>
                          </td>
                          <td className="p-4 text-right font-semibold tabular-nums text-amber-600">{run.pending_count}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
