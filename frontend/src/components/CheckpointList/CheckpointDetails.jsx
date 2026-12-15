import { formatDateTime, formatMiles, formatNumber } from '../../utils/format';
import { STATUS_TEXT } from '../../utils/risk';
import RiskBadge from '../RiskSummary/RiskBadge';

/** Checkpoint detail card (rendered inside the map popup). */
export default function CheckpointDetails({ route, checkpoint: cp, tripTimeZone }) {
  if (!cp) return null;
  const w = cp.weather;
  const r = cp.risk;
  return (
    <div className="cp-details" data-testid="checkpoint-details">
      <div className="cp-title">
        {route.name} · {cp.kind === 'origin' ? 'Origin' : cp.kind === 'destination' ? 'Destination' : `Checkpoint ${cp.index}`}
      </div>
      <dl>
        <div><dt>Distance</dt><dd>{formatMiles(cp.distance_mi)} from origin</dd></div>
        <div><dt>Est. arrival</dt><dd>{formatDateTime(cp.eta_utc, tripTimeZone)}</dd></div>
        {cp.tz !== tripTimeZone && <div><dt>Local time</dt><dd>{formatDateTime(cp.eta_utc, cp.tz)}</dd></div>}
        <div><dt>Wind</dt><dd>{formatNumber(w.wind_mph, 0, 'mph')}{w.gust_mph != null && <span className="muted"> (gusts {formatNumber(w.gust_mph, 0)})</span>}</dd></div>
        <div><dt>Rain</dt><dd>{formatNumber(w.rain_in_hr, 2, 'in/hr')}</dd></div>
        <div><dt>Snow</dt><dd>{formatNumber(w.snow_in_hr, 2, 'in/hr')}</dd></div>
        <div><dt>Temperature</dt><dd>{formatNumber(w.temp_f, 0, '°F')}</dd></div>
        <div><dt>Weather risk</dt><dd><RiskBadge risk={r.weather_risk} size="sm" /></dd></div>
        <div><dt>Load-adjusted</dt><dd><RiskBadge risk={r.adjusted_risk} size="sm" />{r.load_adjusted && <span className="tag-up"> ↑ load rule</span>}</dd></div>
      </dl>
      {r.load_rule_description && r.load_adjusted && <p className="cp-note">{r.load_rule_description}</p>}
      {w.status !== 'ok' && <p className="cp-note warn">{STATUS_TEXT[w.status] || w.status}: risk treated as unknown, not safe.</p>}
      <p className="cp-source">
        Forecast for {formatDateTime(w.valid_time, tripTimeZone)} (lead {w.lead_hours} h). Wind interpolated between model hours;
        rain/snow are the hourly totals for the hour containing the ETA.
      </p>
    </div>
  );
}
