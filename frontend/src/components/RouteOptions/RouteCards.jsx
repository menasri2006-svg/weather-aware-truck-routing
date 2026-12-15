import { memo } from 'react';
import { formatDuration, formatMiles, formatTime, pct } from '../../utils/format';
import { routeColor } from '../../utils/risk';
import RiskBadge from '../RiskSummary/RiskBadge';
import RiskBar from '../RiskSummary/RiskBar';

function RouteCard({ route, selected, recommended, timeZone, onSelect }) {
  const r = route.risk;
  const noTravel = r.no_travel_miles > 0;
  return (
    <li>
      <button
        type="button"
        className={`route-card ${selected ? 'selected' : ''} ${noTravel ? 'no-travel' : ''}`}
        aria-pressed={selected}
        onClick={() => onSelect(route.id)}
        style={{ '--route-color': routeColor(route) }}
        data-testid={`route-card-${route.id}`}
      >
        <div className="rc-head">
          <span className="rc-swatch" aria-hidden="true" />
          <span className="rc-name">{route.name}</span>
          <span className="rc-rank">#{route.ranking.rank}</span>
          {recommended && <span className="rc-tag rec">Recommended</span>}
          {noTravel && <span className="rc-tag danger">No Travel segments</span>}
        </div>
        <div className="rc-sub">{route.summary || route.source_label}</div>
        {route.source !== 'provider_primary' && route.source !== 'provider_alternative' && (
          <div className="rc-source">{route.source_label}</div>
        )}
        <dl className="rc-stats">
          <div><dt>Distance</dt><dd>{formatMiles(route.distance_mi, 0)}</dd></div>
          <div><dt>Drive time</dt><dd>{formatDuration(route.duration_s)}</dd></div>
          <div><dt>Arrive</dt><dd>{formatTime(route.arrival_utc, timeZone)}</dd></div>
        </dl>
        <RiskBar risk={r} />
        <dl className="rc-risk">
          <div><dt>Severe mi</dt><dd className={r.severe_miles > 0 ? 'bad' : ''}>{r.severe_miles.toFixed(1)}</dd></div>
          <div><dt>High mi</dt><dd className={r.high_miles > 0 ? 'warn' : ''}>{r.high_miles.toFixed(1)}</dd></div>
          <div><dt>No Travel mi</dt><dd className={noTravel ? 'bad' : ''}>{r.no_travel_miles.toFixed(1)}</dd></div>
          <div><dt>Avg risk</dt><dd>{r.average_risk == null ? '—' : r.average_risk.toFixed(2)}</dd></div>
          <div><dt>Coverage</dt><dd className={r.coverage_pct < 100 ? 'warn' : ''}>{pct(r.coverage_pct)}</dd></div>
          <div><dt>Peak</dt><dd><RiskBadge risk={r.max_risk} size="sm" prefix={r.max_risk_is_lower_bound ? '≥ ' : ''} /></dd></div>
        </dl>
        {route.hazards.length > 0 && (
          <ul className="rc-hazards">
            {route.hazards.slice(0, 3).map((h) => (
              <li key={h.text}><RiskBadge risk={h.level} size="xs" /> {h.text}</li>
            ))}
          </ul>
        )}
        <p className="rc-reason">{route.ranking.reason}</p>
      </button>
    </li>
  );
}

function RouteCards({ routes, selectedRouteId, recommendedId, timeZone, onSelect }) {
  return (
    <ol className="route-cards" aria-label="Route options ranked">
      {routes.map((r) => (
        <RouteCard key={r.id} route={r} selected={r.id === selectedRouteId} recommended={r.id === recommendedId}
          timeZone={timeZone} onSelect={onSelect} />
      ))}
    </ol>
  );
}

export default memo(RouteCards);
