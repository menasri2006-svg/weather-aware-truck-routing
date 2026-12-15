import { API_BASE_URL } from '../config';

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'network_error', fields = {} } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

async function request(path, { method = 'GET', body, signal, params } = {}) {
  const url = new URL(`${API_BASE_URL}${path}`, window.location.origin);
  if (params) Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  let res;
  try {
    res = await fetch(url.toString(), {
      method,
      signal,
      headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === 'AbortError') throw err;
    throw new ApiError('Cannot reach the routing server. Check your connection and retry.');
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    const e = data?.error || {};
    throw new ApiError(e.message || `Request failed (HTTP ${res.status}).`, {
      status: res.status,
      code: e.code || 'http_error',
      fields: e.fields || {},
    });
  }
  return data;
}

export const api = {
  analyze: (payload, signal) => request('/api/routes/analyze/', { method: 'POST', body: payload, signal }),
  autocomplete: (q, signal) => request('/api/geocode/autocomplete/', { params: { q, limit: 6 }, signal }),
  health: (signal) => request('/api/health/', { signal }),
};
