const API_BASE = '/api';

async function refreshSessionToken() {
  const refreshToken = localStorage.getItem('scc_refresh_token');
  if (!refreshToken) return null;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    localStorage.setItem('scc_token', data.access_token);
    if (data.refresh_token) {
      localStorage.setItem('scc_refresh_token', data.refresh_token);
    }
    return data.access_token;
  } catch {
    return null;
  }
}

function extractErrorDetail(errJson, statusCode) {
  if (!errJson) return `Request failed (${statusCode})`;
  if (typeof errJson.detail === 'string') return errJson.detail;
  if (Array.isArray(errJson.detail)) {
    return errJson.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
  }
  return `Request failed (${statusCode})`;
}

export async function apiRequest(path, options = {}, _retried = false) {
  const token = localStorage.getItem('scc_token');
  const isFormData = options.body instanceof FormData;
  const headers = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && !_retried && !path.startsWith('/auth/login') && !path.startsWith('/auth/refresh')) {
    const newToken = await refreshSessionToken();
    if (newToken) {
      return apiRequest(path, options, true);
    }
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const err = await response.json();
      detail = extractErrorDetail(err, response.status);
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }

  return response.json();
}
