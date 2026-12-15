import { formatMiles } from '../../utils/format';
import { RISK_LEVELS, riskMeta } from '../../utils/risk';

/** Single horizontal bar: miles in each risk band + unknown, in route order of severity. */
export default function RiskBar({ risk, height = 10 }) {
  const parts = [...RISK_LEVELS.map((k) => [k, risk.miles_by_level[k] || 0]), ['unknown', risk.unknown_miles || 0]]
    .filter(([, mi]) => mi > 0.05);
  const total = risk.total_miles || 1;
  const label = parts.map(([k, mi]) => `${riskMeta(k).label} ${formatMiles(mi)}`).join(', ');
  return (
    <div className="risk-bar" style={{ height }} role="img" aria-label={`Miles by risk: ${label}`} title={label}>
      {parts.map(([k, mi]) => (
        <span key={k} className={k === 'unknown' ? 'unknown' : ''}
          style={{ width: `${(mi / total) * 100}%`, background: k === 'unknown' ? undefined : riskMeta(k).color }} />
      ))}
    </div>
  );
}
