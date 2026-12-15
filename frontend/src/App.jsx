import { useCallback, useEffect, useMemo, useState } from 'react';
import BottomPanel from './components/Layout/BottomPanel';
import CheckpointDetails from './components/CheckpointList/CheckpointDetails';
import ForecastSlider from './components/ForecastSlider/ForecastSlider';
import MapLegend from './components/Map/MapLegend';
import RouteMap from './components/Map/RouteMap';
import RecommendationBanner from './components/RouteOptions/RecommendationBanner';
import RouteCards from './components/RouteOptions/RouteCards';
import TripForm from './components/TripForm/TripForm';
import { useTripAnalysis } from './hooks/useTripAnalysis';
import { formatDateTime } from './utils/format';
import { truckStatus } from './utils/mapData';

function EmptyState() {
  return (
    <div className="empty-state">
      <h2>Plan a weather-safe haul</h2>
      <ol>
        <li>Pick origin and destination from the suggestions.</li>
        <li>Set departure time (local to the origin) and load weight.</li>
        <li>Compare three real routes ranked by Severe miles, High miles, average risk, then drive time.</li>
      </ol>
      <p className="muted">Weather is the forecast for when the truck reaches each checkpoint, not current conditions.</p>
    </div>
  );
}

export default function App() {
  const { status, data, error, payload, run } = useTripAnalysis();
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [hour, setHour] = useState(0);
  const [heatMode, setHeatMode] = useState('risk');
  const [selectedCheckpoint, setSelectedCheckpoint] = useState(null);

  // New analysis: select the recommended (or top-ranked) route, reset slider/popup.
  useEffect(() => {
    if (!data) return;
    setSelectedRouteId(data.recommendation.route_id || data.routes[0]?.id || null);
    setSelectedCheckpoint(null);
    setHour(0);
  }, [data]);

  const route = useMemo(() => data?.routes.find((r) => r.id === selectedRouteId) || null, [data, selectedRouteId]);
  const tz = data?.trip.timezone || 'UTC';

  const selectRoute = useCallback((id) => {
    setSelectedRouteId(id);
    setSelectedCheckpoint(null);
  }, []);
  const selectCheckpoint = useCallback((cp) => {
    if (cp && cp.routeId) setSelectedRouteId(cp.routeId);
    setSelectedCheckpoint(cp);
  }, []);
  const changeInterval = useCallback((mi) => {
    if (payload && data) run({ ...payload, interval_mi: mi });
  }, [payload, data, run]);

  const popupContent = useMemo(() => {
    if (!selectedCheckpoint || !data) return null;
    const r = data.routes.find((x) => x.id === selectedCheckpoint.routeId);
    if (!r) return null;
    return <CheckpointDetails route={r} checkpoint={r.checkpoints[selectedCheckpoint.index]} tripTimeZone={tz} />;
  }, [selectedCheckpoint, data, tz]);

  const truck = useMemo(() => truckStatus(route, hour), [route, hour]);
  const loading = status === 'loading';

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">▲</span>
          <span className="brand-name">RouteCast</span>
          <span className="brand-sub">Weather-aware truck routing</span>
        </div>
        {data && (
          <div className="sources" aria-label="Data sources">
            <span className="chip">Routes: {data.data_sources.routing}</span>
            <span className="chip">Weather: {data.data_sources.weather}</span>
            <span className="chip muted">Departs {formatDateTime(data.trip.departure_utc, tz)}</span>
          </div>
        )}
      </header>
      {data?.data_sources.mock && (
        <div className="mock-banner" role="alert">
          SYNTHETIC DATA: mock routing/weather providers are enabled (development mode). Nothing shown is a real route or forecast.
        </div>
      )}

      <main className="layout">
        <aside className="sidebar left" aria-label="Trip input">
          <TripForm onSubmit={run} onIntervalChange={changeInterval} loading={loading} serverError={error} />
        </aside>

        <section className="center">
          <div className="map-area">
            <RouteMap
              analysis={data}
              selectedRouteId={selectedRouteId}
              hour={hour}
              heatMode={heatMode}
              selectedCheckpoint={selectedCheckpoint}
              onSelectRoute={selectRoute}
              onSelectCheckpoint={selectCheckpoint}
              popupContent={popupContent}
            />
            {data && <MapLegend mode={heatMode} provider={data.data_sources.weather} />}
            {loading && (
              <div className="map-loading" role="status">
                <span className="btn-spinner dark" aria-hidden="true" /> Fetching routes and arrival-time forecasts…
              </div>
            )}
            {!data && !loading && <EmptyState />}
          </div>
          {data && (
            <ForecastSlider hours={data.heatmap.hours} hour={hour} onHourChange={setHour} mode={heatMode}
              onModeChange={setHeatMode} timeZone={tz} truck={truck} routeName={route?.name} />
          )}
          {data && route && (
            <BottomPanel analysis={data} route={route} selectedCheckpoint={selectedCheckpoint}
              onSelectCheckpoint={selectCheckpoint} onSelectRoute={selectRoute} />
          )}
        </section>

        <aside className="sidebar right" aria-label="Route recommendation">
          {error && data && <div className="form-alert" role="alert">{error.message} Showing the previous result.</div>}
          {data ? (
            <>
              <RecommendationBanner recommendation={data.recommendation} notes={data.notes} />
              <RouteCards routes={data.routes} selectedRouteId={selectedRouteId}
                recommendedId={data.recommendation.route_id} timeZone={tz} onSelect={selectRoute} />
            </>
          ) : (
            <div className="placeholder-panel">
              {loading ? <div className="skeleton-stack"><div /><div /><div /></div>
                : <p className="muted">Route options and the recommendation appear here.</p>}
            </div>
          )}
        </aside>
      </main>
    </div>
  );
}
