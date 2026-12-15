import { useEffect, useRef, useState } from 'react';
import { formatDateTime, formatMiles } from '../../utils/format';
import { riskMeta } from '../../utils/risk';
import { SLIDER_HOURS } from '../../utils/mapData';

const MODES = [
  { id: 'risk', label: 'Risk' },
  { id: 'wind', label: 'Wind' },
  { id: 'rain', label: 'Rain' },
  { id: 'snow', label: 'Snow' },
  { id: 'off', label: 'Off' },
];

/**
 * 0-48 h after departure. Moving it only re-styles data already in memory:
 * no network requests are made.
 */
export default function ForecastSlider({ hours, hour, onHourChange, mode, onModeChange, timeZone, truck, routeName }) {
  const [playing, setPlaying] = useState(false);
  const timer = useRef(null);

  useEffect(() => {
    if (!playing) return undefined;
    timer.current = setInterval(() => {
      onHourChange((h) => {
        if (h >= SLIDER_HOURS) {
          setPlaying(false);
          return h;
        }
        return h + 1;
      });
    }, 550);
    return () => clearInterval(timer.current);
  }, [playing, onHourChange]);

  const disabled = !hours?.length;
  const meta = truck && !truck.arrived ? riskMeta(truck.risk) : null;

  return (
    <section className="forecast-slider" aria-label="Forecast time">
      <div className="slider-top">
        <div className="slider-time">
          <span className="eyebrow">Forecast valid</span>
          <strong data-testid="slider-time">{disabled ? '—' : formatDateTime(hours[hour], timeZone)}</strong>
          <span className="muted">Departure +{hour} h</span>
        </div>
        {truck && (
          <div className="slider-truck" data-testid="slider-truck">
            <span className="truck-dot" aria-hidden="true" />
            {truck.arrived ? (
              <span>{routeName}: arrived at destination</span>
            ) : (
              <span>
                {routeName}: truck near {formatMiles(truck.mile, 0)} ·{' '}
                <span className="risk-chip sm" style={{ background: meta.color, color: meta.text }}>{meta.label}</span>
              </span>
            )}
          </div>
        )}
        <div className="segmented small" role="radiogroup" aria-label="Weather overlay">
          {MODES.map((m) => (
            <button key={m.id} type="button" role="radio" aria-checked={mode === m.id}
              className={mode === m.id ? 'on' : ''} onClick={() => onModeChange(m.id)}>
              {m.label}
            </button>
          ))}
        </div>
      </div>
      <div className="slider-row">
        <button type="button" className="icon-btn" disabled={disabled}
          aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
          onClick={() => {
            if (!playing && hour >= SLIDER_HOURS) onHourChange(0);
            setPlaying((p) => !p);
          }}>
          {playing ? '❚❚' : '▶'}
        </button>
        <input
          type="range"
          min={0}
          max={SLIDER_HOURS}
          step={1}
          value={hour}
          disabled={disabled}
          aria-label="Hours after departure"
          aria-valuetext={disabled ? undefined : `${hour} hours after departure, ${formatDateTime(hours[hour], timeZone)}`}
          onChange={(e) => onHourChange(Number(e.target.value))}
        />
        <div className="slider-ticks" aria-hidden="true">
          {[0, 12, 24, 36, 48].map((t) => <span key={t} style={{ left: `${(t / SLIDER_HOURS) * 100}%` }}>+{t}h</span>)}
        </div>
      </div>
    </section>
  );
}
