import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { formatNumber, formatTime } from '../../utils/format';
import { riskMeta } from '../../utils/risk';

const M = { l: 44, r: 14, t: 10, b: 22 };
const WIND_BANDS = [25, 35, 45, 55];

function useWidth(ref) {
  const [w, setW] = useState(640);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => setW(Math.max(320, Math.floor(e.contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

/**
 * Conditions along the selected route by road distance (ETA on hover).
 * Two separate charts with one y-axis each: wind (mph) and precipitation (in/hr).
 */
function WeatherTimeline({ route, timeZone, onSelectCheckpoint }) {
  const box = useRef(null);
  const width = useWidth(box);
  const [hover, setHover] = useState(null);
  const cps = route.checkpoints;
  const total = route.risk.total_miles || 1;
  const innerW = width - M.l - M.r;
  const x = (mi) => M.l + (mi / total) * innerW;

  const windMax = useMemo(() => Math.max(60, ...cps.map((c) => c.weather.wind_mph ?? 0)) * 1.05, [cps]);
  const precipMax = useMemo(
    () => Math.max(0.5, ...cps.map((c) => Math.max(c.weather.rain_in_hr ?? 0, c.weather.snow_in_hr ?? 0))) * 1.1,
    [cps],
  );

  const H1 = 150;
  const H2 = 96;
  const y1 = (v) => M.t + (1 - v / windMax) * (H1 - M.t - M.b);
  const y2 = (v) => M.t + (1 - v / precipMax) * (H2 - M.t - M.b);

  const windPath = useMemo(() => {
    let d = '';
    let pen = false;
    cps.forEach((c) => {
      const v = c.weather.wind_mph;
      if (v == null) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${x(c.distance_mi).toFixed(1)},${y1(v).toFixed(1)}`;
      pen = true;
    });
    return d;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cps, width, windMax]);

  const nearest = (clientX) => {
    const rect = box.current.getBoundingClientRect();
    const mi = ((clientX - rect.left - M.l) / innerW) * total;
    let best = cps[0];
    for (const c of cps) if (Math.abs(c.distance_mi - mi) < Math.abs(best.distance_mi - mi)) best = c;
    return best;
  };
  const onMove = (e) => setHover(nearest(e.clientX));
  const barW = Math.max(2, Math.min(10, innerW / cps.length / 2.5));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * total));

  return (
    <div className="timeline" ref={box}>
      <div className="chart-head">
        <span className="chart-title">Route risk by distance</span>
        <span className="legend-inline muted">Segment colour = more severe of its two checkpoints (load-adjusted)</span>
      </div>
      <svg width={width} height={14} role="img" aria-label="Risk band along route">
        {route.risk.segments.map((s) => (
          <rect key={`${s.start_mi}`} x={x(s.start_mi)} y={2} height={10} rx={2}
            width={Math.max(1, x(s.end_mi) - x(s.start_mi) - 1)}
            fill={s.risk === 'unknown' ? 'url(#unk)' : riskMeta(s.risk).color} />
        ))}
        <defs>
          <pattern id="unk" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#e5e7eb" /><line x1="0" y1="0" x2="0" y2="6" stroke="#9aa0a6" strokeWidth="2" />
          </pattern>
        </defs>
      </svg>

      <div className="chart-head"><span className="chart-title">Wind (mph) at checkpoint ETA</span>
        <span className="legend-inline muted">Dashed lines: 25 / 35 / 45 / 55 mph risk thresholds</span></div>
      <svg width={width} height={H1} onMouseMove={onMove} onMouseLeave={() => setHover(null)}
        onClick={(e) => { const c = nearest(e.clientX); onSelectCheckpoint({ routeId: route.id, index: c.index }); }}
        role="img" aria-label={`Wind along ${route.name}`} className="chart">
        {[0, 20, 40, 60].filter((v) => v <= windMax).map((v) => (
          <g key={v}>
            <line x1={M.l} x2={width - M.r} y1={y1(v)} y2={y1(v)} className="grid" />
            <text x={M.l - 6} y={y1(v) + 3} className="axis" textAnchor="end">{v}</text>
          </g>
        ))}
        {WIND_BANDS.map((v) => (
          <line key={v} x1={M.l} x2={width - M.r} y1={y1(v)} y2={y1(v)} className="threshold"
            stroke={riskMeta(['moderate', 'high', 'severe', 'no_travel'][WIND_BANDS.indexOf(v)]).color} />
        ))}
        <path d={windPath} className="wind-line" />
        {cps.map((c) => c.weather.wind_mph != null && (
          <circle key={c.index} cx={x(c.distance_mi)} cy={y1(c.weather.wind_mph)} r={c === hover ? 5 : 3}
            fill={riskMeta(c.risk.adjusted_risk).color} stroke="#fff" strokeWidth="1.5" />
        ))}
        {cps.filter((c) => c.weather.wind_mph == null).map((c) => (
          <text key={`u${c.index}`} x={x(c.distance_mi)} y={H1 - M.b - 4} className="axis" textAnchor="middle">?</text>
        ))}
        {ticks.map((t) => <text key={t} x={x(t)} y={H1 - 6} className="axis" textAnchor="middle">{t} mi</text>)}
        {hover && <line x1={x(hover.distance_mi)} x2={x(hover.distance_mi)} y1={M.t} y2={H1 - M.b} className="crosshair" />}
      </svg>

      <div className="chart-head"><span className="chart-title">Precipitation (in/hr)</span>
        <span className="legend-inline"><i className="sw rain" /> Rain <i className="sw snow" /> Snow</span></div>
      <svg width={width} height={H2} onMouseMove={onMove} onMouseLeave={() => setHover(null)} role="img"
        aria-label={`Rain and snow along ${route.name}`} className="chart">
        {[0, precipMax / 2].map((v) => (
          <g key={v}>
            <line x1={M.l} x2={width - M.r} y1={y2(v)} y2={y2(v)} className="grid" />
            <text x={M.l - 6} y={y2(v) + 3} className="axis" textAnchor="end">{v.toFixed(2)}</text>
          </g>
        ))}
        {cps.map((c) => (
          <g key={c.index}>
            {c.weather.rain_in_hr > 0 && (
              <rect x={x(c.distance_mi) - barW - 1} width={barW} y={y2(c.weather.rain_in_hr)}
                height={y2(0) - y2(c.weather.rain_in_hr)} className="bar-rain" rx="1.5" />
            )}
            {c.weather.snow_in_hr > 0 && (
              <rect x={x(c.distance_mi) + 1} width={barW} y={y2(c.weather.snow_in_hr)}
                height={y2(0) - y2(c.weather.snow_in_hr)} className="bar-snow" rx="1.5" />
            )}
          </g>
        ))}
        {hover && <line x1={x(hover.distance_mi)} x2={x(hover.distance_mi)} y1={M.t} y2={H2 - M.b} className="crosshair" />}
      </svg>

      {hover && (
        <div className="chart-tooltip" style={{ left: Math.min(width - 210, Math.max(0, x(hover.distance_mi) + 10)) }}>
          <strong>Mile {hover.distance_mi.toFixed(0)}</strong> · {formatTime(hover.eta_utc, timeZone)}
          <div>Wind {formatNumber(hover.weather.wind_mph, 0, 'mph')} · Rain {formatNumber(hover.weather.rain_in_hr, 2)} · Snow {formatNumber(hover.weather.snow_in_hr, 2)}</div>
          <div>Risk: {riskMeta(hover.risk.adjusted_risk).label}{hover.risk.load_adjusted ? ' (load-adjusted)' : ''}</div>
        </div>
      )}
    </div>
  );
}

export default memo(WeatherTimeline);
