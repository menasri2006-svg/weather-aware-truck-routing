import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { BLANK_STYLE, MAP_STYLE_URL } from '../../config';
import { boundsOf } from '../../utils/geo';
import {
  buildCheckpointFeatures,
  buildHeatmapFeatures,
  buildRouteFeatures,
  buildSegmentFeatures,
  truckFeature,
} from '../../utils/mapData';
import { addLayers, applyHour, applyMode, applySelectedCheckpoint, applySelection, SRC } from './layers';

const EMPTY = { type: 'FeatureCollection', features: [] };

function endpointMarker(kind, label) {
  const el = document.createElement('div');
  el.className = `endpoint-marker ${kind}`;
  el.setAttribute('aria-label', `${kind === 'origin' ? 'Origin' : 'Destination'}: ${label}`);
  el.innerHTML = `<span>${kind === 'origin' ? 'A' : 'B'}</span>`;
  return el;
}

function RouteMap({
  analysis, selectedRouteId, hour, heatMode, selectedCheckpoint, onSelectRoute, onSelectCheckpoint, popupContent,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markersRef = useRef([]);
  const popupRef = useRef(null);
  const handlers = useRef({ onSelectRoute, onSelectCheckpoint });
  handlers.current = { onSelectRoute, onSelectCheckpoint };
  const [ready, setReady] = useState(false);
  const [basemapIssue, setBasemapIssue] = useState(false);
  const popupNode = useMemo(() => document.createElement('div'), []);

  // Build GeoJSON once per analysis.
  const data = useMemo(() => {
    if (!analysis) return null;
    return {
      routes: buildRouteFeatures(analysis.routes),
      segments: buildSegmentFeatures(analysis.routes),
      checkpoints: buildCheckpointFeatures(analysis.routes),
      heat: buildHeatmapFeatures(analysis.heatmap),
    };
  }, [analysis]);

  const selectedRoute = useMemo(
    () => analysis?.routes.find((r) => r.id === selectedRouteId) || null,
    [analysis, selectedRouteId],
  );

  // --- create the map once ---------------------------------------------------
  useEffect(() => {
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE_URL,
      center: [-96, 39],
      zoom: 3.4,
      attributionControl: { compact: true },
      dragRotate: false,
      pitchWithRotate: false,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right');
    let styleLoaded = false;
    let fellBack = false;

    const setup = () => {
      styleLoaded = true;
      if (map.getSource(SRC.routes)) return;
      Object.values(SRC).forEach((id) => map.addSource(id, { type: 'geojson', data: EMPTY }));
      addLayers(map);
      setReady(true);
    };
    map.on('style.load', setup);
    map.on('error', (e) => {
      if (!styleLoaded && !fellBack) {
        fellBack = true;
        setBasemapIssue(true);
        map.setStyle(BLANK_STYLE);
      } else if (e?.sourceId && !Object.values(SRC).includes(e.sourceId)) {
        setBasemapIssue(true);
      }
    });

    map.on('click', 'checkpoints', (e) => {
      const f = e.features?.[0];
      if (f) handlers.current.onSelectCheckpoint({ routeId: f.properties.routeId, index: f.properties.index });
    });
    map.on('click', 'routes-hit', (e) => {
      if (map.queryRenderedFeatures(e.point, { layers: ['checkpoints'] }).length) return;
      const f = e.features?.[0];
      if (f) handlers.current.onSelectRoute(f.properties.id);
    });
    ['checkpoints', 'routes-hit'].forEach((layer) => {
      map.on('mouseenter', layer, () => { map.getCanvas().style.cursor = 'pointer'; });
      map.on('mouseleave', layer, () => { map.getCanvas().style.cursor = ''; });
    });

    const ro = new ResizeObserver(() => map.resize());
    ro.observe(containerRef.current);
    return () => {
      ro.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  const fitTo = (coordLists, opts = {}) => {
    const map = mapRef.current;
    const b = boundsOf(coordLists);
    if (map && b) map.fitBounds(b, { padding: 60, duration: 700, maxZoom: 11, ...opts });
  };

  // --- new analysis: upload data once, place markers, fit -------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    map.getSource(SRC.routes).setData(data ? data.routes : EMPTY);
    map.getSource(SRC.segments).setData(data ? data.segments : EMPTY);
    map.getSource(SRC.checkpoints).setData(data ? data.checkpoints : EMPTY);
    map.getSource(SRC.heat).setData(data ? data.heat : EMPTY);
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];
    if (analysis) {
      const { origin, destination } = analysis.trip;
      markersRef.current = [
        new maplibregl.Marker({ element: endpointMarker('origin', origin.label) }).setLngLat([origin.lon, origin.lat]).addTo(map),
        new maplibregl.Marker({ element: endpointMarker('destination', destination.label) })
          .setLngLat([destination.lon, destination.lat]).addTo(map),
      ];
      // Panels (slider, details) mount with the first result and shrink the map:
      // fit after layout settles so all routes are in view.
      const t = setTimeout(() => {
        map.resize();
        fitTo(analysis.routes.map((r) => r.geometry), { duration: 900 });
      }, 80);
      return () => clearTimeout(t);
    }
    return undefined;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, ready]);

  // --- route selection: filters + paint only ---------------------------------
  useEffect(() => {
    if (mapRef.current && ready && selectedRouteId) applySelection(mapRef.current, selectedRouteId);
  }, [selectedRouteId, ready, data]);

  // --- forecast slider / heatmap mode: paint expressions only ----------------
  useEffect(() => {
    if (mapRef.current && ready) applyMode(mapRef.current, heatMode, hour);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [heatMode, ready]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    applyHour(map, hour, heatMode);
    map.getSource(SRC.truck).setData(selectedRoute ? truckFeature(selectedRoute, hour) : EMPTY);
  }, [hour, heatMode, ready, selectedRoute]);

  // --- checkpoint popup --------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    applySelectedCheckpoint(map, selectedCheckpoint?.routeId, selectedCheckpoint?.index ?? null);
    const previous = popupRef.current;
    popupRef.current = null;
    previous?.remove();
    if (!selectedCheckpoint || !analysis) return;
    const route = analysis.routes.find((r) => r.id === selectedCheckpoint.routeId);
    const cp = route?.checkpoints[selectedCheckpoint.index];
    if (!cp) return;
    const popup = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', offset: 12, focusAfterOpen: false })
      .setLngLat([cp.lon, cp.lat])
      .setDOMContent(popupNode)
      .addTo(map);
    popup.on('close', () => {
      if (popupRef.current === popup) handlers.current.onSelectCheckpoint(null);
    });
    popupRef.current = popup;
    if (!map.getBounds().contains([cp.lon, cp.lat])) map.easeTo({ center: [cp.lon, cp.lat], duration: 500 });
  }, [selectedCheckpoint, ready, analysis, popupNode]);

  return (
    <div className="map-shell">
      <div ref={containerRef} className="map-canvas" data-testid="map-canvas" />
      {analysis && (
        <div className="map-tools">
          <button type="button" onClick={() => selectedRoute && fitTo([selectedRoute.geometry])}>Fit selected route</button>
          <button type="button" onClick={() => fitTo(analysis.routes.map((r) => r.geometry))}>Fit all routes</button>
        </div>
      )}
      {basemapIssue && (
        <div className="map-notice" role="status">Base map tiles could not be loaded. Routes and weather layers are still shown.</div>
      )}
      {createPortal(popupContent, popupNode)}
    </div>
  );
}

export default memo(RouteMap);
