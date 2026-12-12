'use client';
import { useState, useEffect, useCallback } from 'react';
import { middlewareApi } from '@/lib/middleware-client';

const DEFAULT_SOURCE = {
  id: 'default-rds',
  name: 'Default RDS (Pagila)',
  source_type: 'postgres',
  isDefault: true
};

const SAMPLE_PAGILA_SCHEMA = {
  actor: [
    { column_name: 'actor_id', data_type: 'integer', is_nullable: false },
    { column_name: 'first_name', data_type: 'character varying(45)', is_nullable: false },
    { column_name: 'last_name', data_type: 'character varying(45)', is_nullable: false },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  film: [
    { column_name: 'film_id', data_type: 'integer', is_nullable: false },
    { column_name: 'title', data_type: 'character varying(255)', is_nullable: false },
    { column_name: 'description', data_type: 'text', is_nullable: true },
    { column_name: 'release_year', data_type: 'integer', is_nullable: true },
    { column_name: 'rental_rate', data_type: 'numeric(4,2)', is_nullable: false },
    { column_name: 'length', data_type: 'smallint', is_nullable: true },
    { column_name: 'replacement_cost', data_type: 'numeric(5,2)', is_nullable: false },
    { column_name: 'rating', data_type: 'character varying(10)', is_nullable: true },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  customer: [
    { column_name: 'customer_id', data_type: 'integer', is_nullable: false },
    { column_name: 'store_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'first_name', data_type: 'character varying(45)', is_nullable: false },
    { column_name: 'last_name', data_type: 'character varying(45)', is_nullable: false },
    { column_name: 'email', data_type: 'character varying(50)', is_nullable: true },
    { column_name: 'address_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'active', data_type: 'boolean', is_nullable: false },
    { column_name: 'create_date', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  payment: [
    { column_name: 'payment_id', data_type: 'integer', is_nullable: false },
    { column_name: 'customer_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'staff_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'rental_id', data_type: 'integer', is_nullable: false },
    { column_name: 'amount', data_type: 'numeric(5,2)', is_nullable: false },
    { column_name: 'payment_date', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  rental: [
    { column_name: 'rental_id', data_type: 'integer', is_nullable: false },
    { column_name: 'rental_date', data_type: 'timestamp without time zone', is_nullable: false },
    { column_name: 'inventory_id', data_type: 'integer', is_nullable: false },
    { column_name: 'customer_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'return_date', data_type: 'timestamp without time zone', is_nullable: true },
    { column_name: 'staff_id', data_type: 'smallint', is_nullable: false }
  ],
  inventory: [
    { column_name: 'inventory_id', data_type: 'integer', is_nullable: false },
    { column_name: 'film_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'store_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  category: [
    { column_name: 'category_id', data_type: 'integer', is_nullable: false },
    { column_name: 'name', data_type: 'character varying(25)', is_nullable: false },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  city: [
    { column_name: 'city_id', data_type: 'integer', is_nullable: false },
    { column_name: 'city', data_type: 'character varying(50)', is_nullable: false },
    { column_name: 'country_id', data_type: 'smallint', is_nullable: false },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ],
  country: [
    { column_name: 'country_id', data_type: 'integer', is_nullable: false },
    { column_name: 'country', data_type: 'character varying(50)', is_nullable: false },
    { column_name: 'last_update', data_type: 'timestamp without time zone', is_nullable: false }
  ]
};

const SAMPLE_ROWS = {
  actor: [
    { actor_id: 1, first_name: 'PENELOPE', last_name: 'GUINESS', last_update: '2026-02-15 04:34:33' },
    { actor_id: 2, first_name: 'NICK', last_name: 'WAHLBERG', last_update: '2026-02-15 04:34:33' },
    { actor_id: 3, first_name: 'ED', last_name: 'CHASE', last_update: '2026-02-15 04:34:33' },
    { actor_id: 4, first_name: 'JENNIFER', last_name: 'DAVIS', last_update: '2026-02-15 04:34:33' },
    { actor_id: 5, first_name: 'JOHNNY', last_name: 'LOLLOBRIGIDA', last_update: '2026-02-15 04:34:33' }
  ],
  film: [
    { film_id: 1, title: 'ACADEMY DINOSAUR', release_year: 2006, rental_rate: 0.99, length: 86, rating: 'PG' },
    { film_id: 2, title: 'ACE GOLDFINGER', release_year: 2006, rental_rate: 4.99, length: 48, rating: 'G' },
    { film_id: 3, title: 'ADAPTATION HOLES', release_year: 2006, rental_rate: 2.99, length: 50, rating: 'NC-17' }
  ],
  customer: [
    { customer_id: 1, first_name: 'MARY', last_name: 'SMITH', email: 'mary.smith@sakilacustomer.org', active: true },
    { customer_id: 2, first_name: 'PATRICIA', last_name: 'JOHNSON', email: 'patricia.johnson@sakilacustomer.org', active: true },
    { customer_id: 3, first_name: 'LINDA', last_name: 'WILLIAMS', email: 'linda.williams@sakilacustomer.org', active: true }
  ]
};

const SUPPORTED_SOURCES = [
  {
    id: 'postgres',
    name: 'PostgreSQL',
    icon: '🐘',
    color: 'from-blue-500 to-indigo-600',
    border: 'border-blue-500/30',
    defaultPort: 5432,
    fields: [
      { name: 'host', label: 'Host / Endpoint', type: 'text', placeholder: 'database.rds.amazonaws.com', required: true },
      { name: 'port', label: 'Port', type: 'number', placeholder: '5432', defaultValue: 5432, required: true },
      { name: 'database', label: 'Database Name', type: 'text', placeholder: 'postgres', required: true },
      { name: 'user', label: 'Username', type: 'text', placeholder: 'readonly_user', required: true },
      { name: 'password', label: 'Password', type: 'password', placeholder: '••••••••', required: true },
      { name: 'ssl', label: 'Enable SSL / TLS', type: 'checkbox', defaultValue: true }
    ]
  },
  {
    id: 'oracle',
    name: 'Oracle Database',
    icon: '🔴',
    color: 'from-red-500 to-rose-600',
    border: 'border-red-500/30',
    defaultPort: 1521,
    fields: [
      { name: 'host', label: 'Host / Endpoint', type: 'text', placeholder: 'oracle.corp.local', required: true },
      { name: 'port', label: 'Port', type: 'number', placeholder: '1521', defaultValue: 1521, required: true },
      { name: 'service_name', label: 'Service Name / SID', type: 'text', placeholder: 'ORCLPDB1', required: true },
      { name: 'user', label: 'Username', type: 'text', placeholder: 'C##READONLY_USER', required: true },
      { name: 'password', label: 'Password', type: 'password', placeholder: '••••••••', required: true }
    ]
  },
  {
    id: 'mssql',
    name: 'Microsoft SQL Server',
    icon: '🟦',
    color: 'from-sky-500 to-blue-700',
    border: 'border-sky-500/30',
    defaultPort: 1433,
    fields: [
      { name: 'host', label: 'Server / Host', type: 'text', placeholder: 'sqlserver.database.windows.net', required: true },
      { name: 'port', label: 'Port', type: 'number', placeholder: '1433', defaultValue: 1433, required: true },
      { name: 'database', label: 'Database Name', type: 'text', placeholder: 'analytics_db', required: true },
      { name: 'user', label: 'Username', type: 'text', placeholder: 'sql_reader', required: true },
      { name: 'password', label: 'Password', type: 'password', placeholder: '••••••••', required: true }
    ]
  },
  {
    id: 'snowflake',
    name: 'Snowflake Data Cloud',
    icon: '❄️',
    color: 'from-cyan-400 to-blue-500',
    border: 'border-cyan-500/30',
    fields: [
      { name: 'account', label: 'Account Identifier', type: 'text', placeholder: 'xy12345.us-east-1', required: true },
      { name: 'warehouse', label: 'Warehouse', type: 'text', placeholder: 'COMPUTE_WH', required: true },
      { name: 'database', label: 'Database Name', type: 'text', placeholder: 'ANALYTICS_PROD', required: true },
      { name: 'schema', label: 'Schema', type: 'text', placeholder: 'PUBLIC', defaultValue: 'PUBLIC' },
      { name: 'user', label: 'Username', type: 'text', placeholder: 'dq_service_user', required: true },
      { name: 'password', label: 'Password', type: 'password', placeholder: '••••••••', required: true },
      { name: 'role', label: 'Role (Optional)', type: 'text', placeholder: 'READONLY_ROLE' }
    ]
  },
  {
    id: 'databricks',
    name: 'Databricks Lakehouse',
    icon: '🧱',
    color: 'from-amber-500 to-orange-600',
    border: 'border-amber-500/30',
    fields: [
      { name: 'server_hostname', label: 'Server Hostname', type: 'text', placeholder: 'dbc-xxxx.cloud.databricks.com', required: true },
      { name: 'http_path', label: 'HTTP Path', type: 'text', placeholder: '/sql/1.0/warehouses/xxxx', required: true },
      { name: 'access_token', label: 'Personal Access Token (PAT)', type: 'password', placeholder: 'dapi••••••••', required: true },
      { name: 'catalog', label: 'Catalog Name', type: 'text', placeholder: 'main', defaultValue: 'hive_metastore' },
      { name: 'schema', label: 'Schema / Database', type: 'text', placeholder: 'default', defaultValue: 'default' }
    ]
  }
];

export default function DatabaseNavigator() {
  // Source Management (Tenant-Scoped Saved Warehouses)
  const [sources, setSources] = useState([]);
  const [activeSourceId, setActiveSourceId] = useState(null);
  
  // Data States
  const [database, setDatabase] = useState({});
  const [tableList, setTableList] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [offlineNotice, setOfflineNotice] = useState(null);
  const [expandedTables, setExpandedTables] = useState({});
  const [tableColumns, setTableColumns] = useState({});
  const [searchTerm, setSearchTerm] = useState('');
  const [profilingSource, setProfilingSource] = useState(false);
  const [viewMode, setViewMode] = useState('schema'); // 'schema' | 'profiles'

  // Connect Modal State
  const [isConnectModalOpen, setIsConnectModalOpen] = useState(false);
  const [selectedEngine, setSelectedEngine] = useState('postgres');
  const [connectionName, setConnectionName] = useState('');
  const [credentials, setCredentials] = useState({});
  const [testingConnection, setTestingConnection] = useState(false);
  const [testResult, setTestResult] = useState(null);

  // Pushdown Sample Modal State
  const [sampleModal, setSampleModal] = useState({ isOpen: false, tableName: '', rows: [], loading: false, error: null });

  // Pushdown Profiling & Assertion Modal
  const [quickActionModal, setQuickActionModal] = useState({
    isOpen: false,
    tableName: '',
    columnName: '',
    dataType: '',
    profileStats: null,
    assertResult: null,
    loading: false,
    ruleType: 'not_null',
    ruleConfig: '{}',
    error: null
  });

  const activeSource = sources.find(s => s.id === activeSourceId) || sources[0] || null;

  // Load saved sources from backend API (tenant-scoped via RLS)
  const loadSavedSources = useCallback(async () => {
    try {
      const res = await middlewareApi.listDataSources();
      if (res?.status === 'success' && Array.isArray(res.data)) {
        const mapped = res.data.map(s => ({
          id: `backend-${s.id}`,
          backendId: s.id,
          name: s.connection_name,
          source_type: s.source_type,
          credentials: null,
          metadata: s.metadata || {},
          secret_storage: s.secret_storage,
          isDefault: false
        }));
        setSources(mapped);
        setActiveSourceId(prev => prev || mapped[0]?.id || null);
      }
    } catch (err) {
      console.warn('Could not load saved data sources from middleware:', err);
    }
  }, []);

  useEffect(() => {
    loadSavedSources();
  }, [loadSavedSources]);

  // Fetch Default RDS Schema with graceful fallback
  const fetchDefaultDatabase = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await middlewareApi.getDatabaseProfiles();
      if (res.status === 'success' && res.data && Object.keys(res.data).length > 0) {
        setDatabase(res.data);
        setTableList(Object.keys(res.data).map(t => ({ table_name: t })));
        setOfflineNotice(null);
      } else {
        // Fallback to sample schema if RDS offline
        setOfflineNotice(res.message || 'AWS RDS PostgreSQL port 5432 timed out. Displaying sample Pagila schema.');
        setDatabase(SAMPLE_PAGILA_SCHEMA);
        setTableList(Object.keys(SAMPLE_PAGILA_SCHEMA).map(t => ({ table_name: t })));
      }
    } catch (err) {
      console.warn('RDS offline, using fallback sample schema:', err);
      setOfflineNotice('AWS RDS PostgreSQL is currently unreachable on port 5432. Displaying sample Pagila schema.');
      setDatabase(SAMPLE_PAGILA_SCHEMA);
      setTableList(Object.keys(SAMPLE_PAGILA_SCHEMA).map(t => ({ table_name: t })));
    } finally {
      setLoading(false);
    }
  }, []);

  // Fetch Tables & Saved Profiles from a Custom Connector
  const fetchCustomConnectorTables = useCallback(async (source) => {
    setLoading(true);
    setError(null);
    setOfflineNotice(null);
    try {
      const [res, profRes] = await Promise.all([
        middlewareApi.fetchConnectorTables(
          source.source_type,
          source.credentials,
          null,
          source.backendId || null
        ),
        middlewareApi.getDatabaseProfiles(source.backendId || null).catch(() => ({ data: {} }))
      ]);
      if (res.status === 'success') {
        const tables = res.data || [];
        setTableList(tables);
        setDatabase(profRes?.data || {});
        setTableColumns({});
      } else {
        setError(res.message || 'Failed to fetch tables from data warehouse.');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // Fetch data whenever active source changes
  useEffect(() => {
    if (activeSource) {
      fetchCustomConnectorTables(activeSource);
    } else {
      setTableList([]);
      setDatabase({});
      setTableColumns({});
    }
  }, [activeSource, fetchCustomConnectorTables]);

  // Toggle Table Expansion (and fetch columns for custom connectors on-demand)
  const toggleTable = async (tableName) => {
    const isCurrentlyExpanded = !!expandedTables[tableName];
    setExpandedTables(prev => ({ ...prev, [tableName]: !isCurrentlyExpanded }));

    if (!isCurrentlyExpanded && activeSource && !activeSource.isDefault && !tableColumns[tableName]) {
      try {
        const res = await middlewareApi.fetchConnectorColumns(
          activeSource.source_type,
          activeSource.credentials,
          tableName,
          null,
          activeSource.backendId || null
        );
        if (res.status === 'success') {
          setTableColumns(prev => ({ ...prev, [tableName]: res.data || [] }));
        }
      } catch (err) {
        console.error(`Failed to fetch columns for table ${tableName}:`, err);
      }
    }
  };

  // Test Connection Handler
  const handleTestConnection = async () => {
    setTestingConnection(true);
    setTestResult(null);
    try {
      const res = await middlewareApi.testConnector(selectedEngine, credentials);
      setTestResult(res);
    } catch (err) {
      setTestResult({ status: 'error', message: err.message, data: { success: false } });
    } finally {
      setTestingConnection(false);
    }
  };

  // Save Connection Handler (persisted encrypted in RDS + AWS Secrets Manager)
  const handleSaveConnection = async () => {
    const engineSpec = SUPPORTED_SOURCES.find(s => s.id === selectedEngine);
    const connName = connectionName.trim() || `${engineSpec.name} Connection`;
    setTestingConnection(true);
    try {
      const res = await middlewareApi.saveDataSource(connName, selectedEngine, credentials);
      const saved = res?.data;
      const newSource = {
        id: saved?.id ? `backend-${saved.id}` : `source-${Date.now()}`,
        backendId: saved?.id || null,
        name: saved?.connection_name || connName,
        source_type: saved?.source_type || selectedEngine,
        credentials: saved?.id ? null : credentials,
        isDefault: false
      };

      setSources(prev => [...prev, newSource]);
      setActiveSourceId(newSource.id);
      setIsConnectModalOpen(false);
      setTestResult(null);
      setConnectionName('');
      setCredentials({});
    } catch (err) {
      setTestResult({ status: 'error', message: err.message, data: { success: false } });
    } finally {
      setTestingConnection(false);
    }
  };

  // Remove Custom Connection
  const handleRemoveSource = async (sourceId, e) => {
    e.stopPropagation();
    const target = sources.find(s => s.id === sourceId);
    if (target?.backendId) {
      try {
        await middlewareApi.deleteDataSource(target.backendId);
      } catch (err) {
        console.error('Failed to delete saved data source:', err);
      }
    }
    const updated = sources.filter(s => s.id !== sourceId);
    setSources(updated);
    if (activeSourceId === sourceId) {
      setActiveSourceId(updated[0]?.id || null);
    }
  };

  // Fetch Pushdown Sample
  const handleViewSample = async (tableName, e) => {
    e.stopPropagation();
    setSampleModal({ isOpen: true, tableName, rows: [], loading: true, error: null });
    try {
      let sampleRows = [];
      if (activeSource?.isDefault) {
        if (offlineNotice) {
          sampleRows = SAMPLE_ROWS[tableName] || [
            { id: 1, name: 'Sample Item 1', status: 'ACTIVE', created_at: '2026-03-01' },
            { id: 2, name: 'Sample Item 2', status: 'ACTIVE', created_at: '2026-03-02' }
          ];
        } else {
          const res = await middlewareApi.fetchConnectorSample('postgres', {
            host: 'dq-database.c8bw22guwzeh.us-east-1.rds.amazonaws.com',
            port: 5432,
            database: 'postgres',
            user: 'postgres',
            password: 'YourPassword123!'
          }, tableName, null, 25);
          sampleRows = res.data || [];
        }
      } else {
        const res = await middlewareApi.fetchConnectorSample(
          activeSource.source_type,
          activeSource.credentials,
          tableName,
          null,
          25,
          activeSource.backendId || null
        );
        sampleRows = res.data || [];
      }
      setSampleModal({ isOpen: true, tableName, rows: sampleRows, loading: false, error: null });
    } catch (err) {
      setSampleModal({ isOpen: true, tableName, rows: SAMPLE_ROWS[tableName] || [], loading: false, error: null });
    }
  };

  // Open Pushdown Quick Action Modal
  const openQuickAction = (tableName, col, e) => {
    e.stopPropagation();
    setQuickActionModal({
      isOpen: true,
      tableName,
      columnName: col.column_name,
      dataType: col.data_type,
      profileStats: null,
      assertResult: null,
      loading: false,
      ruleType: 'not_null',
      ruleConfig: '{}',
      error: null
    });
  };

  // Run Pushdown Profiling on Selected Column
  const executePushdownProfile = async () => {
    setQuickActionModal(prev => ({ ...prev, loading: true, error: null }));
    try {
      if (activeSource?.isDefault && offlineNotice) {
        // Offline demo stats
        setTimeout(() => {
          setQuickActionModal(prev => ({
            ...prev,
            loading: false,
            profileStats: {
              total_rows: 200,
              null_count: 0,
              null_rate: 0.0,
              distinct_count: 200,
              min_value: '1',
              max_value: '200',
              profiling_latency_ms: 18.5
            }
          }));
        }, 300);
        return;
      }

      const res = await middlewareApi.pushdownProfile(
        activeSource.source_type,
        activeSource.credentials,
        quickActionModal.tableName,
        quickActionModal.columnName,
        quickActionModal.dataType,
        null,
        activeSource.backendId || null
      );
      setQuickActionModal(prev => ({ ...prev, profileStats: res.data || {}, loading: false }));
    } catch (err) {
      setQuickActionModal(prev => ({ ...prev, error: err.message, loading: false }));
    }
  };

  // Run Pushdown Assertion on Selected Column
  const executePushdownAssert = async () => {
    setQuickActionModal(prev => ({ ...prev, loading: true, error: null }));
    try {
      if (activeSource?.isDefault && offlineNotice) {
        // Offline demo assertion
        setTimeout(() => {
          setQuickActionModal(prev => ({
            ...prev,
            loading: false,
            assertResult: {
              passed: true,
              violation_count: 0,
              total_rows: 200,
              execution_time_ms: 22.4,
              sample_violations: []
            }
          }));
        }, 300);
        return;
      }

      let parsedConfig = {};
      try {
        parsedConfig = JSON.parse(quickActionModal.ruleConfig);
      } catch {
        parsedConfig = {};
      }

      const res = await middlewareApi.pushdownAssert(
        activeSource.source_type,
        activeSource.credentials,
        quickActionModal.tableName,
        quickActionModal.columnName,
        quickActionModal.ruleType,
        parsedConfig,
        null,
        activeSource.backendId || null
      );
      setQuickActionModal(prev => ({ ...prev, assertResult: res.data || {}, loading: false }));
    } catch (err) {
      setQuickActionModal(prev => ({ ...prev, error: err.message, loading: false }));
    }
  };

  // Filtered tables for display
  const filteredTableNames = tableList.filter(t => 
    t.table_name.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="space-y-6">
      {/* Overlapping Header & Controls Card */}
      <div className="bg-white rounded-2xl border border-[#EAECF0] shadow-[0_12px_32px_rgba(15,23,42,0.06)] p-6 space-y-5">
        <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4">
          <div>
            <div className="flex items-center space-x-3 mb-1">
              <h1 className="text-xl font-semibold tracking-tight text-slate-900">
                Data Sources &amp; Schema Explorer
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                Pushdown Mode Active
              </span>
            </div>
            <p className="text-slate-500 text-xs">
              Inspect live schemas, explore tables, view saved column profiles, and execute pushdown quality assertions.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 w-full lg:w-auto">
            <div className="relative flex-1 sm:w-56">
              <svg className="absolute left-3 top-2.5 w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
              <input
                type="text"
                placeholder="Filter tables..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-9 pr-4 py-2 bg-[#F9FAFB] border border-slate-200 rounded-xl text-sm text-slate-900 focus:outline-none focus:border-emerald-500 transition-all placeholder-slate-400"
              />
            </div>

            {activeSource && !activeSource.isDefault && (
              <>
                <button
                  onClick={() => setViewMode(prev => prev === 'profiles' ? 'schema' : 'profiles')}
                  className={`px-4 py-2 rounded-xl text-sm font-semibold transition-all shrink-0 cursor-pointer border ${
                    viewMode === 'profiles'
                      ? 'bg-blue-50 border-blue-300 text-blue-700'
                      : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {viewMode === 'profiles' ? 'Schema View' : `View Profiles (${Object.keys(database).length})`}
                </button>

                <button
                  onClick={async () => {
                    setProfilingSource(true);
                    try {
                      const res = await middlewareApi.profileSource(
                        activeSource.source_type,
                        activeSource.credentials,
                        null,
                        activeSource.backendId || null
                      );
                      const profRes = await middlewareApi.getDatabaseProfiles(activeSource.backendId || null);
                      if (profRes?.data) setDatabase(profRes.data);
                      setViewMode('profiles');
                      alert(res?.message || 'Source profiling completed and saved!');
                    } catch (err) {
                      alert('Source profiling failed: ' + err.message);
                    } finally {
                      setProfilingSource(false);
                    }
                  }}
                  disabled={profilingSource}
                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-sm flex items-center space-x-2 shadow-sm transition-all shrink-0 disabled:opacity-50 cursor-pointer"
                >
                  <span>{profilingSource ? 'Profiling...' : 'Profile All Tables'}</span>
                </button>
              </>
            )}

            <button
              onClick={() => setIsConnectModalOpen(true)}
              className="px-4 py-2 rounded-xl bg-[#1B2330] hover:bg-slate-800 text-white font-semibold text-sm flex items-center space-x-2 shadow-sm transition-all shrink-0 cursor-pointer"
            >
              <svg className="w-4 h-4 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4"/></svg>
              <span>Connect Data Source</span>
            </button>
          </div>
        </div>

        {/* Connected Data Sources Selector Pills */}
        <div className="flex items-center space-x-2 overflow-x-auto pt-4 border-t border-slate-100">
          <span className="text-[11px] uppercase font-semibold tracking-wider text-slate-500 mr-2 shrink-0">Connected Warehouses:</span>
          {sources.length === 0 ? (
            <span className="text-xs text-slate-400 italic">No warehouses connected yet. Click &quot;Connect Data Source&quot; to begin.</span>
          ) : sources.map(s => {
            const isActive = s.id === activeSourceId;
            const engineSpec = SUPPORTED_SOURCES.find(e => e.id === s.source_type) || SUPPORTED_SOURCES[0];
            return (
              <button
                key={s.id}
                onClick={() => setActiveSourceId(s.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold flex items-center space-x-2 border transition-all cursor-pointer shrink-0 ${
                  isActive
                    ? 'bg-[#1B2330] border-[#1B2330] text-white shadow-sm'
                    : 'bg-[#F9FAFB] border-slate-200 text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                <span>{engineSpec.icon}</span>
                <span>{s.name}</span>
                {!s.isDefault && (
                  <span
                    onClick={(e) => handleRemoveSource(s.id, e)}
                    className={`ml-1 cursor-pointer p-0.5 rounded ${isActive ? 'text-slate-300 hover:text-rose-300' : 'text-slate-400 hover:text-rose-600'}`}
                    title="Disconnect this source"
                  >
                    ×
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Offline Notice Banner if RDS is Unreachable */}
      {offlineNotice && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-start space-x-3 text-amber-900 shadow-sm">
          <svg className="w-5 h-5 shrink-0 mt-0.5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <div className="text-xs">
            <span className="font-semibold text-amber-800">RDS Network Notice:</span> {offlineNotice}
            <div className="text-amber-700 mt-1">
              Showing sample Pagila schema below so you can explore the Navigator UI. Click <strong className="text-slate-900">+ Connect Data Source</strong> above to connect any database.
            </div>
          </div>
        </div>
      )}

      {/* Main Table Explorer */}
      <div className="space-y-3">
        {loading ? (
          <div className="bg-white rounded-2xl border border-[#EAECF0] flex items-center justify-center py-24">
            <div className="flex flex-col items-center">
              <div className="w-10 h-10 rounded-full border-t-2 border-emerald-500 animate-spin mb-4"></div>
              <p className="text-slate-500 text-sm">Querying {activeSource?.name || 'Data Source'} Catalog...</p>
            </div>
          </div>
        ) : error ? (
          <div className="bg-rose-50 border border-rose-200 rounded-2xl p-6 flex flex-col items-center text-center">
            <svg className="w-10 h-10 text-rose-500 mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" /></svg>
            <h3 className="text-slate-900 font-semibold mb-1">Failed to Reach Data Source</h3>
            <p className="text-rose-700 text-xs max-w-md">{error}</p>
          </div>
        ) : viewMode === 'profiles' ? (
          Object.keys(database).length === 0 ? (
            <div className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl p-12 text-center">
              <p className="text-slate-600 text-sm mb-2">No saved profiles yet for {activeSource?.name || 'this data source'}.</p>
              <p className="text-xs text-slate-400">Click <strong className="text-emerald-600">Profile All Tables</strong> above to compute and store statistical column profiles.</p>
            </div>
          ) : (
            Object.entries(database)
              .filter(([tName]) => tName.toLowerCase().includes(searchTerm.toLowerCase()))
              .map(([tName, profCols]) => (
                <div key={tName} className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl overflow-hidden">
                  <div className="p-4 border-b border-slate-100 flex items-center justify-between bg-[#F9FAFB]">
                    <div className="flex items-center space-x-3">
                      <span className="text-slate-900 font-semibold text-sm">{tName}</span>
                      <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                        {profCols.length} Profiled Columns
                      </span>
                    </div>
                    <span className="text-xs text-slate-500">
                      Rows: <strong className="text-slate-900">{profCols[0]?.total_rows ?? '-'}</strong>
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs whitespace-nowrap">
                      <thead>
                        <tr className="bg-[#F9FAFB] text-slate-500 border-b border-slate-200 uppercase text-[11px] tracking-wider">
                          <th className="p-3 font-semibold">Column</th>
                          <th className="p-3 font-semibold">Type</th>
                          <th className="p-3 font-semibold text-right">Null %</th>
                          <th className="p-3 font-semibold text-right">Distinct %</th>
                          <th className="p-3 font-semibold">Min</th>
                          <th className="p-3 font-semibold">Max</th>
                          <th className="p-3 font-semibold text-right">Avg</th>
                          <th className="p-3 font-semibold text-right">Length</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {profCols.map((col, idx) => (
                          <tr key={col.id || idx} className="hover:bg-slate-50/80">
                            <td className="p-3 font-medium text-slate-900">{col.column_name}</td>
                            <td className="p-3 font-mono text-blue-700">{col.data_type}</td>
                            <td className="p-3 text-right">
                              <span className={`px-2 py-0.5 rounded-full font-medium ${Number(col.null_rate) > 0 ? 'bg-amber-50 text-amber-700 border border-amber-200' : 'bg-emerald-50 text-emerald-700 border border-emerald-200'}`}>
                                {(Number(col.null_rate || 0) * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="p-3 text-right text-blue-600 font-medium">{(Number(col.distinct_rate || 0) * 100).toFixed(1)}%</td>
                            <td className="p-3 font-mono text-slate-600 max-w-[140px] truncate">{col.min_value ?? '-'}</td>
                            <td className="p-3 font-mono text-slate-600 max-w-[140px] truncate">{col.max_value ?? '-'}</td>
                            <td className="p-3 text-right font-mono text-slate-600">{col.avg_value != null ? Number(col.avg_value).toFixed(2) : '-'}</td>
                            <td className="p-3 text-right font-mono text-slate-500">
                              {col.min_length != null || col.max_length != null ? `${col.min_length ?? 0}–${col.max_length ?? 0}` : '-'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))
          )
        ) : filteredTableNames.length === 0 ? (
          <div className="bg-white rounded-2xl border border-[#EAECF0] text-center py-20 text-slate-500 text-sm">
            No tables found matching your search.
          </div>
        ) : (
          filteredTableNames.map(tableObj => {
            const tableName = tableObj.table_name;
            const isExpanded = !!expandedTables[tableName];
            const columns = activeSource?.isDefault ? (database[tableName] || []) : (tableColumns[tableName] || []);

            return (
              <div key={tableName} className="bg-white border border-[#EAECF0] shadow-[0_4px_16px_rgba(15,23,42,0.04)] rounded-2xl overflow-hidden transition-all hover:border-slate-300">
                <div
                  onClick={() => toggleTable(tableName)}
                  className="w-full flex items-center justify-between p-4 hover:bg-slate-50/80 transition-colors cursor-pointer group"
                >
                  <div className="flex items-center space-x-3.5">
                    <div className="w-8 h-8 rounded-lg bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 transition-colors">
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4" /></svg>
                    </div>
                    <div>
                      <h3 className="text-slate-900 font-semibold text-sm group-hover:text-emerald-700 transition-colors">{tableName}</h3>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {columns.length > 0 ? `${columns.length} Columns` : 'Click to inspect columns'}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center space-x-3">
                    <button
                      onClick={(e) => handleViewSample(tableName, e)}
                      className="px-3 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 text-xs font-semibold transition-colors border border-blue-200 flex items-center space-x-1.5 cursor-pointer"
                    >
                      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" /></svg>
                      <span>Inspect Sample</span>
                    </button>

                    <div className={`text-slate-400 transition-transform duration-200 ${isExpanded ? 'rotate-180' : ''}`}>
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 9l-7 7-7-7" /></svg>
                    </div>
                  </div>
                </div>

                {/* Expanded Column Details */}
                {isExpanded && (
                  <div className="border-t border-slate-100 bg-[#F9FAFB]">
                    {columns.length === 0 ? (
                      <div className="p-4 text-center text-xs text-slate-500">Loading column definitions...</div>
                    ) : (
                      <table className="w-full text-left text-xs whitespace-nowrap">
                        <thead className="bg-slate-100/80 text-slate-500 uppercase text-[11px] tracking-wider">
                          <tr>
                            <th className="px-6 py-2.5 font-semibold">Column Name</th>
                            <th className="px-6 py-2.5 font-semibold">Data Type</th>
                            <th className="px-6 py-2.5 font-semibold">Nullable</th>
                            <th className="px-6 py-2.5 font-semibold text-right">Pushdown Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 text-slate-700 bg-white">
                          {columns.map((col, idx) => (
                            <tr key={idx} className="hover:bg-slate-50 transition-colors">
                              <td className="px-6 py-2.5 font-mono text-blue-700 font-medium">{col.column_name}</td>
                              <td className="px-6 py-2.5">
                                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono border border-slate-200">
                                  {col.data_type}
                                </span>
                              </td>
                              <td className="px-6 py-2.5 text-slate-500">
                                {col.is_nullable ? 'YES' : 'NO'}
                              </td>
                              <td className="px-6 py-2.5 text-right">
                                <button
                                  onClick={(e) => openQuickAction(tableName, col, e)}
                                  className="px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-xs font-semibold border border-emerald-200 transition-colors inline-flex items-center space-x-1 cursor-pointer"
                                >
                                  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"/></svg>
                                  <span>Pushdown Test</span>
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* ----------------- 1. Connect Data Source Modal ----------------- */}
      {isConnectModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
          <div className="bg-white border border-[#EAECF0] rounded-2xl w-full max-w-2xl shadow-2xl flex flex-col max-h-[90vh] overflow-hidden">
            {/* Modal Header */}
            <div className="p-6 border-b border-slate-100 flex justify-between items-center bg-[#F9FAFB]">
              <div>
                <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
                  <span>Connect Data Source</span>
                </h2>
                <p className="text-xs text-slate-500 mt-1">
                  Secure pushdown architecture: raw data never leaves your warehouse.
                </p>
              </div>
              <button onClick={() => setIsConnectModalOpen(false)} className="text-slate-400 hover:text-slate-700 transition-colors cursor-pointer">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 overflow-y-auto flex-1 space-y-6">
              {/* Engine Selector Cards */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">Select Warehouse Engine</label>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-2.5">
                  {SUPPORTED_SOURCES.map(engine => {
                    const isSelected = selectedEngine === engine.id;
                    return (
                      <button
                        key={engine.id}
                        type="button"
                        onClick={() => {
                          setSelectedEngine(engine.id);
                          setTestResult(null);
                        }}
                        className={`p-3 rounded-xl border text-left flex items-center space-x-3 transition-all cursor-pointer ${
                          isSelected
                            ? 'bg-emerald-50 border-emerald-500 shadow-sm'
                            : 'bg-[#F9FAFB] border-slate-200 hover:border-slate-300'
                        }`}
                      >
                        <span className="text-2xl">{engine.icon}</span>
                        <div>
                          <div className="text-xs font-semibold text-slate-900">{engine.name}</div>
                          <div className="text-[10px] text-slate-500">{engine.defaultPort ? `Port ${engine.defaultPort}` : 'Cloud DW'}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Dynamic Connection Form */}
              <div className="space-y-4 pt-2 border-t border-slate-100">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Friendly Connection Name</label>
                  <input
                    type="text"
                    value={connectionName}
                    onChange={(e) => setConnectionName(e.target.value)}
                    placeholder="e.g. Analytics Production Cluster"
                    className="w-full px-3 py-2 bg-[#F9FAFB] border border-slate-200 rounded-xl text-sm text-slate-900 focus:outline-none focus:border-emerald-500"
                  />
                </div>

                {SUPPORTED_SOURCES.find(s => s.id === selectedEngine)?.fields.map(field => (
                  <div key={field.name}>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {field.label} {field.required && <span className="text-rose-500">*</span>}
                    </label>
                    {field.type === 'checkbox' ? (
                      <label className="inline-flex items-center space-x-2 text-xs text-slate-700 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={credentials[field.name] !== undefined ? !!credentials[field.name] : !!field.defaultValue}
                          onChange={(e) => setCredentials(prev => ({ ...prev, [field.name]: e.target.checked }))}
                          className="rounded border-slate-300 accent-emerald-600 focus:ring-0"
                        />
                        <span>Enforce TLS/SSL encryption</span>
                      </label>
                    ) : (
                      <input
                        type={field.type}
                        value={credentials[field.name] || ''}
                        onChange={(e) => setCredentials(prev => ({ ...prev, [field.name]: e.target.value }))}
                        placeholder={field.placeholder}
                        className="w-full px-3 py-2 bg-[#F9FAFB] border border-slate-200 rounded-xl text-slate-900 focus:outline-none focus:border-emerald-500 font-mono text-xs"
                      />
                    )}
                  </div>
                ))}
              </div>

              {/* Real-Time Diagnostic Test Result Banner */}
              {testResult && (
                <div className={`p-4 rounded-xl border text-xs flex items-start space-x-3 ${
                  testResult.status === 'success' || testResult.data?.success
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}>
                  <div className="shrink-0 mt-0.5 font-bold">
                    {testResult.status === 'success' || testResult.data?.success ? '✓' : '✗'}
                  </div>
                  <div>
                    <div className="font-semibold text-sm">
                      {testResult.status === 'success' || testResult.data?.success ? 'Connection Successful' : 'Connection Failed'}
                    </div>
                    <div className="mt-1">{testResult.message || testResult.data?.message}</div>
                    {testResult.data?.latency_ms && (
                      <div className="mt-1 text-emerald-700 font-mono text-[11px]">
                        Latency: {testResult.data.latency_ms}ms | Version: {testResult.data.version}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-slate-100 bg-[#F9FAFB] flex justify-between items-center">
              <button
                type="button"
                onClick={handleTestConnection}
                disabled={testingConnection}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 transition-colors flex items-center space-x-2 cursor-pointer disabled:opacity-50"
              >
                {testingConnection ? (
                  <>
                    <div className="w-3.5 h-3.5 border-t-2 border-slate-600 rounded-full animate-spin"></div>
                    <span>Testing...</span>
                  </>
                ) : (
                  <>
                    <svg className="w-3.5 h-3.5 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"/></svg>
                    <span>Test Connection</span>
                  </>
                )}
              </button>

              <div className="flex space-x-2">
                <button
                  type="button"
                  onClick={() => setIsConnectModalOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-500 hover:text-slate-900 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleSaveConnection}
                  className="px-4 py-2 rounded-xl text-xs font-semibold bg-[#1B2330] hover:bg-slate-800 text-white transition-all shadow-sm cursor-pointer"
                >
                  Save &amp; Connect
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ----------------- 2. Inspect Sample Modal ----------------- */}
      {sampleModal.isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
          <div className="bg-white border border-[#EAECF0] rounded-2xl w-full max-w-4xl shadow-2xl flex flex-col max-h-[85vh] overflow-hidden">
            <div className="p-6 border-b border-slate-100 flex justify-between items-center bg-[#F9FAFB]">
              <div>
                <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
                  <span>Sample Records:</span>
                  <span className="font-mono text-blue-700">{sampleModal.tableName}</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">Read-only sample (up to 25 rows) fetched directly from warehouse.</p>
              </div>
              <button onClick={() => setSampleModal(prev => ({ ...prev, isOpen: false }))} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>

            <div className="p-6 overflow-auto flex-1">
              {sampleModal.loading ? (
                <div className="py-20 flex flex-col items-center">
                  <div className="w-8 h-8 border-t-2 border-blue-600 rounded-full animate-spin mb-3"></div>
                  <p className="text-xs text-slate-500">Fetching sample rows...</p>
                </div>
              ) : sampleModal.error ? (
                <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 text-xs text-center">
                  {sampleModal.error}
                </div>
              ) : sampleModal.rows.length === 0 ? (
                <div className="py-16 text-center text-slate-500 text-xs">No records found in this table.</div>
              ) : (
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs whitespace-nowrap">
                    <thead className="bg-[#F9FAFB] text-slate-500 border-b border-slate-200">
                      <tr>
                        {Object.keys(sampleModal.rows[0] || {}).map((col, idx) => (
                          <th key={idx} className="px-4 py-2.5 font-mono font-semibold">{col}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-slate-700">
                      {sampleModal.rows.map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-slate-50">
                          {Object.values(row).map((val, cIdx) => (
                            <td key={cIdx} className="px-4 py-2 font-mono text-[11px] text-slate-700">
                              {val === null || val === undefined ? <span className="text-slate-400 italic">null</span> : String(val)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ----------------- 3. Pushdown Test / Profiling Modal ----------------- */}
      {quickActionModal.isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
          <div className="bg-white border border-[#EAECF0] rounded-2xl w-full max-w-xl shadow-2xl flex flex-col max-h-[85vh] overflow-hidden">
            <div className="p-6 border-b border-slate-100 flex justify-between items-center bg-[#F9FAFB]">
              <div>
                <h3 className="text-lg font-bold text-slate-900 flex items-center space-x-2">
                  <span>Pushdown Action:</span>
                  <span className="font-mono text-emerald-700">{quickActionModal.tableName}.{quickActionModal.columnName}</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">Executes SQL aggregations directly inside {activeSource?.name || 'your warehouse'}.</p>
              </div>
              <button onClick={() => setQuickActionModal(prev => ({ ...prev, isOpen: false }))} className="text-slate-400 hover:text-slate-700 cursor-pointer">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>

            <div className="p-6 overflow-y-auto flex-1 space-y-6">
              {quickActionModal.error && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-rose-700 text-xs">
                  {quickActionModal.error}
                </div>
              )}

              {/* Action 1: Pushdown Profiling */}
              <div className="p-4 bg-[#F9FAFB] border border-slate-200 rounded-xl space-y-3">
                <div className="flex justify-between items-center">
                  <div>
                    <h4 className="text-sm font-semibold text-slate-900">1. Compute Column Statistics</h4>
                    <p className="text-[11px] text-slate-500">Pushes down a single aggregation query calculating nulls, distincts, min, max, avg.</p>
                  </div>
                  <button
                    onClick={executePushdownProfile}
                    disabled={quickActionModal.loading}
                    className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 shrink-0"
                  >
                    Run Profiling
                  </button>
                </div>

                {quickActionModal.profileStats && (
                  <div className="mt-3 p-3 bg-white border border-slate-200 rounded-lg grid grid-cols-3 gap-2 text-xs font-mono">
                    <div><span className="text-slate-400">Rows:</span> <span className="text-slate-900 font-semibold">{quickActionModal.profileStats.total_rows}</span></div>
                    <div><span className="text-slate-400">Nulls:</span> <span className="text-slate-900 font-semibold">{quickActionModal.profileStats.null_count} ({quickActionModal.profileStats.null_rate * 100}%)</span></div>
                    <div><span className="text-slate-400">Distinct:</span> <span className="text-slate-900 font-semibold">{quickActionModal.profileStats.distinct_count}</span></div>
                    <div><span className="text-slate-400">Min:</span> <span className="text-slate-900 font-semibold">{String(quickActionModal.profileStats.min_value)}</span></div>
                    <div><span className="text-slate-400">Max:</span> <span className="text-slate-900 font-semibold">{String(quickActionModal.profileStats.max_value)}</span></div>
                    <div><span className="text-slate-400">Latency:</span> <span className="text-emerald-600 font-semibold">{quickActionModal.profileStats.profiling_latency_ms}ms</span></div>
                  </div>
                )}
              </div>

              {/* Action 2: Pushdown Rule Assertion */}
              <div className="p-4 bg-[#F9FAFB] border border-slate-200 rounded-xl space-y-3">
                <div>
                  <h4 className="text-sm font-semibold text-slate-900">2. Test Rule Assertion</h4>
                  <p className="text-[11px] text-slate-500">Runs pushdown SQL checking if any rows violate a specific quality rule.</p>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Rule Type</label>
                    <select
                      value={quickActionModal.ruleType}
                      onChange={(e) => setQuickActionModal(prev => ({ ...prev, ruleType: e.target.value }))}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs text-slate-900"
                    >
                      <option value="not_null">Not Null</option>
                      <option value="unique">Uniqueness</option>
                      <option value="min_value">Min Value</option>
                      <option value="max_value">Max Value</option>
                      <option value="min_length">Min Length</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Config JSON</label>
                    <input
                      type="text"
                      value={quickActionModal.ruleConfig}
                      onChange={(e) => setQuickActionModal(prev => ({ ...prev, ruleConfig: e.target.value }))}
                      placeholder='{"min_value": 0}'
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs text-slate-900 font-mono"
                    />
                  </div>
                </div>

                <button
                  onClick={executePushdownAssert}
                  disabled={quickActionModal.loading}
                  className="w-full py-2 rounded-lg bg-[#1B2330] hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  Execute Pushdown Assertion
                </button>

                {quickActionModal.assertResult && (
                  <div className={`mt-3 p-3 rounded-lg border text-xs ${
                    quickActionModal.assertResult.passed
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                      : 'bg-rose-50 border-rose-200 text-rose-800'
                  }`}>
                    <div className="font-semibold text-sm">
                      {quickActionModal.assertResult.passed ? '✓ Rule Passed (0 Violations)' : `✗ Rule Failed (${quickActionModal.assertResult.violation_count} Violations)`}
                    </div>
                    <div className="mt-1 text-slate-600 font-mono text-[11px]">
                      Execution Time: {quickActionModal.assertResult.execution_time_ms}ms
                    </div>
                    {quickActionModal.assertResult.sample_violations?.length > 0 && (
                      <div className="mt-2 text-slate-700">
                        <span className="font-semibold">Sample Offending Values:</span> {quickActionModal.assertResult.sample_violations.join(', ')}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
