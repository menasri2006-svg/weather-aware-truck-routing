import { describe, expect, it } from 'vitest';
import { mapServerErrors, toRequestPayload, validateTrip } from './validation';

const NOW = new Date('2026-12-15T10:00:00').getTime();
const ok = {
  origin: { label: 'Chicago', lat: 41.88, lon: -87.63 },
  destination: { label: 'Denver', lat: 39.74, lon: -104.99 },
  departureDate: '2026-12-15',
  departureTime: '14:00',
  loadLb: '42000',
  intervalMi: 25,
};

describe('validateTrip', () => {
  it('accepts a valid trip', () => expect(validateTrip(ok, NOW)).toEqual({}));
  it('requires picking a suggestion (coordinates)', () => {
    expect(validateTrip({ ...ok, origin: { label: 'Chi', lat: null, lon: null } }, NOW).origin).toMatch(/suggestions/);
  });
  it('rejects identical origin and destination', () => {
    expect(validateTrip({ ...ok, destination: ok.origin }, NOW).destination).toMatch(/different/);
  });
  it.each([['-1', /negative/], ['80001', /exceed/], ['abc', /number/], ['', /Enter/]])('load %s', (v, re) => {
    expect(validateTrip({ ...ok, loadLb: v }, NOW).loadLb).toMatch(re);
  });
  it.each(['0', '30000', '80000'])('accepts load boundary %s', (v) => {
    expect(validateTrip({ ...ok, loadLb: v }, NOW).loadLb).toBeUndefined();
  });
  it('rejects dates far in the past or beyond 14 days', () => {
    expect(validateTrip({ ...ok, departureDate: '2026-12-01' }, NOW).departureDate).toMatch(/past/);
    expect(validateTrip({ ...ok, departureDate: '2027-01-15' }, NOW).departureDate).toMatch(/14 days/);
  });
  it('requires a sampling interval of 10/25/50', () => {
    expect(validateTrip({ ...ok, intervalMi: 30 }, NOW).intervalMi).toBeDefined();
  });
});

describe('payload + server errors', () => {
  it('builds the API payload', () => {
    expect(toRequestPayload(ok)).toEqual({
      origin: { label: 'Chicago', lat: 41.88, lon: -87.63 },
      destination: { label: 'Denver', lat: 39.74, lon: -104.99 },
      departure_date: '2026-12-15', departure_time: '14:00', load_lb: 42000, interval_mi: 25,
    });
  });
  it('maps backend field names to form fields', () => {
    expect(mapServerErrors({ load_lb: 'too heavy', departure: 'in the past' })).toEqual({ loadLb: 'too heavy', departureDate: 'in the past' });
  });
});
