import { vi } from 'vitest';
import analysis from './fixtures/analysis.json';

export { analysis };

export const PLACES = {
  Chicago: { label: 'Chicago, Illinois, United States', lat: 41.8781, lon: -87.6298 },
  Denver: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903 },
};

/** fetch fake routed by URL; records every call. */
export function mockFetch({ analyze = () => ({ status: 200, body: analysis }) } = {}) {
  const fn = vi.fn(async (url, opts = {}) => {
    const u = new URL(url);
    let res;
    if (u.pathname.startsWith('/api/geocode/autocomplete/')) {
      const q = u.searchParams.get('q').toLowerCase();
      res = { status: 200, body: { results: Object.values(PLACES).filter((p) => p.label.toLowerCase().includes(q)) } };
    } else if (u.pathname.startsWith('/api/routes/analyze/')) {
      res = analyze(JSON.parse(opts.body));
    } else {
      res = { status: 404, body: { error: { message: 'not found' } } };
    }
    return { ok: res.status < 400, status: res.status, json: async () => res.body };
  });
  globalThis.fetch = fn;
  return fn;
}

export const callsTo = (fetchFn, path) => fetchFn.mock.calls.filter(([url]) => new URL(url).pathname.startsWith(path));
