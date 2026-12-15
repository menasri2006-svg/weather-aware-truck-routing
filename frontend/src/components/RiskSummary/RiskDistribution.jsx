import { memo } from 'react';
import { formatDuration, formatMiles, pct } from '../../utils/format';
import { RISK_LEVELS, riskMeta, routeColor } from '../../utils/risk';
import RiskBadge from './RiskBadge';
import RiskBar from './RiskBar';

const FACTOR_LABEL = {
  no_travel: 'no No Travel miles',
  no_travel_miles: 'fewer No Travel miles',
  severe_miles: 'fewer Severe miles',
  high_miles: 'fewer High miles',
  average_risk: 'lower average risk',
  duration: 'shorter drive time',
};

function Legend() {
  return (
    <div className="legend" aria-label="Risk legend">
      {[...RISK_LEVELS, 'unknown'].map((k) => (
        <span key={k} className="legend-item">
          <i className={`sw ${k === 'unknown' ? 'unknown' : ''}`} style={{ background: k === 'unknown' ? undefined : riskMeta(k).color }} />
          {riskMeta(k).label}
        </span>
      ))}
    </div>
  );
}

/** Miles per risk band, every route, plus the full comparison table (the chart's table view). */
function RiskDistribution({ routes, selectedRouteId, onSelect }) {
  return (
    <div className="distribution">
      <Legend />
      <div className="dist-rows">
        {routes.map((r) => (
          <button key={r.id} type="button" className={`dist-row ${r.id === selectedRouteId ? 'selected' : ''}`}
            onClick={() => onSelect(r.id)} style={{ '--route-color': routeColor(r) }}>
            <span className="dist-name"><i className="rc-swatch" />{r.name} <span className="muted">#{r.ranking.rank}</span></span>
            <RiskBar risk={r.risk} height={16} />
            <span className="dist-total">{formatMiles(r.distance_mi, 0)}</span>
          </button>
        ))}
      </div>
      <div className="table-scroll">
        <table className="data-table compare">
          <caption className="sr-only">Route comparison</caption>
          <thead>
            <tr>
              <th scope="col">Route</th><th scope="col">Rank</th>
              <th scope="col" className="num">Severe mi</th><th scope="col" className="num">High mi</th>
              <th scope="col" className="num">No Travel mi</th><th scope="col" className="num">Avg risk</th>
              <th scope="col" className="num">Drive time</th>
              {RISK_LEVELS.map((k) => <th key={k} scope="col" className="num">{riskMeta(k).label} mi</th>)}
              <th scope="col" className="num">Unknown mi</th><th scope="col" className="num">Coverage</th>
              <th scope="col">Peak</th><th scope="col">Checkpoints</th>
            </tr>
          </thead>
          <tbody>
            {routes.map((r) => (
              <tr key={r.id} className={r.id === selectedRouteId ? 'selected' : ''}>
                <th scope="row">{r.name}</th>
                <td>#{r.ranking.rank}{r.ranking.deciding_factor ? <span className="muted"> · {r.ranking.rank === 1 ? 'won on ' : 'lost on '}{FACTOR_LABEL[r.ranking.deciding_factor] || r.ranking.deciding_factor}</span> : ''}</td>
                <td className="num">{r.risk.severe_miles.toFixed(1)}</td>
                <td className="num">{r.risk.high_miles.toFixed(1)}</td>
                <td className="num">{r.risk.no_travel_miles.toFixed(1)}</td>
                <td className="num">{r.risk.average_risk == null ? '—' : r.risk.average_risk.toFixed(3)}</td>
                <td className="num">{formatDuration(r.duration_s)}</td>
                {RISK_LEVELS.map((k) => <td key={k} className="num">{r.risk.miles_by_level[k].toFixed(1)}</td>)}
                <td className="num">{r.risk.unknown_miles.toFixed(1)}</td>
                <td className="num">{pct(r.risk.coverage_pct)}</td>
                <td><RiskBadge risk={r.risk.max_risk} size="xs" /></td>
                <td className="muted">
                  {[...RISK_LEVELS, 'unknown'].filter((k) => r.risk.checkpoint_counts[k]).map((k) => `${r.risk.checkpoint_counts[k]} ${riskMeta(k).label}`).join(', ')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">Ranking: fewest Severe miles → fewest High miles → lowest average risk → shortest drive time. Routes with No Travel miles are never ranked above routes without.</p>
    </div>
  );
}

export default memo(RiskDistribution);
