/**
 * Client for interacting with the Standalone Middleware Service.
 * Automatically handles baseUrl, tenant header forwarding, and standard JSON serialization.
 */

const MIDDLEWARE_URL = process.env.NEXT_PUBLIC_MIDDLEWARE_URL || 'http://localhost:8000';

async function fetchFromMiddleware(endpoint, options = {}) {
  const url = `${MIDDLEWARE_URL}${endpoint}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {})
  };

  // Attach Cognito JWT when signed in
  if (typeof window !== 'undefined') {
    const authToken = localStorage.getItem('auth_token');
    if (authToken) {
      headers['Authorization'] = `Bearer ${authToken}`;
    }
  }

  const response = await fetch(url, {
    ...options,
    headers
  });

  if (response.status === 401 && typeof window !== 'undefined' && !endpoint.startsWith('/api/v1/auth/')) {
    localStorage.removeItem('auth_token');
    localStorage.removeItem('tenant_id');
    localStorage.removeItem('org_name');
    localStorage.removeItem('user_email');
    if (window.location.pathname !== '/login') {
      window.location.href = '/login';
    }
    throw new Error('Session expired. Redirecting to login...');
  }

  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.message || data.detail || `Middleware request failed with status ${response.status}`);
  }

  return data;
}

export const middlewareApi = {
  // Dashboard
  getMetrics: () => fetchFromMiddleware('/api/v1/dashboard/metrics'),
  getTables: () => fetchFromMiddleware('/api/v1/dashboard/tables'),

  // Rules
  getProposedRules: () => fetchFromMiddleware('/api/v1/rules'),
  approveRule: (rule_id) => fetchFromMiddleware('/api/v1/rules/approve', {
    method: 'POST',
    body: JSON.stringify({ rule_id })
  }),
  approveAllRules: (rule_ids) => fetchFromMiddleware('/api/v1/rules/approve-all', {
    method: 'POST',
    body: JSON.stringify({ rule_ids })
  }),
  rejectRule: (rule_id) => fetchFromMiddleware('/api/v1/rules/reject', {
    method: 'POST',
    body: JSON.stringify({ rule_id })
  }),
  rejectAllRules: (rule_ids) => fetchFromMiddleware('/api/v1/rules/reject-all', {
    method: 'POST',
    body: JSON.stringify({ rule_ids })
  }),
  updateRule: (rule_id, rule_config) => fetchFromMiddleware('/api/v1/rules/update', {
    method: 'POST',
    body: JSON.stringify({ rule_id, rule_config })
  }),
  getRulesSummary: () => fetchFromMiddleware('/api/v1/rules/summary'),
  getRulesHistory: () => fetchFromMiddleware('/api/v1/rules/history'),
  getActiveRules: () => fetchFromMiddleware('/api/v1/rules/active'),
  updateActiveRule: (rule_id, rule_config, severity = null) => fetchFromMiddleware(`/api/v1/rules/active/${rule_id}`, {
    method: 'PUT',
    body: JSON.stringify({ rule_config, severity })
  }),
  deleteActiveRule: (rule_id) => fetchFromMiddleware(`/api/v1/rules/active/${rule_id}`, {
    method: 'DELETE'
  }),

  // Custom Configurations & Uploads
  getConfigs: () => fetchFromMiddleware('/api/v1/configs'),
  saveConfig: (config_text) => fetchFromMiddleware('/api/v1/configs', {
    method: 'POST',
    body: JSON.stringify({ config_text })
  }),
  deleteConfig: (config_id) => fetchFromMiddleware(`/api/v1/configs/${config_id}`, {
    method: 'DELETE'
  }),
  getPresignedUrl: (filename, contentType) => fetchFromMiddleware('/api/v1/configs/presigned-url', {
    method: 'POST',
    body: JSON.stringify({ filename, contentType })
  }),
  uploadConfigFile: async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const headers = {};
    if (typeof window !== 'undefined') {
      const authToken = localStorage.getItem('auth_token');
      if (authToken) headers['Authorization'] = `Bearer ${authToken}`;
    }
    const response = await fetch(`${MIDDLEWARE_URL}/api/v1/configs/upload`, {
      method: 'POST',
      headers,
      body: formData
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || data.detail || 'File upload failed');
    }
    return data;
  },

  // Database
  getDatabaseProfiles: (data_source_id = null) => fetchFromMiddleware(
    data_source_id ? `/api/v1/database/profiles?data_source_id=${data_source_id}` : '/api/v1/database/profiles'
  ),
  insertTestRecord: (tableName, payload) => fetchFromMiddleware('/api/v1/database/insert', {
    method: 'POST',
    body: JSON.stringify({ tableName, payload })
  }),

  // Triggers
  triggerProfiler: (data_source_id = null) => fetchFromMiddleware('/api/v1/triggers/profiler', {
    method: 'POST',
    body: JSON.stringify({ data_source_id })
  }),
  triggerChecker: () => fetchFromMiddleware('/api/v1/triggers/checker', { method: 'POST' }),
  triggerAgent: (data_source_id = null, table_name = null) => fetchFromMiddleware('/api/v1/triggers/agent', {
    method: 'POST',
    body: JSON.stringify({ data_source_id, table_name })
  }),

  // Multi-Source Connectors
  getSupportedConnectors: () => fetchFromMiddleware('/api/v1/connectors/supported'),
  testConnector: (source_type, credentials) => fetchFromMiddleware('/api/v1/connectors/test', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials })
  }),
  fetchConnectorTables: (source_type, credentials, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/connectors/tables', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, schema_name, data_source_id })
  }),
  fetchConnectorColumns: (source_type, credentials, table_name, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/connectors/columns', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, table_name, schema_name, data_source_id })
  }),
  fetchConnectorSample: (source_type, credentials, table_name, schema_name, limit = 25, data_source_id) => fetchFromMiddleware('/api/v1/connectors/sample', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, table_name, schema_name, limit, data_source_id })
  }),
  pushdownProfile: (source_type, credentials, table_name, column_name, data_type, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/connectors/profile', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, table_name, column_name, data_type, schema_name, data_source_id })
  }),
  profileSource: (source_type, credentials, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/connectors/profile-source', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, schema_name, data_source_id })
  }),
  pushdownAssert: (source_type, credentials, table_name, column_name, rule_type, rule_config, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/connectors/assert', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, table_name, column_name, rule_type, rule_config, schema_name, data_source_id })
  }),
  runTableAudit: (source_type, credentials, table_name, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/audits/run', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, table_name, schema_name, data_source_id })
  }),
  runBatchAudit: (source_type, credentials, tables, schema_name, data_source_id) => fetchFromMiddleware('/api/v1/audits/run-batch', {
    method: 'POST',
    body: JSON.stringify({ source_type, credentials, tables, schema_name, data_source_id })
  }),
  fetchAuditHistory: (limit = 20) => fetchFromMiddleware(`/api/v1/audits/history?limit=${limit}`),
  fetchAuditSummary: () => fetchFromMiddleware('/api/v1/audits/summary'),
  fetchViolations: (table_name = null, limit = 100) => {
    const q = table_name ? `?table_name=${encodeURIComponent(table_name)}&limit=${limit}` : `?limit=${limit}`;
    return fetchFromMiddleware(`/api/v1/audits/violations${q}`);
  },
  listDataSources: () => fetchFromMiddleware('/api/v1/data-sources'),
  saveDataSource: (connection_name, source_type, credentials) => fetchFromMiddleware('/api/v1/data-sources', {
    method: 'POST',
    body: JSON.stringify({ connection_name, source_type, credentials })
  }),
  testSavedDataSource: (source_id) => fetchFromMiddleware(`/api/v1/data-sources/${source_id}/test`, {
    method: 'POST'
  }),
  deleteDataSource: (source_id) => fetchFromMiddleware(`/api/v1/data-sources/${source_id}`, {
    method: 'DELETE'
  }),
  signup: async (organization_name, email, password, full_name = '') => {
    const res = await fetchFromMiddleware('/api/v1/auth/signup', {
      method: 'POST',
      body: JSON.stringify({ organization_name, email, password, full_name })
    });
    return res;
  },
  confirmSignup: (email, code) => fetchFromMiddleware('/api/v1/auth/confirm', {
    method: 'POST',
    body: JSON.stringify({ email, code })
  }),
  login: async (email, password) => {
    const res = await fetchFromMiddleware('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
    if (res?.data?.token && typeof window !== 'undefined') {
      localStorage.setItem('auth_token', res.data.token);
      localStorage.setItem('tenant_id', res.data.organization.tenant_id);
      localStorage.setItem('org_name', res.data.organization.name);
      localStorage.setItem('user_email', res.data.user.email);
    }
    return res;
  },
  getMe: () => fetchFromMiddleware('/api/v1/auth/me'),
  logout: () => {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('tenant_id');
      localStorage.removeItem('org_name');
      localStorage.removeItem('user_email');
    }
  },
  listAlertChannels: () => fetchFromMiddleware('/api/v1/alerts/channels'),
  saveAlertChannel: (channel_name, channel_type, target, min_severity = 'HIGH') => fetchFromMiddleware('/api/v1/alerts/channels', {
    method: 'POST',
    body: JSON.stringify({ channel_name, channel_type, target, min_severity })
  }),
  deleteAlertChannel: (channel_id) => fetchFromMiddleware(`/api/v1/alerts/channels/${channel_id}`, {
    method: 'DELETE'
  }),
  listAuditSchedules: () => fetchFromMiddleware('/api/v1/alerts/schedules'),
  saveAuditSchedule: (data_source_id, table_name, frequency = 'daily') => fetchFromMiddleware('/api/v1/alerts/schedules', {
    method: 'POST',
    body: JSON.stringify({ data_source_id, table_name, frequency })
  }),
  deleteAuditSchedule: (schedule_id) => fetchFromMiddleware(`/api/v1/alerts/schedules/${schedule_id}`, {
    method: 'DELETE'
  }),
  runDueSchedules: () => fetchFromMiddleware('/api/v1/alerts/schedules/run-due', {
    method: 'POST'
  })
};
