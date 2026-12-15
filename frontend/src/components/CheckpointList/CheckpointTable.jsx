import { memo } from 'react';
import { formatNumber, formatTime } from '../../utils/format';
import RiskBadge from '../RiskSummary/RiskBadge';

function CheckpointTable({ route, timeZone, selectedIndex, onSelect }) {
  return (
    <div className="table-scroll">
      <table className="data-table" aria-label={`Checkpoints for ${route.name}`}>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col" className="num">Mile</th>
            <th scope="col">ETA</th>
            <th scope="col" className="num">Wind mph</th>
            <th scope="col" className="num">Gust</th>
            <th scope="col" className="num">Rain in/hr</th>
            <th scope="col" className="num">Snow in/hr</th>
            <th scope="col" className="num">Temp °F</th>
            <th scope="col">Weather risk</th>
            <th scope="col">Load-adjusted</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((cp) => (
            <tr key={cp.index} className={cp.index === selectedIndex ? 'selected' : ''}
              onClick={() => onSelect({ routeId: route.id, index: cp.index })}
              tabIndex={0}
              onKeyDown={(e) => { if (e.key === 'Enter') onSelect({ routeId: route.id, index: cp.index }); }}>
              <td>{cp.kind === 'origin' ? 'A' : cp.kind === 'destination' ? 'B' : cp.index}</td>
              <td className="num">{cp.distance_mi.toFixed(0)}</td>
              <td>{formatTime(cp.eta_utc, timeZone)}</td>
              <td className="num">{formatNumber(cp.weather.wind_mph, 0)}</td>
              <td className="num muted">{formatNumber(cp.weather.gust_mph, 0)}</td>
              <td className="num">{formatNumber(cp.weather.rain_in_hr, 2)}</td>
              <td className="num">{formatNumber(cp.weather.snow_in_hr, 2)}</td>
              <td className="num muted">{formatNumber(cp.weather.temp_f, 0)}</td>
              <td><RiskBadge risk={cp.risk.weather_risk} size="xs" /></td>
              <td>
                <RiskBadge risk={cp.risk.adjusted_risk} size="xs" />
                {cp.risk.load_adjusted && <span className="tag-up" title={cp.risk.load_rule_description}> ↑</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default memo(CheckpointTable);
