// Client-side validation for fast feedback. The backend re-validates everything
// (including the exact departure window in the origin's time zone).

export const MAX_LOAD_LB = 80000;
export const INTERVALS = [10, 25, 50];

function todayISO(now) {
  const d = new Date(now);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function addDays(iso, days) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + days);
  return todayISO(d);
}

export function validateTrip(values, now = Date.now()) {
  const errors = {};
  const { origin, destination, departureDate, departureTime, loadLb, intervalMi } = values;

  if (!origin?.label?.trim()) errors.origin = 'Enter an origin.';
  else if (origin.lat == null || origin.lon == null) errors.origin = 'Select the origin from the suggestions.';

  if (!destination?.label?.trim()) errors.destination = 'Enter a destination.';
  else if (destination.lat == null || destination.lon == null) errors.destination = 'Select the destination from the suggestions.';

  if (!errors.origin && !errors.destination) {
    const same = Math.abs(origin.lat - destination.lat) < 0.01 && Math.abs(origin.lon - destination.lon) < 0.01;
    if (same) errors.destination = 'Destination must be different from the origin.';
  }

  if (!departureDate || !/^\d{4}-\d{2}-\d{2}$/.test(departureDate)) errors.departureDate = 'Choose a departure date.';
  else {
    const today = todayISO(now);
    if (departureDate < addDays(today, -1)) errors.departureDate = 'Departure date is in the past.';
    else if (departureDate > addDays(today, 14)) errors.departureDate = 'Forecasts reach ~16 days: choose a date within 14 days.';
  }

  if (!departureTime || !/^\d{2}:\d{2}$/.test(departureTime)) errors.departureTime = 'Choose a departure time.';

  if (loadLb === '' || loadLb == null) errors.loadLb = 'Enter the load weight.';
  else {
    const n = Number(loadLb);
    if (!Number.isFinite(n)) errors.loadLb = 'Load weight must be a number.';
    else if (n < 0) errors.loadLb = 'Load weight cannot be negative.';
    else if (n > MAX_LOAD_LB) errors.loadLb = `Load weight cannot exceed ${MAX_LOAD_LB.toLocaleString()} lb.`;
  }

  if (!INTERVALS.includes(Number(intervalMi))) errors.intervalMi = 'Choose 10, 25 or 50 miles.';
  return errors;
}

export function toRequestPayload(values) {
  return {
    origin: { label: values.origin.label, lat: values.origin.lat, lon: values.origin.lon },
    destination: { label: values.destination.label, lat: values.destination.lat, lon: values.destination.lon },
    departure_date: values.departureDate,
    departure_time: values.departureTime,
    load_lb: Number(values.loadLb),
    interval_mi: Number(values.intervalMi),
  };
}

// Map backend field names to form field names for server-side errors.
export const SERVER_FIELD_MAP = {
  origin: 'origin',
  destination: 'destination',
  departure_date: 'departureDate',
  departure_time: 'departureTime',
  departure: 'departureDate',
  load_lb: 'loadLb',
  interval_mi: 'intervalMi',
};

export function mapServerErrors(fields = {}) {
  const out = {};
  for (const [k, v] of Object.entries(fields)) {
    const key = SERVER_FIELD_MAP[k] || k;
    out[key] = typeof v === 'string' ? v : Object.values(v || {}).flat().join(' ');
  }
  return out;
}
