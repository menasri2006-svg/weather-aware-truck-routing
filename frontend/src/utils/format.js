export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return '—';
  const mins = Math.round(seconds / 60);
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h === 0) return `${m} min`;
  return `${h} h ${String(m).padStart(2, '0')} min`;
}

export function formatMiles(mi, digits = 1) {
  if (mi == null || Number.isNaN(mi)) return '—';
  return `${Number(mi).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })} mi`;
}

export function formatNumber(v, digits = 0, unit = '') {
  if (v == null || Number.isNaN(v)) return '—';
  const s = Number(v).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return unit ? `${s} ${unit}` : s;
}

const dtfCache = new Map();
function dtf(timeZone, opts) {
  const key = `${timeZone}|${JSON.stringify(opts)}`;
  if (!dtfCache.has(key)) {
    try {
      dtfCache.set(key, new Intl.DateTimeFormat('en-US', { timeZone, ...opts }));
    } catch {
      dtfCache.set(key, new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', ...opts }));
    }
  }
  return dtfCache.get(key);
}

/** "Tue 3:45 PM CST" in the given IANA zone. */
export function formatTime(iso, timeZone = 'UTC', { weekday = true, zone = true } = {}) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return dtf(timeZone, {
    ...(weekday ? { weekday: 'short' } : {}),
    hour: 'numeric',
    minute: '2-digit',
    ...(zone ? { timeZoneName: 'short' } : {}),
  }).format(d);
}

export function formatDateTime(iso, timeZone = 'UTC') {
  if (!iso) return '—';
  return dtf(timeZone, {
    weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
  }).format(new Date(iso));
}

export function pct(v) {
  return v == null ? '—' : `${Math.round(v)}%`;
}
