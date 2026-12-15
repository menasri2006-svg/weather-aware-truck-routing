import { useEffect, useState } from 'react';
import { INTERVALS, mapServerErrors, toRequestPayload, validateTrip } from '../../utils/validation';
import LocationInput from './LocationInput';

function defaultDeparture() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, '0');
  return { date: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`, time: `${pad(d.getHours())}:00` };
}

export default function TripForm({ onSubmit, onIntervalChange, loading, serverError }) {
  const dep = defaultDeparture();
  const [values, setValues] = useState({
    origin: { label: '', lat: null, lon: null },
    destination: { label: '', lat: null, lon: null },
    departureDate: dep.date,
    departureTime: dep.time,
    loadLb: '38000',
    intervalMi: 25,
  });
  const [errors, setErrors] = useState({});
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (serverError?.fields && Object.keys(serverError.fields).length) setErrors(mapServerErrors(serverError.fields));
  }, [serverError]);

  const set = (key) => (val) => {
    setValues((v) => {
      const next = { ...v, [key]: val };
      if (touched) setErrors(validateTrip(next));
      return next;
    });
  };

  const submit = (e) => {
    e.preventDefault();
    setTouched(true);
    const errs = validateTrip(values);
    setErrors(errs);
    if (Object.keys(errs).length === 0 && !loading) onSubmit(toRequestPayload(values));
  };

  const swap = () => setValues((v) => ({ ...v, origin: v.destination, destination: v.origin }));

  return (
    <form className="trip-form" onSubmit={submit} noValidate aria-label="Trip details">
      <div className="form-section-title">Trip</div>
      <LocationInput label="Origin" icon="●" placeholder="City or address" value={values.origin} onChange={set('origin')} error={errors.origin} />
      <button type="button" className="swap-btn" onClick={swap} aria-label="Swap origin and destination" title="Swap">⇅</button>
      <LocationInput label="Destination" icon="■" placeholder="City or address" value={values.destination} onChange={set('destination')} error={errors.destination} />

      <div className="field-row">
        <div className={`field ${errors.departureDate ? 'has-error' : ''}`}>
          <label htmlFor="dep-date">Departure date</label>
          <input id="dep-date" type="date" value={values.departureDate} aria-invalid={Boolean(errors.departureDate)}
            onChange={(e) => set('departureDate')(e.target.value)} />
        </div>
        <div className={`field ${errors.departureTime ? 'has-error' : ''}`}>
          <label htmlFor="dep-time">Time</label>
          <input id="dep-time" type="time" value={values.departureTime} aria-invalid={Boolean(errors.departureTime)}
            onChange={(e) => set('departureTime')(e.target.value)} />
        </div>
      </div>
      {(errors.departureDate || errors.departureTime) && (
        <p className="field-error" role="alert">{errors.departureDate || errors.departureTime}</p>
      )}
      <p className="hint">Local time at the origin.</p>

      <div className={`field ${errors.loadLb ? 'has-error' : ''}`}>
        <label htmlFor="load">Load weight</label>
        <div className="input-wrap suffix">
          <input id="load" type="number" inputMode="numeric" min="0" max="80000" step="100"
            value={values.loadLb} aria-invalid={Boolean(errors.loadLb)} onChange={(e) => set('loadLb')(e.target.value)} />
          <span className="input-suffix">lb</span>
        </div>
        {errors.loadLb && <p className="field-error" role="alert">{errors.loadLb}</p>}
        <p className="hint">Over 30,000 lb or 40,000 lb raises high-wind risk.</p>
      </div>

      <fieldset className="field">
        <legend>Weather sampling interval</legend>
        <div className="segmented" role="radiogroup" aria-label="Weather sampling interval">
          {INTERVALS.map((mi) => (
            <button type="button" key={mi} role="radio" aria-checked={Number(values.intervalMi) === mi}
              className={Number(values.intervalMi) === mi ? 'on' : ''}
              onClick={() => {
                set('intervalMi')(mi);
                onIntervalChange?.(mi);
              }}>
              {mi} mi
            </button>
          ))}
        </div>
      </fieldset>

      <button type="submit" className="primary-btn" disabled={loading} aria-busy={loading}>
        {loading ? <><span className="btn-spinner" aria-hidden="true" /> Analyzing routes…</> : 'Analyze routes'}
      </button>
      {serverError && !Object.keys(serverError.fields || {}).length && (
        <div className="form-alert" role="alert">{serverError.message}</div>
      )}
    </form>
  );
}
