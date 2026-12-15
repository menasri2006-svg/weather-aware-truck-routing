import { riskMeta } from '../../utils/risk';

export default function RiskBadge({ risk, size = '', prefix = '' }) {
  const m = riskMeta(risk);
  return (
    <span className={`risk-chip ${size}`} style={{ background: m.color, color: m.text }} data-risk={risk}>
      {prefix}{m.label}
    </span>
  );
}
