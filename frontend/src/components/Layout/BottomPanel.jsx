import { useState } from 'react';
import { formatDuration, formatMiles } from '../../utils/format';
import CheckpointTable from '../CheckpointList/CheckpointTable';
import RiskDistribution from '../RiskSummary/RiskDistribution';
import WeatherTimeline from '../WeatherPanel/WeatherTimeline';

const TABS = [
  { id: 'timeline', label: 'Weather timeline' },
  { id: 'checkpoints', label: 'Checkpoints' },
  { id: 'distribution', label: 'Risk distribution & comparison' },
  { id: 'directions', label: 'Directions' },
];

export default function BottomPanel({ analysis, route, selectedCheckpoint, onSelectCheckpoint, onSelectRoute }) {
  const [tab, setTab] = useState('timeline');
  const [collapsed, setCollapsed] = useState(false);
  const tz = analysis.trip.timezone;
  return (
    <section className={`bottom-panel ${collapsed ? 'collapsed' : ''}`} aria-label="Route details">
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" id={`tab-${t.id}`} aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`} className={tab === t.id ? 'on' : ''}
            onClick={() => { setTab(t.id); setCollapsed(false); }}>
            {t.label}
          </button>
        ))}
        <span className="tabs-route">{route.name} · {formatMiles(route.distance_mi, 0)} · {route.checkpoints.length} checkpoints every {analysis.trip.interval_mi} mi</span>
        <button type="button" className="icon-btn" onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? 'Expand details panel' : 'Collapse details panel'}>{collapsed ? '▴' : '▾'}</button>
      </div>
      {!collapsed && (
        <div className="tab-panel" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === 'timeline' && <WeatherTimeline route={route} timeZone={tz} onSelectCheckpoint={onSelectCheckpoint} />}
          {tab === 'checkpoints' && (
            <CheckpointTable route={route} timeZone={tz}
              selectedIndex={selectedCheckpoint?.routeId === route.id ? selectedCheckpoint.index : null}
              onSelect={onSelectCheckpoint} />
          )}
          {tab === 'distribution' && (
            <RiskDistribution routes={analysis.routes} selectedRouteId={route.id} onSelect={onSelectRoute} />
          )}
          {tab === 'directions' && (
            route.steps.length ? (
              <ol className="directions">
                {route.steps.map((s, i) => (
                  // eslint-disable-next-line react/no-array-index-key
                  <li key={i}><span>{s.instruction}</span><span className="muted">{s.distance_mi > 0 ? `${formatMiles(s.distance_mi)} · ${formatDuration(s.duration_s)}` : ''}</span></li>
                ))}
              </ol>
            ) : <p className="muted">The routing provider returned no turn-by-turn steps for this route.</p>
          )}
        </div>
      )}
    </section>
  );
}
