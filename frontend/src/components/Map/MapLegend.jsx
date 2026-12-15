import { useState } from 'react';
import { HEAT_RAMPS } from './layers';
import { RISK_LEVELS, RISK_EXPLANATIONS, riskMeta } from '../../utils/risk';

export default function MapLegend({ mode, provider }) {
  const [open, setOpen] = useState(() => typeof window === 'undefined' || window.innerWidth > 1024);
  if (!open) {
    return (
      <button type="button" className="map-legend legend-toggle" onClick={() => setOpen(true)} aria-expanded="false">
        Legend
      </button>
    );
  }
  return (
    <div className="map-legend" aria-label="Map legend">
      <button type="button" className="legend-close" onClick={() => setOpen(false)} aria-label="Hide legend">×</button>
      {mode === 'risk' && (
        <>
          <div className="legend-title">Load-adjusted weather risk</div>
          <div className="legend-swatches">
            {RISK_LEVELS.map((k) => (
              <span key={k}><i style={{ background: riskMeta(k).color }} />{riskMeta(k).label}</span>
            ))}
          </div>
        </>
      )}
      {HEAT_RAMPS[mode] && (
        <>
          <div className="legend-title">{mode[0].toUpperCase() + mode.slice(1)} intensity</div>
          <div className="legend-ramp" style={{ background: `linear-gradient(90deg, ${HEAT_RAMPS[mode].join(',')})` }} />
          <div className="legend-ramp-labels"><span>None</span><span>No Travel threshold</span></div>
          <div className="legend-fine">{RISK_EXPLANATIONS[mode]}</div>
        </>
      )}
      {mode !== 'off' && (
        <>
          <div className="legend-missing"><i /> No forecast for this hour</div>
          <div className="legend-fine" title={`Smoothed from ${provider} point forecasts at route checkpoints and ±20 mi corridor points.`}>
            Interpolated from {provider} point forecasts · not radar
          </div>
        </>
      )}
      <div className="legend-route"><i className="sel" /> Selected route, by segment risk</div>
    </div>
  );
}
